#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL=qwen2.5:3b
if [[ -v ULTRON_OLLAMA_MODEL && -n "$ULTRON_OLLAMA_MODEL" ]]; then MODEL="$ULTRON_OLLAMA_MODEL"; fi
if [[ $# -gt 0 ]]; then MODEL="$1"; fi
if [[ ! "$MODEL" =~ ^[A-Za-z0-9._:-]{1,120}$ ]]; then
    printf "%s\n" "Nome de modelo inválido."
    exit 2
fi
if [[ "$(uname -s)" != "Linux" ]]; then
    printf "%s\n" "Este instalador automático do Ollama é destinado ao Linux."
    exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
    sudo apt update
    sudo apt install -y curl
fi

if ! command -v ollama >/dev/null 2>&1; then
    printf "%s\n" "Baixando o instalador oficial do Ollama..."
    installer="$(mktemp)"
    trap 'rm -f "$installer"' EXIT
    curl -fsSL https://ollama.com/install.sh -o "$installer"
    bash "$installer"
    rm -f "$installer"
    trap - EXIT
fi

DATA_DIR="$ROOT_DIR/data"
LOG_FILE="$DATA_DIR/ollama.log"
PID_FILE="$DATA_DIR/ollama.pid"
mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"

api_ready() {
    curl --silent --fail --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null
}

if ! api_ready; then
    service_available=false
    if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files ollama.service --no-legend 2>/dev/null | grep -q '^ollama.service'; then
        service_available=true
    fi
    if [[ "$service_available" == true ]]; then
        sudo systemctl enable --now ollama
    else
        if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
            printf "%s\n" "O processo Ollama já está iniciado; aguardando a API."
        else
            nohup env OLLAMA_HOST=127.0.0.1:11434 ollama serve </dev/null >"$LOG_FILE" 2>&1 &
            echo "$!" >"$PID_FILE"
        fi
    fi
fi

ready=false
for _attempt in $(seq 1 60); do
    if api_ready; then ready=true; break; fi
    sleep 1
done
if [[ "$ready" != true ]]; then
    printf "%s\n" "O Ollama não iniciou. Consulte $LOG_FILE ou systemctl status ollama."
    exit 1
fi

printf "Baixando o modelo local %s...\n" "$MODEL"
ollama pull "$MODEL"

if [[ -x "$ROOT_DIR/.venv/bin/ultron" ]]; then
    "$ROOT_DIR/.venv/bin/ultron" ai use "$MODEL"
elif command -v ultron >/dev/null 2>&1; then
    ultron ai use "$MODEL"
else
    printf "%s\n" "Modelo baixado. Ative a .venv e execute: ultron ai use $MODEL"
fi

printf "%s\n" "Ollama pronto em 127.0.0.1:11434."
printf "Modelo local selecionado: %s\n" "$MODEL"
printf "%s\n" "Nenhuma API paga ou conta em nuvem foi configurada."
