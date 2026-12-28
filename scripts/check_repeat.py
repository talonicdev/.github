"""Check the downloadable sample project offline. Pass --build to refresh it."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1] / "examples"
ARCHIVE = ROOT / "repeat.zip"
FILES = ["AGENTS.md", "CLAUDE.md", "README.md", "run.mjs"]
for task in ("jobs", "approvals"):
    FILES.extend([f"checks/{task}/README.md", f"checks/{task}/recipe.json"])


def recipe(task):
    left = {"table_id": "Maintenance/jobs", "key": "IssueId"}
    right = {"table_id": "Maintenance/issues", "key": "IssueId"}
    config = {"version": 1, "mode": "sample", "left": left, "right": right}
    if task == "approvals":
        config["scenario"] = "approvals"
        left["amount"] = "InvoiceAmountNet"
        right.update(key="MaintenanceRef", amount="ApprovedNet")
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    files = {"repeat/" + f: (ROOT / "repeat" / f).read_bytes() for f in FILES}
    if files["repeat/AGENTS.md"] != files["repeat/CLAUDE.md"]:
        raise ValueError("The two clients have different instructions.")
    for task in ("jobs", "approvals"):
        name = f"checks/{task}/recipe.json"
        raw = files["repeat/" + name]
        parsed = json.loads(raw)
        if parsed != recipe(task) or raw != (json.dumps(parsed, indent=2) + "\n").encode():
            raise ValueError(f"Unexpected sample recipe or formatting in {name}")
        doc = files[f"repeat/checks/{task}/README.md"].decode()
        if f"node run.mjs {task}" not in doc:
            raise ValueError(f"Missing command for {task}")
    if args.build:
        with ZipFile(ARCHIVE, "w") as archive:
            for name in sorted(files):
                info = ZipInfo(name, (2026, 12, 27, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                archive.writestr(info, files[name], compress_type=ZIP_DEFLATED)
    with ZipFile(ARCHIVE) as archive:
        if sorted(archive.namelist()) != sorted(files):
            raise ValueError("Unexpected archive contents")
        for entry in archive.infolist():
            data = files[entry.filename]
            if (entry.external_attr >> 16 != 0o100644 or entry.file_size != len(data)
                    or archive.read(entry) != data):
                raise ValueError(f"Rebuild {ARCHIVE.name} with --build")
    if not args.build:
        subprocess.run([sys.executable, "-IB", str(Path(__file__).with_name("check_launcher.py"))], check=True)
    print("Both sample recipes and all eight archived files verified.")


if __name__ == "__main__":
    main()
