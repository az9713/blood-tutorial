#!/bin/sh
# Copy projects/ to the WSL disk and run one command there: sh notes/w.sh 01-ledger 'blood check'
B=$(cd "$(dirname "$0")/../projects" && pwd)
. ~/blood-tools/env.sh
mkdir -p ~/blood-work/projects
cp -r --no-preserve=timestamps "$B"/$1 ~/blood-work/projects/
cd ~/blood-work/projects/$1 && eval "$2"
