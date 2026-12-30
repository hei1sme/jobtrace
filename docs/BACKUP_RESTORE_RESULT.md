# Backup and isolated restore

**Reported** by the agent that operates the home server, for 31 December 2026, 02:44 (UTC+7). Not repeated on another machine.
This is an English summary. The original report (SHA-256
`3e9312b65f5e88834c1e485d9c56cd78adbe26541f49d1d7b9fe49a29419a460`) is kept privately.

**Result: the restored copy matched the source.** It covers the running version, pipeline SHA-256
`946755b193397d3139c66e3d764f12b3c81bda1e457751fa6bac7f0598e69b8d`.

| Compared | Amount | Differences |
|---|---|---|
| Application database | 6 tables, 1,514 rows, checksum per table | 0 |
| Airflow database | 60 tables, 798 rows, checksum per table | 0 |
| Evidence files | 619 files, by path and SHA-256 | 0 |
| Files that the database refers to | 114 manifests, 114 captures, 65 raw files, 114 receipts | None missing |

Application rows: 114 attempts, 111 batches, 1,234 observations, 51 job states, 3 quarantined items, 1 migration.

**How.** `pg_dump` read each database from one read-only snapshot, and the evidence folder was archived. No Airflow run was
active, and the evidence did not change during the backup. The restore used the same PostgreSQL image in a separate container
with its own volume and no network. The test container and volume were then removed, and the backup was kept.

**Not tested:** starting Airflow from the backup, logging in with restored credentials, or restoring on another machine. The
backup is on the server. No copy elsewhere is reported.
