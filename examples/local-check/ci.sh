#!/bin/sh
# Local acceptance run for a POSIX runner with Python 3.10+ and Node 22+.
# Runs each step in order and stops at the first failure.
# Installs nothing, makes no network calls itself and removes its scratch directory.
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

python3 -IB -c 'import sys
sys.exit(sys.version_info < (3, 10))' || fail 'Python 3.10 or newer is required'
node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 22 ? 0 : 1)' ||
    fail 'Node 22 or newer is required'

# An unrelated working directory proves that nothing depends on the caller path.
scratch=$(mktemp -d "${TMPDIR:-/tmp}/local-check.XXXXXXXX")
cleanup() {
    cd /
    rm -rf -- "$scratch"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

# Child processes also use the scratch directory and write no bytecode.
TMPDIR=$scratch
PYTHONDONTWRITEBYTECODE=1
export TMPDIR PYTHONDONTWRITEBYTECODE
cd -- "$scratch"

printf '%s\n' 'Running demo.py'
python3 -IB "$root/demo.py"

printf '%s\n' 'Running workflows.py'
python3 -IB "$root/workflows.py"

printf '%s\n' 'Running test_adapter.mjs'
PYTHON=$(command -v python3) node --test --test-concurrency=1 "$root/test_adapter.mjs" "$root/test_recheck.mjs"

printf '%s\n' 'All local checks passed'
