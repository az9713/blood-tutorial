#!/bin/sh
# Run the claim audit on the WSL disk and copy the results back: sh notes/audit.sh [safety|loop|grep]
B=$(cd "$(dirname "$0")/../projects" && pwd)
. ~/blood-tools/env.sh
mkdir -p ~/blood-work/projects
cp -r --no-preserve=timestamps "$B"/02-claim-audit "$B"/03-approval-gate ~/blood-work/projects/
cd ~/blood-work/projects/02-claim-audit && time python3 audit.py "$@"; cp results.json "$B"/02-claim-audit/
