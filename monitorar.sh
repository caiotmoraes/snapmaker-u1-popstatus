#!/bin/sh
# Run in the foreground under the printer's service manager.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
previous=
trap 'exit 0' TERM INT
while :; do
    if result=$(sh "$here/checar.sh" --apply "$@" 2>&1); then
        interval=60
    else
        interval=180
    fi
    if [ "$result" != "$previous" ]; then
        logger -t popstatus-reconexao -- "$result"
        previous=$result
    fi
    sleep "$interval" &
    wait "$!"
done
