#!/bin/bash
set -euo pipefail
mkdir -p /logs/verifier
python3 /tests/score.py /app/answers.json /tests/gold.json /logs/verifier/reward.json
