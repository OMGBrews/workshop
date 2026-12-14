#!/usr/bin/env bash
# Exercise the actual verify step without credentials or a GitHub runner.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I - <<'PYTHON'
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap

workflow = Path(".github/workflows/check.yml").read_text()
jobs, verify = workflow.split("\n  verify:\n")
required = {'python311': '3.11', 'python312': '3.12', 'python313': '3.13'}
assert re.findall(r"^  ([a-z0-9_-]+):$", jobs.split("jobs:\n")[1], re.M) == list(required)
assert "    if: always()\n    needs: [" + ", ".join(required) + "]" in verify
assert "CHILDREN: ${{ toJSON(needs) }}" in verify
assert "if: always()\n        uses: actions/upload-artifact@" in verify
assert "path: verdicts.json\n          if-no-files-found: error" in verify
assert "continue-on-error" not in workflow
assert jobs.count("proof: ${{ steps.evidence.outputs.proof }}") == len(required)
for step in ['source', 'interpreter', 'tools', 'suite']:
    assert f"steps.{step}.outcome == 'success'" in jobs

for job, version in required.items():
    block = jobs.split(f"  {job}:\n")[1].split("\n\n")[0]
    assert f"name: check (Python {version})" in block
    assert f"PYTHON_VERSION: '{version}'" in block
assert jobs.count("steps: *checks") == 2 and "steps: &checks" in jobs
assert "run: make check" in jobs and "tags: ['*']" in jobs

body = textwrap.dedent(verify.split("shell: python\n        run: |\n")[1].split("\n      - name:")[0])
sha = "a" * 40
prefix = f"{sha}:42:2:"
def complete():
    return {key: {"result": "success", "outputs": {"proof": prefix + value}}
            for key, value in required.items()}


def exercise(children, passing=False):
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run([sys.executable, "-c", body], cwd=tmp,
                                env=dict(os.environ, CHILDREN=json.dumps(children),
                                         GITHUB_SHA=sha, GITHUB_RUN_ID="42", GITHUB_RUN_ATTEMPT="2"),
                                capture_output=True, text=True)
        report = json.loads((Path(tmp) / "verdicts.json").read_text())
    assert report["sha"] == sha and report["run"] == "42" and report["attempt"] == "2"
    assert set(report["jobs"]) == required.keys() | children.keys()
    for key, entry in report["jobs"].items():
        assert entry["result"] == children.get(key, {}).get("result", "missing")
    assert all(e["verified"] for e in report["jobs"].values()) == passing
    assert result.returncode == (0 if passing else 1), result.stderr


exercise(complete(), passing=True)
exercise({})
exercise(dict(complete(), unexpected={"result": "success"}))
for key in required:
    children = complete()
    del children[key]
    exercise(children)
    for status in ("failure", "cancelled", "skipped", "", "unknown"):
        children = complete()
        children[key]["result"] = status
        exercise(children)
    for outputs in ({}, {"proof": prefix.replace(":42:2:", ":42:1:") + required[key]}):
        children = complete()
        children[key]["outputs"] = outputs
        exercise(children)

duplicate = complete()
duplicate["python313"] = duplicate["python311"]
exercise(duplicate)

# Actual job conclusions from push 67a6cfe, run 41839800055.
# Give the successful legs current evidence to isolate the single failure.
replay = complete()
replay["python313"] = {"result": "failure", "outputs": {}}
exercise(replay)

print("PASS: verify requires all current jobs and retains negative verdicts")
PYTHON
