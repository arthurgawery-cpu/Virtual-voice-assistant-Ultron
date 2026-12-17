"""Interface de linha de comando do Ultron."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from ultron import __version__
from ultron.config import ConfigError, Settings, load_settings
from ultron.diagnostics import diagnostics_as_json, run_diagnostics
from ultron.logging_setup import configure_logging
from ultron.paths import prepare_runtime_directories


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ultron",
        description="Assistente pessoal local — áudio, transcrição e diagnóstico.",
    )
    parser.add_argument(
        "--config", type=Path, default=None,
        help="Caminho alternativo para o arquivo TOML de configuração.",
    )
    parser.add_argument("--version", action="version", version=f"Ultron {__version__}")
    commands = parser.add_subparsers(dest="command")

    commands.add_parser("init", help="Cria os diretórios de dados locais.")
    commands.add_parser("config", help="Exibe um resumo seguro das configurações.")
    commands.add_parser("devices", help="Lista dispositivos de áudio disponíveis.")

    diagnose = commands.add_parser("diagnose", help="Executa o diagnóstico do ambiente.")
    diagnose.add_argument("--json", action="store_true", help="Exibe o diagnóstico em JSON.")

    listen = commands.add_parser("listen", help="Inicia o pipeline de escuta e transcrição local.")
    listen.add_argument("--push-to-talk", action="store_true",
                        help="Usa ENTER no terminal como alternativa aos atalhos globais.")
    listen.add_argument("--listen-only", action="store_true",
                        help="Desativa a resposta falada Piper.")
    listen.add_argument("--once", action="store_true",
                        help="Transcreve uma fala e encerra.")

    speak = commands.add_parser("speak", help="Lê um texto usando a voz Piper local.")
    speak.add_argument("text", nargs="+", help="Texto que será falado.")

    models = commands.add_parser("models", help="Gerencia downloads explícitos de modelos locais.")
    model_commands = models.add_subparsers(dest="models_command", required=True)
    model_commands.add_parser("download-vad", help="Baixa o modelo ONNX do Silero VAD.")
    whisper = model_commands.add_parser("download-whisper", help="Baixa um modelo faster-whisper.")
    whisper.add_argument("--size", choices=("tiny", "base", "small"), default="tiny")
    voice = model_commands.add_parser("download-voice", help="Baixa uma voz brasileira do Piper.")
    voice.add_argument("--name", choices=("pt_BR-cadu-medium", "pt_BR-jeff-medium"),
                       default="pt_BR-cadu-medium")
    model_commands.add_parser("prepare-wakeword",
                              help="Baixa apenas os modelos auxiliares openWakeWord.")
    return parser


def _print_config(settings: Settings) -> None:
    print(f"Arquivo: {settings.config_path}")
    print(f"Assistente: {settings.assistant.name}")
    print(f"Idioma: {settings.assistant.language}")
    print(f"Palavra de ativação: {settings.assistant.wake_word}")
    print(f"Modo de ativação: {settings.voice.activation_mode}")
    print(f"Atalho: {settings.voice.activation_hotkey}")
    print(f"Dispositivo de entrada: {settings.audio.input_device} (-1 = padrão)")
    print(f"Dispositivo de saída: {settings.audio.output_device} (-1 = padrão)")
    print(f"Modelo Whisper: {settings.voice.whisper_model}")
    print(f"Política de ações: {settings.security.default_policy}")
    print(f"Verificação de locutor obrigatória: {settings.security.require_speaker_verification}")
    print(f"Provedor de IA: {settings.ai.provider}")
    print(f"Acesso de rede habilitado: {settings.ai.allow_network}")
    print(f"Diretório de dados: {settings.paths.data_dir}")
    print("PIN: nunca exibido")


def _list_devices() -> int:
    try:
        import sounddevice as sd
    except ImportError:
        print("sounddevice ausente. Instale com: python -m pip install -e '.[audio]'.")
        return 1
    try:
        devices = sd.query_devices()
        print("Dispositivos de áudio:")
        for index, device in enumerate(devices):
            inputs = int(device.get("max_input_channels", 0))
            outputs = int(device.get("max_output_channels", 0))
            if inputs or outputs:
                flags = []
                if inputs:
                    flags.append(f"entrada: {inputs} canal(is)")
                if outputs:
                    flags.append(f"saída: {outputs} canal(is)")
                print(f"  [{index}] {device['name']} — {', '.join(flags)}")
        print(f"Dispositivo padrão: entrada={sd.default.device[0]}, saída={sd.default.device[1]}")
        return 0
    except Exception as exc:
        print(f"Falha ao consultar dispositivos: {exc}", file=sys.stderr)
        return 1


def _run_models_command(args: argparse.Namespace, settings: Settings) -> int:
    from ultron.voice.models import (
        download_piper_voice,
        download_silero_vad,
        download_whisper_model,
        prepare_wakeword_assets,
    )

    try:
        if args.models_command == "download-vad":
            result = download_silero_vad(settings)
        elif args.models_command == "download-whisper":
            result = download_whisper_model(settings, args.size)
        elif args.models_command == "download-voice":
            result = download_piper_voice(settings, args.name)
        else:
            result = prepare_wakeword_assets(settings)
        print(result)
        return 0
    except Exception as exc:
        print(f"Falha no download/preparação do modelo: {exc}", file=sys.stderr)
        return 1


def _run_speak(text: str, settings: Settings) -> int:
    from ultron.voice.hotkeys import HotkeyController
    from ultron.voice.tts import PiperSpeaker

    controls = None
    try:
        speaker = PiperSpeaker(
            settings.project_root / settings.voice.piper_voice_path,
            output_device=settings.audio.output_device,
        )
        controls = HotkeyController(
            settings.voice.activation_hotkey,
            settings.voice.interrupt_hotkey,
            settings.security.emergency_stop_hotkey,
        )
        controls.start()
        speaker.start(text, settings.audio.output_volume, settings.audio.speech_rate)
        while speaker.is_playing():
            if controls.interrupt_event.is_set() or controls.stop_event.is_set():
                speaker.stop()
                break
            time.sleep(0.03)
        return 0
    except Exception as exc:
        print(f"Não foi possível falar o texto: {exc}", file=sys.stderr)
        return 1
    finally:
        if controls is not None:
            controls.stop()


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

    try:
        settings = load_settings(args.config)
    except ConfigError as exc:
        print(f"Erro de configuração: {exc}", file=sys.stderr)
        return 2

    if args.command == "config":
        _print_config(settings)
        return 0
    if args.command == "devices":
        return _list_devices()
    if args.command == "models":
        return _run_models_command(args, settings)
    if args.command == "speak":
        return _run_speak(" ".join(args.text), settings)

    if args.command == "listen":
        from ultron.voice.engine import VoiceEngine

        try:
            prepare_runtime_directories(settings)
            configure_logging(settings)
            return VoiceEngine(
                settings,
                push_to_talk=args.push_to_talk,
                listen_only=args.listen_only,
                once=args.once,
            ).run()
        except Exception as exc:
            print(f"Não foi possível iniciar o pipeline de voz: {exc}", file=sys.stderr)
            return 1

    if args.command == "init":
        try:
            paths = prepare_runtime_directories(settings)
            configure_logging(settings)
        except OSError as exc:
            print(f"Não foi possível inicializar os diretórios: {exc}", file=sys.stderr)
            return 1
        print("Estrutura local criada:")
        print(f"  Dados: {paths.data_dir}")
        print(f"  Modelos: {paths.models_dir}")
        print(f"  Perfil de voz: {paths.voice_profile_dir}")
        print(f"  Logs: {paths.logs_dir}")
        print(f"  Banco de memória (futuro): {paths.memory_db}")
        return 0

    try:
        prepare_runtime_directories(settings)
        configure_logging(settings)
        results = run_diagnostics(settings)
    except OSError as exc:
        print(f"Falha ao preparar o ambiente: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "json", False):
        print(diagnostics_as_json(results))
    else:
        print(f"Diagnóstico do Ultron {__version__}\\n")
        for result in results:
            print(f"[{result.status.upper():7}] {result.name}: {result.message}")
    return 1 if any(result.status == "error" for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
