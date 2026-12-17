#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
if [[ -x "$ROOT_DIR/.venv/bin/ultron" ]]; then
    ULTRON=("$ROOT_DIR/.venv/bin/ultron")
elif command -v ultron >/dev/null 2>&1; then
    ULTRON=(ultron)
else
    printf "%s\n" "Ultron não encontrado. Execute primeiro ./scripts/install-full-linux.sh."
    exit 1
fi

"${ULTRON[@]}" init
"${ULTRON[@]}" models download-vad
"${ULTRON[@]}" models download-whisper --size tiny
"${ULTRON[@]}" models download-voice --name pt_BR-cadu-medium
"${ULTRON[@]}" models download-speaker

printf "%s\n" "Modelos locais preparados."
printf "%s\n" "Próximos passos interativos:"
printf "%s\n" "  ultron security set-pin"
printf "%s\n" "  ultron voice enroll"
printf "%s\n" "  ultron voice calibrate"
printf "%s\n" "Treine a ativação portuguesa com ultron wake collect e ultron wake train."
