#!/bin/sh
# Run the test suite in Docker (Home Assistant does not run on Windows).
# Usage: sh dev/test.sh [pytest args]
set -e
cd "$(dirname "$0")/.."
docker build -q -t petkeeper-test -f dev/Dockerfile.test . >/dev/null
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W 2>/dev/null || pwd):/repo" petkeeper-test python -m pytest -p no:cacheprovider "$@"
