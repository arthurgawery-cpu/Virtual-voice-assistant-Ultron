#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v python3.12 >/dev/null 2>&1; then
    printf '%s\n' "Erro: Python 3.12 não foi encontrado. Instale Python 3.12 e python3.12-venv."
    exit 1
fi

if ! dpkg-query -W -f='${Status}' libportaudio2 2>/dev/null | grep -q "install ok installed"; then
    printf '%s\n' "Aviso: libportaudio2 não parece instalado."
    printf '%s\n' "No Linux Mint/Ubuntu: sudo apt install libportaudio2 portaudio19-dev"
fi

python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,audio]"

ultron init
ultron diagnose

printf '\n%s\n' "Instalação da Etapa 1 concluída."
