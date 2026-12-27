#!/bin/sh
# The judge. Docker must run. The host needs only Python 3, no packages.
#   sh check.sh        use the texts that are saved in out/ (seconds)
#   sh check.sh full   build the image and visit the 20 pages again first (minutes)
cd "$(dirname "$0")" || exit 1
py=python3
$py -c '' 2>/dev/null || py=python   # on Windows, python3 can be a stub that does nothing
if [ "$1" = full ]; then
    echo "mode: full"
    $py audit.py build && $py audit.py run || exit 1
else
    echo "mode: saved texts"
fi
exec $py audit.py check
