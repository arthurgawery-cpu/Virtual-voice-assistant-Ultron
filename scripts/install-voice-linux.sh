#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v python3.12 >/dev/null 2>&1; then
    printf '%s\n' "Erro: Python 3.12 não foi encontrado."
    exit 1
fi

sudo apt update
sudo apt install -y python3.12-venv libportaudio2 portaudio19-dev

if [[ ! -d .venv ]]; then
    python3.12 -m venv .venv
fi

source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,voice]"
python -m pip install --no-deps "openwakeword==0.6.0"

ultron init
ultron diagnose

printf '\n%s\n' "Dependências de voz instaladas."
printf '%s\n' "Os modelos não foram baixados automaticamente."
printf '%s\n' "Execute: ultron models download-vad"
printf '%s\n' "Execute: ultron models download-whisper --size tiny"
printf '%s\n' "Execute: ultron models download-voice --name pt_BR-cadu-medium"
