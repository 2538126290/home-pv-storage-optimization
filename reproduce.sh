#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -c requirements-lock.txt
python -m unittest discover -s tests -v
python -X utf8 run.py "$@"
