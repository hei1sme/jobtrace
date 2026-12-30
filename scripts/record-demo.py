"""Record real CLI results, then render a captioned five-minute terminal walkthrough.

No invented command output, source redistribution, remote media or voice synthesis.
Run with .venv-demo after loading .env. Uses a separate, resettable jobtrace_demo DB.
"""

import json
import os
import re
import shlex
import subprocess
import textwrap
import time
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/demo"
OUT.mkdir(parents=True, exist_ok=True)
PY = str(ROOT / ".venv/bin/python")
CLI = [str(ROOT / ".venv/bin/jobtrace"), "--data-dir", str(OUT / "data")]
ENV = os.environ.copy()
if not ENV.get("JOBTRACE_TEST_DATABASE_URL"):
    raise SystemExit("Set JOBTRACE_TEST_DATABASE_URL; the recording must execute database tests")
ENV["JOBTRACE_DATABASE"] = "jobtrace_demo"
# Use the application environment to create only the designated demo DB and reset its schema.
subprocess.run(
    [
        PY,
        "-c",
        """
import os,psycopg
from psycopg.conninfo import conninfo_to_dict,make_conninfo
o=conninfo_to_dict(os.environ['DATABASE_URL']);o['dbname']='postgres'
with psycopg.connect(**o,autocommit=True) as c:
    if not c.execute("select 1 from pg_database where datname='jobtrace_demo'").fetchone():
        c.execute('create database jobtrace_demo')
o['dbname']='jobtrace_demo'
with psycopg.connect(**o) as c:
    c.execute('drop schema if exists analytics cascade')
    c.execute('drop schema if exists jobtrace cascade')
print(make_conninfo(**o))
""",
    ],
    env=ENV,
    cwd=ROOT,
    text=True,
    check=True,
    capture_output=True,
)
dsn = subprocess.check_output(
    [
        PY,
        "-c",
        """
import os
from psycopg.conninfo import conninfo_to_dict,make_conninfo
o=conninfo_to_dict(os.environ['DATABASE_URL']);o['dbname']='jobtrace_demo'
print(make_conninfo(**o))
""",
    ],
    cwd=ROOT,
    env=ENV,
    text=True,
).strip()
ENV["DATABASE_URL"] = dsn


def fixture(name):
    return CLI + ["fixture", f"tests/fixtures/{name}.json"]


def query(name):
    return [PY, "scripts/demo-query.py", name]


subprocess.run(CLI + ["migrate"], cwd=ROOT, env=ENV, check=True, capture_output=True)
scenes = [
    (
        "01 / Traceable inputs",
        "Real commands · synthetic fixtures · isolated demonstration database",
        [([*CLI, "--help"], 0)],
    ),
    (
        "02 / First publication",
        "Two Greenhouse fixture jobs, with immutable bytes and a capture hash",
        [(fixture("greenhouse_open"), 0), (query("counts"), 0)],
    ),
    (
        "03 / Repeat the interval",
        "Attempts increase. Business observations stay at two.",
        [(fixture("greenhouse_open"), 0), (query("counts"), 0)],
    ),
    (
        "04 / Collection failure",
        "Exit 2 is expected. Last valid records survive; jobs become uncertain.",
        [(fixture("greenhouse_timeout"), 2), (query("state"), 0)],
    ),
    (
        "05 / Follow the evidence",
        "The last valid raw hash and source timestamp remain inspectable.",
        [(query("evidence"), 0)],
    ),
    (
        "06 / Explicit source closure",
        "Jobicy contract fixture: only an explicit closed status authorizes closure.",
        [(fixture("jobicy_open"), 0), (fixture("jobicy_closed"), 0), (query("history"), 0)],
    ),
    (
        "07 / Reopening and history",
        "A later active status reopens the listing. Earlier decisions remain reproducible.",
        [(fixture("jobicy_reopened"), 0), (query("history"), 0)],
    ),
    (
        "08 / Failure and recovery tests",
        "Actual offline tests against disposable PostgreSQL; no HTTP in the suite.",
        [([PY, "-m", "pytest", "-q"], 0)],
    ),
    (
        "09 / SQL transformations",
        "dbt builds evidence-linked views and checks the source-specific closure rule.",
        [
            (
                [
                    str(ROOT / ".venv/bin/dbt"),
                    "build",
                    "--project-dir",
                    "dbt",
                    "--profiles-dir",
                    "dbt",
                    "--target-path",
                    str(OUT / "dbt-target"),
                    "--select",
                    "+current_jobs",
                    "run_health",
                ],
                0,
            )
        ],
    ),
    (
        "10 / Honest operational evidence",
        "Live observation is separate from fixtures. Seven days must actually elapse.",
        [(query("observation"), 0)],
    ),
]
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 17)
heading = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 32)
caption_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 21)
transcript, frames = [], []
ansi = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
for index, (title, caption, commands) in enumerate(scenes):
    lines = []
    recordings = []
    for command, expected in commands:
        started = time.time()
        result = subprocess.run(command, cwd=ROOT, env=ENV, text=True, capture_output=True)
        assert result.returncode == expected, (title, result.returncode, result.stderr)
        output = ansi.sub("", result.stdout + result.stderr)
        display = shlex.join(command).replace(str(ROOT) + "/.venv/bin/", "")
        display = display.replace(str(OUT), "artifacts/demo")
        recordings.append(
            {
                "command": command,
                "exit_code": result.returncode,
                "started_epoch": started,
                "duration_seconds": time.time() - started,
                "output": output,
            }
        )
        lines += ["$ " + display]
        if index == 8:
            output = "\n".join(output.splitlines()[-12:])
        elif index == 0:
            output = "\n".join(output.splitlines()[:13])
        lines += output.splitlines() + [f"[exit {result.returncode}]", ""]
    expanded = []
    for line in lines:
        expanded.extend(textwrap.wrap(line, width=118, replace_whitespace=False) or [""])
    # Each scene may have several complete output pages; no silent clipping.
    pages = [expanded[i : i + 23] for i in range(0, len(expanded), 23)] or [[]]
    for page_index, page in enumerate(pages):
        frame = Image.new("RGB", (1440, 900), "#101820")
        draw = ImageDraw.Draw(frame)
        draw.text((54, 37), "JOBTRACE / LOCAL ENGINEERING DEMO", font=caption_font, fill="#8fc8bd")
        draw.text((54, 90), title, font=heading, fill="#f0f2ef")
        draw.text((54, 148), caption, font=caption_font, fill="#c1c9ce")
        draw.rounded_rectangle((44, 202, 1396, 820), radius=12, fill="#19252e")
        for line_index, line in enumerate(page):
            draw.text(
                (65, 220 + line_index * 25),
                line,
                font=font,
                fill="#8fd7bb" if line.startswith("$") else "#e0e6e9",
            )
        draw.text(
            (54, 848),
            f"Recorded command output · page {page_index + 1}/{len(pages)} · no private records",
            font=font,
            fill="#a1adb4",
        )
        path = OUT / f"scene-{index:02d}-{page_index:02d}.png"
        frame.save(path)
        frames.append((path, 30 / len(pages)))
    transcript.append({"title": title, "caption": caption, "commands": recordings})
(OUT / "transcript.json").write_text(json.dumps(transcript, indent=2) + "\n")
concat = OUT / "frames.txt"
concat.write_text(
    "".join(f"file '{p.name}'\nduration {duration}\n" for p, duration in frames)
    + f"file '{frames[-1][0].name}'\n"
)
mp4 = OUT / "jobtrace-demo.mp4"
ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
subprocess.run(
    [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat),
        "-vf",
        "fps=10",
        "-t",
        "300",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(mp4),
    ],
    check=True,
)
sheet = Image.new("RGB", (1440, 2250), "#101820")
for i in range(10):
    path = next(p for p, _ in frames if p.name.startswith(f"scene-{i:02d}-"))
    sheet.paste(Image.open(path).resize((720, 450)), ((i % 2) * 720, (i // 2) * 450))
sheet.save(OUT / "contact-sheet.png")
print(
    json.dumps(
        {
            "video": str(mp4),
            "duration_seconds": 300,
            "scenes": len(scenes),
            "pages": len(frames),
            "bytes": mp4.stat().st_size,
        }
    )
)
