#!/bin/sh
# One check with independent limits. Run without --apply for diagnostics.
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python_bin=${POPSTATUS_PYTHON:-python3}
for tool in timeout nice; do
    command -v "$tool" >/dev/null || exit 1
done
ulimit -t 2
ulimit -v 196608
exec timeout -s KILL 12 nice -n 15 "$python_bin" "$here/reconectar.py" "$@"
