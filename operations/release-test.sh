#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -B tests/maintenance.py
python3 -B tests/boundaries.py
python3 -B tests/workflow_patterns.py
python3 -B tests/source_grounded_article.py
python3 -B factory-factory/selftest.py
