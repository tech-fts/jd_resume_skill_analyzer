#!/usr/bin/env bash
# Install Ollama if needed, then download the project's small resume model.
set -euo pipefail

model="qwen2.5:0.5b"
export OLLAMA_HOST="127.0.0.1:11434"
server_pid=""
log_file=""

cleanup() {
    if [[ -n "$server_pid" ]]; then
        kill "$server_pid" 2>/dev/null || true
        wait "$server_pid" 2>/dev/null || true
    fi
    if [[ -n "$log_file" ]]; then
        rm -f "$log_file"
    fi
}
trap cleanup EXIT

if ! command -v curl >/dev/null 2>&1; then
    echo "Install curl first: sudo apt-get install curl" >&2
    exit 1
fi

if ! command -v ollama >/dev/null 2>&1; then
    echo "Installing Ollama using its official Linux installer..."
    curl -fsSL https://ollama.com/install.sh | sh
fi

server_ready() {
    curl --silent --fail --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null
}

if ! server_ready; then
    echo "Starting a temporary Ollama server for the download..."
    log_file=$(mktemp)
    ollama serve >"$log_file" 2>&1 &
    server_pid=$!
    for ((attempt = 0; attempt < 30; attempt++)); do
        if server_ready; then
            break
        fi
        sleep 1
    done
    if ! server_ready; then
        echo "Ollama did not start. Server output:" >&2
        cat "$log_file" >&2
        exit 1
    fi
fi

ollama pull "$model"
echo
echo "Model ready: $model"
echo "If the Ollama service is not running, run 'ollama serve' in another terminal."
echo "Then run these settings in your backend terminal:"
echo "export OLLAMA_MODEL=$model"
echo "export RESUME_LLM_MODE=fallback"
echo "export OLLAMA_BASE_URL=http://localhost:11434"
echo "export LLM_TIMEOUT=180"
