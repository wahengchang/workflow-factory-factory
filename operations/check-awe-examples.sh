#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
unset OPENAI_API_KEY OPENAI_IMAGE_MODEL GH_TOKEN GITHUB_TOKEN

echo '== Release checks =='
sh operations/release-test.sh

echo '== Offline Chainq/AWE examples =='
if ! command -v chainq >/dev/null 2>&1; then
    echo 'Install Chainq 1.0.0 and put chainq on PATH before running this check.' >&2
    exit 127
fi
python3 -B tests/runnable_examples.py "$@"
