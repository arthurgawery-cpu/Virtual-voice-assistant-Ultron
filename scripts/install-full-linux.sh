#!/usr/bin/env bash
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

command -v python3.12 >/dev/null 2>&1 || {
    printf '%s\n' "Erro: Python 3.12 não foi encontrado."
    exit 1
}

sudo apt update
sudo apt install -y python3.12-venv python3-tk scrot xclip wmctrl mpv brightnessctl libnotify-bin libportaudio2 portaudio19-dev pulseaudio-utils xdg-utils libgomp1

if [[ ! -d .venv ]]; then
    python3.12 -m venv .venv
fi

source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[dev,voice,speaker,desktop,automation,documents,desktop-control,browser-control,wake-training]"

ultron init
ultron diagnose
printf '\n%s\n' "Dependências completas instaladas. Os modelos precisam ser baixados pelo guia docs/PRODUCT_SETUP.md."
