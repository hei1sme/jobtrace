"""Inspect or create a bounded Always Free Ubuntu ARM host using temporary OCI auth.

Default is read-only. --create uses only a new, dedicated VCN and a tagged A1 VM.
No paid fallback, IAM-key upload, account upgrade or broad SSH rule is implemented.
"""

import argparse
import ipaddress
import json
import subprocess
import time
import urllib.request
from pathlib import Path

TAG = {"managed-by": "jobtrace-cli"}
SHAPE = "VM.Standard.A1.Flex"
ROOT = Path(__file__).resolve().parents[2]


def check_free_budget(instances, volume_gb, cpu=2, memory=12):
    """Conservative allocation accounting includes stopped VMs and existing disks."""
    used_cpu = sum(i["ocpus"] for i in instances if i["shape"] == SHAPE)
    used_memory = sum(i["memory"] for i in instances if i["shape"] == SHAPE)
    if used_cpu + cpu > 2 or used_memory + memory > 12 or volume_gb + 50 > 200:
        raise ValueError("requested allocation would exceed the documented Always Free envelope")
    if cpu not in (1, 2) or not 4 <= memory <= 12:
        raise ValueError("unsupported host size")


def tracked(state, path, kind, value):
    state[kind] = value
    path.write_text(json.dumps(state, indent=2) + "\n")
    return value


def main():
    import oci

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    auth = Path.home() / ".config/jobtrace/oci"
    state_path = auth / "host-state.json"
    state = json.loads(state_path.read_bytes()) if state_path.exists() else {}
    config = oci.config.from_file(str(auth / "config"), "JOBTRACE")
    signer = oci.auth.signers.SecurityTokenSigner(
        Path(config["security_token_file"]).read_text(),
        oci.signer.load_private_key_from_file(config["key_file"]),
    )
    identity = oci.identity.IdentityClient(config, signer=signer)
    compute = oci.core.ComputeClient(config, signer=signer)
    network = oci.core.VirtualNetworkClient(config, signer=signer)
    block = oci.core.BlockstorageClient(config, signer=signer)
    tenancy = config["tenancy"]
    subscriptions = identity.list_region_subscriptions(tenancy).data
    home = next(s.region_name for s in subscriptions if s.is_home_region)
    if config["region"] != home:
        raise ValueError("session region must be the actual home region for Always Free compute")
    all_results = oci.pagination.list_call_get_all_results
    compartments = [tenancy] + [
        c.id
        for c in all_results(
            identity.list_compartments,
            tenancy,
            compartment_id_in_subtree=True,
            access_level="ACCESSIBLE",
            lifecycle_state="ACTIVE",
        ).data
    ]
    ads = identity.list_availability_domains(tenancy).data
    instances, volume_gb = [], 0
    for compartment in compartments:
        for instance in all_results(compute.list_instances, compartment).data:
            if instance.lifecycle_state == "TERMINATED":
                continue
            if instance.freeform_tags.get("managed-by") == "jobtrace-cli":
                tracked(state, state_path, "instance_id", instance.id)
                print(
                    json.dumps(
                        {
                            "region": home,
                            "existing_managed_vm": instance.display_name,
                            "state": instance.lifecycle_state,
                            "note": "No duplicate instance will be created.",
                        }
                    )
                )
                return
            instances.append(
                {
                    "shape": instance.shape,
                    "ocpus": instance.shape_config.ocpus or 0,
                    "memory": instance.shape_config.memory_in_gbs or 0,
                }
            )
        for volume in all_results(block.list_volumes, compartment_id=compartment).data:
            if volume.lifecycle_state != "TERMINATED":
                volume_gb += volume.size_in_gbs
        for ad in ads:
            for volume in all_results(
                block.list_boot_volumes, availability_domain=ad.name, compartment_id=compartment
            ).data:
                if volume.lifecycle_state != "TERMINATED":
                    volume_gb += volume.size_in_gbs
    check_free_budget(instances, volume_gb)
    capacity, chosen = [], None
    for ad in ads:
        report = compute.create_compute_capacity_report(
            oci.core.models.CreateComputeCapacityReportDetails(
                compartment_id=tenancy,
                availability_domain=ad.name,
                shape_availabilities=[
                    oci.core.models.CreateCapacityReportShapeAvailabilityDetails(
                        instance_shape=SHAPE,
                        instance_shape_config=oci.core.models.CapacityReportInstanceShapeConfig(
                            ocpus=cpu, memory_in_gbs=memory
                        ),
                    )
                    for cpu, memory in [(2, 12), (1, 6)]
                ],
            )
        ).data
        for item in report.shape_availabilities:
            row = {
                "ad": ad.name,
                "ocpus": item.instance_shape_config.ocpus,
                "memory_gb": item.instance_shape_config.memory_in_gbs,
                "status": item.availability_status,
            }
            capacity.append(row)
            if chosen is None and item.availability_status == "AVAILABLE":
                chosen = row
    summary = {
        "region": home,
        "shape": SHAPE,
        "boot_gb": 50,
        "existing_boot_and_block_gb": volume_gb,
        "capacity": capacity,
        "can_launch": chosen is not None,
        "paid_fallback": False,
    }
    plan_path = ROOT / ".tools/oci-host-plan.json"
    plan_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)
    if chosen is None:
        raise SystemExit("No free ARM host capacity. No VM or network was created.")
    if not args.create:
        return
    check_free_budget(instances, volume_gb, chosen["ocpus"], chosen["memory_gb"])
    images = all_results(
        compute.list_images,
        tenancy,
        shape=SHAPE,
        operating_system="Canonical Ubuntu",
        operating_system_version="24.04",
        sort_by="TIMECREATED",
        sort_order="DESC",
    ).data
    images = [
        image
        for image in images
        if "aarch64" in image.display_name and image.compartment_id is None
    ]
    if not images:
        raise ValueError("no official compatible Canonical Ubuntu 24.04 ARM image found")
    key_path = auth.parent / "ssh/id_ed25519"
    key_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not key_path.exists():
        subprocess.run(
            ["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "jobtrace-oci", "-f", str(key_path)],
            check=True,
            capture_output=True,
        )
    public_key = key_path.with_suffix(".pub").read_text().strip()
    with urllib.request.urlopen("https://api.ipify.org", timeout=10) as response:
        address = str(ipaddress.IPv4Address(response.read().decode().strip()))
    source = address + "/32"
    # Only resources listed in this outside-repository state file are reused.
    if "vcn_id" not in state:
        vcn = network.create_vcn(
            oci.core.models.CreateVcnDetails(
                compartment_id=tenancy,
                cidr_block="10.76.0.0/24",
                display_name="jobtrace-vcn",
                dns_label="jobtrace",
                freeform_tags=TAG,
            )
        ).data
        tracked(state, state_path, "vcn_id", vcn.id)
    vcn = network.get_vcn(state["vcn_id"]).data
    network.update_security_list(
        vcn.default_security_list_id,
        oci.core.models.UpdateSecurityListDetails(
            ingress_security_rules=[
                oci.core.models.IngressSecurityRule(
                    protocol="6",
                    source=source,
                    source_type="CIDR_BLOCK",
                    tcp_options=oci.core.models.TcpOptions(
                        destination_port_range=oci.core.models.PortRange(min=22, max=22)
                    ),
                )
            ],
            egress_security_rules=[
                oci.core.models.EgressSecurityRule(
                    protocol="all", destination="0.0.0.0/0", destination_type="CIDR_BLOCK"
                )
            ],
        ),
    )
    if "internet_gateway_id" not in state:
        gateway = network.create_internet_gateway(
            oci.core.models.CreateInternetGatewayDetails(
                compartment_id=tenancy,
                vcn_id=vcn.id,
                display_name="jobtrace-igw",
                is_enabled=True,
                freeform_tags=TAG,
            )
        ).data
        tracked(state, state_path, "internet_gateway_id", gateway.id)
    network.update_route_table(
        vcn.default_route_table_id,
        oci.core.models.UpdateRouteTableDetails(
            route_rules=[
                oci.core.models.RouteRule(
                    destination="0.0.0.0/0",
                    destination_type="CIDR_BLOCK",
                    network_entity_id=state["internet_gateway_id"],
                )
            ]
        ),
    )
    if "subnet_id" not in state:
        subnet = network.create_subnet(
            oci.core.models.CreateSubnetDetails(
                compartment_id=tenancy,
                vcn_id=vcn.id,
                cidr_block="10.76.0.0/24",
                display_name="jobtrace-subnet",
                dns_label="jobtrace",
                prohibit_public_ip_on_vnic=False,
                freeform_tags=TAG,
            )
        ).data
        tracked(state, state_path, "subnet_id", subnet.id)
    instance = compute.launch_instance(
        oci.core.models.LaunchInstanceDetails(
            compartment_id=tenancy,
            availability_domain=chosen["ad"],
            display_name="jobtrace",
            shape=SHAPE,
            shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
                ocpus=chosen["ocpus"], memory_in_gbs=chosen["memory_gb"]
            ),
            source_details=oci.core.models.InstanceSourceViaImageDetails(
                source_type="image", image_id=images[0].id, boot_volume_size_in_gbs=50
            ),
            create_vnic_details=oci.core.models.CreateVnicDetails(
                subnet_id=state["subnet_id"], assign_public_ip=True, display_name="jobtrace-vnic"
            ),
            metadata={"ssh_authorized_keys": public_key},
            freeform_tags=TAG,
        )
    ).data
    tracked(state, state_path, "instance_id", instance.id)
    for _ in range(120):
        instance = compute.get_instance(instance.id).data
        if instance.lifecycle_state == "RUNNING":
            break
        time.sleep(5)
    else:
        raise SystemExit("VM exists but is not RUNNING yet; inspect OCI before retrying")
    attachments = compute.list_vnic_attachments(tenancy, instance_id=instance.id).data
    vnic = network.get_vnic(attachments[0].vnic_id).data
    tracked(state, state_path, "public_ip", vnic.public_ip)
    print(
        json.dumps(
            {
                "state": "RUNNING",
                "public_ip": vnic.public_ip,
                "ssh_key": str(key_path),
                "region": home,
            }
        )
    )


if __name__ == "__main__":
    main()
