#!/usr/bin/env bash
set -eu
# Builds the fixture repo (with git history) into the working directory.
tmp="$(mktemp -d)"
python3 "$(dirname "$0")/../../eval-support/build_fixtures.py" "$tmp" >/dev/null
cp -R "$tmp/csvexport" .
