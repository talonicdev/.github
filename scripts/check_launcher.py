"""Offline regression for the downloadable project. The local CLI here is a test double."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "repeat"
FAKE = """
const fs = require('node:fs')
const [flag, file] = process.argv.slice(2)
if (flag !== '--check' || process.env.TALONIC_API_KEY) process.exit(1)
const recipe = JSON.parse(fs.readFileSync(file))
const billing = recipe.scenario === 'approvals'
const comparison = { complete_one_to_one: true, basis: billing ? 'key_and_amount' : 'key_only' }
const evidence = Array.from({length: 32}, (_, i) => ({
  key: String(i), left: [String(i)], right: [String(i)],
  state: billing && i < 2 ? 'different_amount' : 'matched',
  amounts: billing ? (i === 0 ? ['5','6'] : i === 1 ? ['6','5'] : ['5','5']) : undefined
}))
console.log(JSON.stringify({recipe, synthetic: true, checked_at: new Date().toISOString(),
  comparison, evidence, status: billing ? 'review' : 'matched'}))
process.exitCode = billing ? 2 : 0
"""


def main():
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node is required for the launcher check")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "new client"
        shutil.copytree(SAMPLE, root, ignore=shutil.ignore_patterns("node_modules"))
        package = root / "node_modules/@talonic/mcp"
        server = package / "dist/server.js"

        def run(task, code):
            result = subprocess.run([node, str(root / "run.mjs"), task], cwd=work, timeout=10,
                                    env={"PATH": work, "TALONIC_API_KEY": "fictional"},
                                    capture_output=True, text=True)
            if result.returncode != code:
                raise ValueError(f"{task} returned {result.returncode} instead of {code}")
            if code == 1:
                if result.stdout or "Discard earlier results." not in result.stderr:
                    raise ValueError("An unavailable check must withhold the result")
            elif json.loads(result.stdout)["status"] != ("review" if code else "matched"):
                raise ValueError("Output and exit disagree")

        run("jobs", 1)
        server.parent.mkdir(parents=True)
        meta = package / "package.json"
        server.write_text(FAKE)
        meta.write_text('{"name":"@talonic/mcp","version":"0.1.179"}')
        run("jobs", 1)
        meta.write_text('{"name":"@talonic/mcp","version":"0.1.181"}')
        run("jobs", 0)
        run("approvals", 2)
        server.write_text(FAKE.replace("['5','6']", "[null,'6']"))
        run("approvals", 1)
        server.write_text(FAKE)
        recipe = root / "checks/approvals/recipe.json"
        bad = json.loads(recipe.read_text())
        for side in ("left", "right"):
            del bad[side]["amount"]
        recipe.write_text(json.dumps(bad))
        run("approvals", 1)
        for faulty in ("", FAKE + "\nprocess.exitCode = 2", FAKE.replace("length: 32", "length: 31"),
                       FAKE.replace("new Date()", "new Date(0)")):
            server.write_text(faulty)
            run("jobs", 1)
    print("Local launcher checked in a separate directory with a simulated CLI.")


if __name__ == "__main__":
    main()
