#!/usr/bin/env bash
# Runs the leaderboard rows on ConceptTest-ZH, one `harbor run` per row, all rows at once.
#   harness/run.sh <job-prefix> [harbor flags…]     e.g. harness/run.sh try -l 4
# TASKS picks the task set (default: the public dev rows, built by concept_test/generate.py).
# ATYPICA_BASE_URL picks the Persona API. Keys are read from the repository's .env by
# with_env.py; ENV_NAMES can map differently named .env variables (see with_env.py).
# atypica-persona-1 shortens profiles over the Persona API's 20,000-character limit first (see
# fit_profile in agents/concept_test.py); the shortened profiles are kept in .cache/.
# To add or drop a row, add or comment out its line below.
set -euo pipefail
cd "$(dirname "$0")"
prefix=$1; shift
export PYTHONPATH=. ATYPICA_BASE_URL=${ATYPICA_BASE_URL:-https://atypica.ai}
tasks=${TASKS:-../.cache/tasks/concept-test-zh-dev}
jobs=${JOBS:-../.private/jobs}
env_names=${ENV_NAMES:-ATYPICA_API_KEY MODEL_API_KEY MODEL_OPENAI_BASE_URL MODEL_ANTHROPIC_BASE_URL}

row() {
  local name=$1; shift
  # shellcheck disable=SC2086
  if ../.venv/bin/python with_env.py $env_names -- \
    ../.venv/bin/harbor run -p "$tasks" -o "$jobs" --job-name "$prefix-$name" -n 6 "$@" \
    > "$jobs/$prefix-$name.log" 2>&1; then echo "done $name"; else echo "FAILED $name"; fi
}

mkdir -p "$jobs"
row atypica-persona-1 -a agents.concept_test:PersonaApi "$@" &
row gpt-6.1-terra -a agents.concept_test:BareModel -m gpt-6.1-terra "$@" &
row gpt-6.1-sol -a agents.concept_test:BareModel -m gpt-6.1-sol "$@" &
row others-mean -a oracle "$@" &
wait
