#!/usr/bin/env bash
# Run schema_live.py on a local model through Ollama: no API key, no cost.
#
#   benchmarks/scripts/schema_live_local.sh qwen2.5:3b --pilot              # this Mac: plug it in first
#   benchmarks/scripts/schema_live_local.sh qwen2.5:7b --users 10 --runs 5  # a GPU, e.g. a free Kaggle notebook
#
# Safe to stop and rerun with the same arguments: finished users are kept. On Linux it installs Ollama if
# it is missing. Thinking is switched off for Qwen 3 models: it is slow and can use up the reply limit.
set -euo pipefail
cd "$(dirname "$0")/../.."
model=${1:?usage: schema_live_local.sh MODEL [schema_live.py options]}; shift
py=${PYTHON:-$([ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)}
if ! command -v ollama >/dev/null; then
  [ "$(uname)" = Linux ] || { echo "Install Ollama from https://ollama.com first." >&2; exit 1; }
  curl -fsSL https://ollama.com/install.sh | sh
fi

# Our own server, so the context size is known: the default can be 4096, which would cut the prompt.
export OLLAMA_HOST=127.0.0.1:${SCHEMA_LIVE_PORT:-11435} OLLAMA_CONTEXT_LENGTH=8192 OLLAMA_NUM_PARALLEL=${WORKERS:-1}
ollama serve >/tmp/schema_live_ollama.log 2>&1 & server=$!
trap 'kill $server 2>/dev/null || true' EXIT
for _ in $(seq 60); do curl -sf "$OLLAMA_HOST/api/version" >/dev/null && break; sleep 1; done
ollama pull "$model"

case "$model" in qwen3*) export SCHEMA_LIVE_REASONING=none ;; esac
name=benchmarks/results/schema_live-$(echo "$model" | tr ':/' '__')
case " $* " in *" --pilot "*) name=$name-pilot ;; esac
env LLM_PROVIDER=openai OPENAI_BASE_URL="http://$OLLAMA_HOST/v1" OPENAI_API_KEY=ollama OPENAI_MODEL="$model" \
    LLM_TIMEOUT="${LLM_TIMEOUT:-300}" PYTHONPATH=src \
    "$py" benchmarks/evaluations/schema_live.py --live --workers "${WORKERS:-1}" --out "$name.jsonl" "$@"
