"""Interface de linha de comando do Ultron."""

from __future__ import annotations

import argparse
import sys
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
        description="Assistente pessoal local — ferramentas de inicialização e diagnóstico.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Caminho alternativo para o arquivo TOML de configuração.",
    )
    parser.add_argument("--version", action="version", version=f"Ultron {__version__}")
    commands = parser.add_subparsers(dest="command")

    commands.add_parser("init", help="Cria os diretórios de dados locais.")
    commands.add_parser("config", help="Exibe um resumo das configurações.")

    diagnose = commands.add_parser("diagnose", help="Executa o diagnóstico do ambiente.")
    diagnose.add_argument("--json", action="store_true", help="Exibe o diagnóstico em JSON.")
    return parser


def _print_config(settings: Settings) -> None:
    print(f"Arquivo: {settings.config_path}")
    print(f"Assistente: {settings.assistant.name}")
    print(f"Idioma: {settings.assistant.language}")
    print(f"Palavra de ativação configurada: {settings.assistant.wake_word}")
    print(f"Dispositivo de áudio: {settings.audio.input_device} (-1 = padrão do sistema)")
    print(f"Política de ações: {settings.security.default_policy}")
    print(f"Verificação de locutor obrigatória: {settings.security.require_speaker_verification}")
    print(f"Provedor de IA: {settings.ai.provider}")
    print(f"Modelo local: {settings.ai.model or '(não selecionado)'}")
    print(f"Acesso de rede habilitado: {settings.ai.allow_network}")
    print(f"Diretório de dados: {settings.paths.data_dir}")
    print("PIN: nunca exibido")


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

    if args.command in (None, "diagnose"):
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
            print(f"Diagnóstico do Ultron {__version__}\n")
            for result in results:
                print(f"[{result.status.upper():7}] {result.name}: {result.message}")

        return 1 if any(result.status == "error" for result in results) else 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
