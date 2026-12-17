"""Interface de linha de comando completa do Ultron."""

from __future__ import annotations

import argparse
import getpass
import re
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ultron import __version__
from ultron.config import ConfigError, Settings, load_settings
from ultron.diagnostics import diagnostics_as_json, run_diagnostics
from ultron.logging_setup import configure_logging
from ultron.memory import MemoryStore
from ultron.paths import get_runtime_paths, prepare_runtime_directories
from ultron.security import SecurityManager


def _parser() -> argparse.ArgumentParser:
    parser=argparse.ArgumentParser(prog="ultron",description="Assistente local em português brasileiro.")
    parser.add_argument("--config",type=Path,default=None,help="Arquivo TOML alternativo.")
    parser.add_argument("--version",action="version",version=f"Ultron {__version__}")
    commands=parser.add_subparsers(dest="command")
    commands.add_parser("init",help="Inicializa dados e banco SQLite.")
    commands.add_parser("config",help="Mostra configurações sem expor segredos.")
    commands.add_parser("devices",help="Lista dispositivos de áudio.")
    diag=commands.add_parser("diagnose",help="Verifica o ambiente e os modelos.")
    diag.add_argument("--json",action="store_true")

    listen=commands.add_parser("listen",help="Inicia o assistente de voz.")
    listen.add_argument("--push-to-talk",action="store_true")
    listen.add_argument("--listen-only",action="store_true")
    listen.add_argument("--once",action="store_true")
    speak=commands.add_parser("speak",help="Fala texto com Piper local.")
    speak.add_argument("text",nargs="+")

    models=commands.add_parser("models",help="Downloads explícitos de modelos.")
    mc=models.add_subparsers(dest="models_command",required=True)
    mc.add_parser("download-vad")
    whisper=mc.add_parser("download-whisper")
    whisper.add_argument("--size",choices=("tiny","base","small"),default="tiny")
    voice=mc.add_parser("download-voice")
    voice.add_argument("--name",choices=("pt_BR-cadu-medium","pt_BR-jeff-medium"),default="pt_BR-cadu-medium")
    mc.add_parser("download-speaker")
    mc.add_parser("prepare-wakeword")

    voicecmd=commands.add_parser("voice",help="Cadastro e teste de identidade vocal.")
    vc=voicecmd.add_subparsers(dest="voice_command",required=True)
    vc.add_parser("enroll",help="Cadastro guiado com cinco frases.")
    test=vc.add_parser("test",help="Testa pontuação de semelhança do locutor.")
    test.add_argument("--label",choices=("owner","stranger"),default=None)
    vc.add_parser("metrics",help="Mostra aceitações/rejeições registradas.")
    vc.add_parser("remove-profile",help="Apaga o perfil biométrico local.")

    ai=commands.add_parser("ai",help="Gerencia a IA local Ollama.")
    ac=ai.add_subparsers(dest="ai_command",required=True)
    ac.add_parser("status")
    ac.add_parser("models")
    use=ac.add_parser("use")
    use.add_argument("model")
    pull=ac.add_parser("pull")
    pull.add_argument("model")

    ask=commands.add_parser("ask",help="Conversa por texto com o modelo local.")
    ask.add_argument("text",nargs="+")

    plugins=commands.add_parser("plugins",help="Gerencia plugins e permissões.")
    pc=plugins.add_subparsers(dest="plugin_command",required=True)
    pc.add_parser("list")
    info=pc.add_parser("info"); info.add_argument("plugin_id")
    enable=pc.add_parser("enable"); enable.add_argument("plugin_id")
    disable=pc.add_parser("disable"); disable.add_argument("plugin_id")
    pc.add_parser("reload")
    install=pc.add_parser("install"); install.add_argument("source")
    remove=pc.add_parser("remove"); remove.add_argument("plugin_id")

    security=commands.add_parser("security",help="Configura PIN local e auditoria.")
    sc=security.add_subparsers(dest="security_command",required=True)
    sc.add_parser("set-pin")
    sc.add_parser("status")
    sc.add_parser("audit")

    memory=commands.add_parser("memory",help="Gerencia preferências persistentes.")
    mm=memory.add_subparsers(dest="memory_command",required=True)
    mm.add_parser("list")
    mset=mm.add_parser("set"); mset.add_argument("key"); mset.add_argument("value")
    mdel=mm.add_parser("delete"); mdel.add_argument("key")

    notes=commands.add_parser("notes",help="Gerencia notas locais.")
    nc=notes.add_subparsers(dest="notes_command",required=True)
    nadd=nc.add_parser("add"); nadd.add_argument("title"); nadd.add_argument("--content",required=True)
    nlist=nc.add_parser("list"); nlist.add_argument("--query",default="")
    ndel=nc.add_parser("delete"); ndel.add_argument("id",type=int)

    tasks=commands.add_parser("tasks",help="Gerencia tarefas.")
    tc=tasks.add_subparsers(dest="tasks_command",required=True)
    tadd=tc.add_parser("add"); tadd.add_argument("title"); tadd.add_argument("--due",default=None)
    tc.add_parser("list")
    tdone=tc.add_parser("done"); tdone.add_argument("id",type=int)

    reminders=commands.add_parser("reminders",help="Gerencia lembretes persistentes.")
    rc=reminders.add_subparsers(dest="reminders_command",required=True)
    radd=rc.add_parser("add"); radd.add_argument("message")
    rwhen=radd.add_mutually_exclusive_group(required=True)
    rwhen.add_argument("--in",dest="in_duration")
    rwhen.add_argument("--at",dest="at_time")
    rc.add_parser("list")
    rdone=rc.add_parser("done"); rdone.add_argument("id",type=int)

    timer=commands.add_parser("timer",help="Inicia um temporizador local.")
    timer.add_argument("duration",help="Exemplos: 30s, 5m, 1h")
    timer.add_argument("--label",default="Temporizador")

    commands.add_parser("desktop",help="Abre a interface gráfica.")
    autostart=commands.add_parser("autostart",help="Configura início junto ao sistema.")
    at=autostart.add_subparsers(dest="autostart_command",required=True)
    at.add_parser("enable"); at.add_parser("disable"); at.add_parser("status")
    return parser


def _store(settings:Settings)->MemoryStore:
    return MemoryStore(get_runtime_paths(settings).memory_db)


def _security(settings:Settings)->SecurityManager:
    return SecurityManager(settings,_store(settings))


def _confirm(action:str)->bool:
    answer=input(f"Confirma '{action}'? [s/N] ").strip().casefold()
    return answer in {"s","sim","y","yes","confirmar"}


def _pin()->str | None:
    try:
        return getpass.getpass("PIN: ")
    except (EOFError,KeyboardInterrupt):
        return None


def _print_config(settings:Settings)->None:
    print(f"Ultron {__version__}")
    print(f"Configuração: {settings.config_path}")
    print(f"Idioma: {settings.assistant.language}")
    print(f"Wake word: {settings.assistant.wake_word} ({settings.voice.activation_mode})")
    print(f"Atalho: {settings.voice.activation_hotkey}")
    print(f"Microfone/saída: {settings.audio.input_device}/{settings.audio.output_device}")
    print(f"Whisper: {settings.voice.whisper_model}")
    print(f"Speaker verification: {settings.security.require_speaker_verification}")
    print(f"Limite de locutor: {settings.security.speaker_threshold:.2f}")
    print(f"Ollama: {settings.ai.base_url} | modelo: {settings.ai.model or '(não selecionado)'}")
    print(f"Dados: {settings.paths.data_dir}")
    print(f"PIN configurado: {'sim' if _security(settings).has_pin() else 'não'}")


def _list_devices()->int:
    try:
        import sounddevice as sd
        for index,device in enumerate(sd.query_devices()):
            inputs=int(device.get("max_input_channels",0))
            outputs=int(device.get("max_output_channels",0))
            if inputs or outputs:
                print(f"[{index}] {device['name']} | entrada={inputs} | saída={outputs}")
        print(f"Padrão: entrada={sd.default.device[0]} saída={sd.default.device[1]}")
        return 0
    except Exception as exc:
        print(f"Falha ao consultar áudio: {exc}",file=sys.stderr)
        return 1


def _record_sample(settings:Settings,seconds:float=5.0)->Any:
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError("Instale as dependências de áudio antes do cadastro.") from exc
    device=None if settings.audio.input_device<0 else settings.audio.input_device
    print(f"Gravando por {seconds:.0f} segundos... fale normalmente.")
    sample=sd.rec(
        int(seconds*settings.audio.sample_rate),
        samplerate=settings.audio.sample_rate,
        channels=1,
        dtype="float32",
        device=device,
    )
    sd.wait()
    result=np.asarray(sample,dtype=np.float32).reshape(-1)
    if result.size==0 or float(np.max(np.abs(result)))<0.005:
        raise RuntimeError("Áudio vazio ou muito baixo. Verifique o microfone.")
    return result


def _speaker_model_path(settings:Settings)->Path:
    path=Path(settings.security.speaker_model_path).expanduser()
    return path.resolve() if path.is_absolute() else (settings.project_root/path).resolve()


def _speaker_profile_path(settings:Settings)->Path:
    path=Path(settings.security.speaker_profile_path).expanduser()
    return path.resolve() if path.is_absolute() else (settings.project_root/path).resolve()


def _voice_command(args:argparse.Namespace,settings:Settings)->int:
    from ultron.speaker import SpeakerVerificationError,SpeakerVerifier
    verifier:SpeakerVerifier | None=None
    model_path=_speaker_model_path(settings)
    profile_path=_speaker_profile_path(settings)
    try:
        if args.voice_command=="enroll":
            if not (model_path/"hyperparams.yaml").is_file():
                raise RuntimeError("Modelo ECAPA não encontrado. Execute 'ultron models download-speaker'.")
            verifier=SpeakerVerifier(
                model_path,profile_path,settings.security.speaker_threshold,require_profile=False
            )
            phrases=[
                "Meu nome é Arthur e estou cadastrando minha voz.",
                "Este é meu assistente pessoal chamado Ultron.",
                "Hoje estou registrando uma nova frase de voz.",
                "Minha voz deve ser reconhecida somente neste computador.",
                "Cadastro biométrico concluído com segurança.",
            ]
            samples=[]
            print("Cadastro guiado: use seu microfone, varie um pouco a distância e mantenha a fala natural.")
            for index,phrase in enumerate(phrases,1):
                input(f"Frase {index}/5: {phrase}\nPressione ENTER quando estiver pronto.")
                samples.append(_record_sample(settings,5.0))
            saved=verifier.enroll(samples)
            print(f"Perfil biométrico salvo localmente: {saved}")
            print("Nenhum áudio bruto foi preservado; somente embeddings ECAPA.")
            return 0
        if args.voice_command=="remove-profile":
            if not profile_path.is_file():
                print("Nenhum perfil cadastrado.")
                return 0
            if not _confirm("apagar o perfil biométrico local"):
                print("Cancelado.")
                return 1
            profile_path.unlink(missing_ok=True)
            profile_path.with_suffix(".json").unlink(missing_ok=True)
            print("Perfil local apagado.")
            return 0
        if args.voice_command=="metrics":
            metrics=_store(settings).speaker_metrics()
            print(f"Aceitos: {metrics['accepted']}")
            print(f"Rejeitados: {metrics['rejected']}")
            print(f"Falsas aceitações rotuladas: {metrics['false_accepts']}")
            print(f"Falsas rejeições rotuladas: {metrics['false_rejects']}")
            print("As taxas exigem amostras de teste rotuladas como owner/stranger.")
            return 0
        verifier=SpeakerVerifier(model_path,profile_path,settings.security.speaker_threshold)
        input("Fale uma frase natural por 5 segundos. Pressione ENTER para gravar.")
        audio=_record_sample(settings,5.0)
        accepted,score=verifier.verify(audio)
        expected=None if args.label is None else args.label=="owner"
        _store(settings).record_speaker_event(score,accepted,expected)
        print(f"Pontuação de semelhança: {score:.4f} | limiar: {verifier.threshold:.2f}")
        print("Locutor aceito." if accepted else "Locutor rejeitado.")
        return 0 if accepted else 1
    except (RuntimeError,SpeakerVerificationError,ValueError) as exc:
        print(f"Falha na verificação de locutor: {exc}",file=sys.stderr)
        return 1


def _models_command(args:argparse.Namespace,settings:Settings)->int:
    try:
        from ultron.voice.models import (
            download_piper_voice,download_silero_vad,download_whisper_model,prepare_wakeword_assets
        )
        if args.models_command=="download-vad":
            result=download_silero_vad(settings)
        elif args.models_command=="download-whisper":
            result=download_whisper_model(settings,args.size)
        elif args.models_command=="download-voice":
            result=download_piper_voice(settings,args.name)
        elif args.models_command=="download-speaker":
            from ultron.speaker import download_speaker_model
            result=f"Modelo ECAPA disponível em {download_speaker_model(_speaker_model_path(settings))}"
        else:
            result=prepare_wakeword_assets(settings)
        print(result)
        return 0
    except Exception as exc:
        print(f"Falha ao preparar modelo: {exc}",file=sys.stderr)
        return 1


def _ai_command(args:argparse.Namespace,settings:Settings)->int:
    from ultron.ollama import OllamaClient,OllamaError
    client=OllamaClient(settings.ai.base_url,settings.ai.model)
    try:
        if args.ai_command=="status":
            models=client.list_models()
            print(f"Ollama local disponível; modelo configurado: {settings.ai.model or '(nenhum)'}")
            for item in models:
                print(f"- {item.get('name','desconhecido')}")
            return 0
        if args.ai_command=="models":
            for item in client.list_models():
                print(f"{item.get('name','?')} | {item.get('size',0)} bytes")
            return 0
        if args.ai_command=="pull":
            print(f"Baixando {args.model} via Ollama local. O download acessa a internet.")
            for status in client.pull_model(args.model):
                print(status)
            return 0
        model=args.model
        if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,120}",model):
            raise ValueError("Identificador de modelo inválido.")
        content=settings.config_path.read_text(encoding="utf-8")
        pattern=r"(?ms)(\[ai\].*?^model\s*=\s*)\"[^\"]*\""
        updated, count = re.subn(
            pattern,
            lambda match: str(match.group(1)) + f'"{model}"',
            content,
            count=1,
        )
        if count!=1:
            raise RuntimeError("Não localizei [ai].model no TOML.")
        settings.config_path.write_text(updated,encoding="utf-8")
        print(f"Modelo configurado: {model}")
        print(f"Para baixar: ultron ai pull {model}")
        return 0
    except (OllamaError,ValueError,RuntimeError,OSError) as exc:
        print(f"Falha no Ollama: {exc}",file=sys.stderr)
        return 1


def _plugins_command(args:argparse.Namespace,settings:Settings)->int:
    from ultron.assistant import AssistantCore
    core=AssistantCore(settings)
    manager=core.plugins
    try:
        if args.plugin_command=="list":
            for item in manager.list_plugins():
                status="ATIVO" if item["enabled"] else "DESATIVADO"
                print(f"{item['id']} v{item['version']} [{status}] — {item['description']}")
            return 0
        if args.plugin_command=="info":
            manifest=manager.describe(args.plugin_id)
            print(f"{manifest.name} v{manifest.version} ({manifest.plugin_id})")
            print(manifest.description)
            print("Permissões solicitadas:")
            for permission in manifest.permissions:
                print(f"- {permission}")
            print("Comandos:")
            for command in manifest.commands:
                print(f"- {command.name} [{command.risk}]: {command.description}")
            return 0
        if args.plugin_command=="enable":
            manifest=manager.describe(args.plugin_id)
            print(f"Plugin: {manifest.name}")
            print("Permissões que serão concedidas:")
            for permission in manifest.permissions:
                print(f"- {permission}")
            if not _confirm("ativar plugin e conceder as permissões acima"):
                print("Ativação cancelada.")
                return 1
            if not core.security.authorize("plugins.enable", "pin", pin=_pin):
                print("Ativação bloqueada: configure e informe o PIN.")
                return 1
            manager.enable(args.plugin_id)
            print("Plugin ativado.")
            return 0
        if args.plugin_command=="disable":
            manager.disable(args.plugin_id)
            print("Plugin desativado.")
            return 0
        if args.plugin_command=="reload":
            errors=manager.reload_enabled()
            print("Plugins recarregados.")
            for error in errors:
                print(f"ERRO: {error}")
            return 1 if errors else 0
        if args.plugin_command=="install":
            source = Path(args.source).expanduser().resolve()
            manifest = manager._read_manifest(source)
            print(f"Plugin: {manifest.name} v{manifest.version}")
            print("Permissões declaradas:")
            for permission in manifest.permissions:
                print(f"- {permission}")
            if not _confirm("instalar este código Python como plugin desativado"):
                return 1
            if not core.security.authorize("plugins.install", "pin", pin=_pin):
                print("Instalação bloqueada: configure e informe o PIN.")
                return 1
            manager.install(source)
            print("Plugin instalado e mantido desativado até ativação explícita.")
            return 0
        if not core.security.authorize("plugins.remove", "pin", pin=_pin):
            print("Remoção bloqueada: configure e informe PIN.")
            return 1
        manager.remove(args.plugin_id)
        print("Plugin removido.")
        return 0
    except Exception as exc:
        print(f"Falha no gerenciador de plugins: {exc}",file=sys.stderr)
        return 1


def _security_command(args:argparse.Namespace,settings:Settings)->int:
    manager=_security(settings)
    if args.security_command=="status":
        print(f"PIN configurado: {'sim' if manager.has_pin() else 'não'}")
        print(f"Política padrão: {settings.security.default_policy}")
        print(f"Verificação de locutor: {'obrigatória' if settings.security.require_speaker_verification else 'desativada'}")
        return 0
    if args.security_command=="audit":
        for entry in _store(settings).list_actions(100):
            print(f"{entry['happened_at']} | {entry['risk']} | {entry['outcome']} | {entry['action']}")
        return 0
    first=getpass.getpass("Novo PIN (mínimo 6 dígitos): ")
    second=getpass.getpass("Confirme o PIN: ")
    if first!=second:
        print("Os PINs não coincidem.",file=sys.stderr)
        return 1
    try:
        manager.set_pin(first)
    except ValueError as exc:
        print(exc,file=sys.stderr)
        return 1
    print("PIN salvo com derivação scrypt em arquivo local privado.")
    return 0


def _memory_command(args:argparse.Namespace,settings:Settings)->int:
    store=_store(settings)
    if args.memory_command=="list":
        values=store.get_preferences()
        for key,value in values.items():
            print(f"{key}: {value}")
    elif args.memory_command=="set":
        store.set_preference(args.key,args.value)
        print("Preferência salva.")
    else:
        print("Preferência removida." if store.delete_preference(args.key) else "Chave não encontrada.")
    return 0


def _productivity_command(args:argparse.Namespace,settings:Settings)->int:
    store=_store(settings)
    if args.command=="notes":
        if args.notes_command=="add":
            note_id=store.add_note(args.title,args.content)
            print(f"Nota salva: {note_id}")
        elif args.notes_command=="list":
            for item in store.list_notes(args.query):
                print(f"[{item['id']}] {item['title']} — {str(item['content'])[:120]}")
        else:
            print("Nota removida." if store.delete_note(args.id) else "Nota não encontrada.")
        return 0
    if args.command=="tasks":
        if args.tasks_command=="add":
            if args.due:
                datetime.fromisoformat(args.due)
            print(f"Tarefa criada: {store.add_task(args.title,args.due)}")
        elif args.tasks_command=="list":
            for item in store.list_tasks():
                print(f"[{item['id']}] {item['title']} | prazo: {item['due_at'] or 'sem prazo'}")
        else:
            print("Tarefa concluída." if store.complete_task(args.id) else "Tarefa não encontrada.")
        return 0
    if args.reminders_command=="add":
        if args.in_duration:
            match=re.fullmatch(r"(\d+)(s|m|h|d)",args.in_duration.lower())
            if not match:
                print("Duração inválida; use 30s, 5m, 1h ou 1d.",file=sys.stderr)
                return 1
            amount=int(match.group(1))
            unit=match.group(2)
            delta={"s":timedelta(seconds=amount),"m":timedelta(minutes=amount),
                   "h":timedelta(hours=amount),"d":timedelta(days=amount)}[unit]
            when=datetime.now().astimezone()+delta
        else:
            when=datetime.fromisoformat(args.at_time)
            if when.tzinfo is None:
                print("Informe fuso horário no formato ISO-8601.",file=sys.stderr)
                return 1
        print(f"Lembrete criado: {store.add_reminder(args.message,when.astimezone().isoformat())}")
    elif args.reminders_command=="list":
        for item in store.list_reminders():
            print(f"[{item['id']}] {item['remind_at']} — {item['message']}")
    else:
        print("Lembrete concluído." if store.complete_reminder(args.id) else "Lembrete não encontrado.")
    return 0


def _timer(args:argparse.Namespace, settings:Settings)->int:
    match=re.fullmatch(r"(\d+)(s|m|h)",args.duration.lower())
    if not match:
        print("Duração inválida. Use 30s, 5m ou 1h.",file=sys.stderr)
        return 1
    amount=int(match.group(1))
    seconds=amount*{"s":1,"m":60,"h":3600}[match.group(2)]
    print(f"{args.label}: {seconds} segundos.")
    try:
        while seconds>0:
            time.sleep(min(1,seconds))
            seconds-=1
    except KeyboardInterrupt:
        print("Temporizador cancelado.")
        return 130
    print(f"ALARME: {args.label}")
    try:
        from ultron.tts import speak_text
        speak_text("Seu temporizador terminou.",load_settings())
    except Exception:
        print("\a",end="",flush=True)
    return 0


def _speak(text:str,settings:Settings)->int:
    from ultron.voice.tts import PiperSpeaker
    path=Path(settings.voice.piper_voice_path).expanduser()
    if not path.is_absolute():
        path=(settings.project_root/path).resolve()
    try:
        speaker=PiperSpeaker(path,settings.audio.output_device)
        speaker.start(text,settings.audio.output_volume,settings.audio.speech_rate)
        while speaker.is_playing():
            time.sleep(0.05)
        speaker.stop()
        return 0
    except Exception as exc:
        print(f"Não foi possível falar: {exc}",file=sys.stderr)
        return 1


def _main(argv:Sequence[str]|None=None)->int:
    parser=_parser()
    args=parser.parse_args(argv)
    try:
        settings=load_settings(args.config)
    except ConfigError as exc:
        print(f"Configuração inválida: {exc}",file=sys.stderr)
        return 2

    if args.command=="config":
        _print_config(settings); return 0
    if args.command=="devices":
        return _list_devices()
    if args.command=="models":
        return _models_command(args,settings)
    if args.command=="voice":
        return _voice_command(args,settings)
    if args.command=="ai":
        return _ai_command(args,settings)
    if args.command=="plugins":
        return _plugins_command(args,settings)
    if args.command=="security":
        return _security_command(args,settings)
    if args.command=="memory":
        return _memory_command(args,settings)
    if args.command in {"notes","tasks","reminders"}:
        return _productivity_command(args,settings)
    if args.command=="timer":
        return _timer(args,settings)
    if args.command=="speak":
        return _speak(" ".join(args.text),settings)
    if args.command=="ask":
        from ultron.assistant import AssistantCore
        core=AssistantCore(settings)
        print(core.handle(" ".join(args.text),confirm=_confirm,pin=_pin))
        return 0
    if args.command=="listen":
        from ultron.voice.engine import VoiceEngine
        try:
            prepare_runtime_directories(settings)
            configure_logging(settings)
            return VoiceEngine(settings,args.push_to_talk,args.listen_only,args.once).run()
        except Exception as exc:
            print(f"Não foi possível iniciar o Ultron: {exc}",file=sys.stderr)
            return 1
    if args.command=="desktop":
        try:
            from ultron.desktop import run_desktop
            return run_desktop(settings)
        except Exception as exc:
            print(f"Interface gráfica indisponível: {exc}",file=sys.stderr)
            return 1
    if args.command=="autostart":
        from ultron.autostart import manage_autostart
        return manage_autostart(args.autostart_command)
    if args.command=="init":
        paths=prepare_runtime_directories(settings)
        configure_logging(settings)
        _store(settings)
        print(f"Dados: {paths.data_dir}")
        print(f"Modelos: {paths.models_dir}")
        print(f"Voz: {paths.voice_profile_dir}")
        print(f"Logs: {paths.logs_dir}")
        print(f"SQLite: {paths.memory_db}")
        return 0
    prepare_runtime_directories(settings)
    configure_logging(settings)
    results=run_diagnostics(settings)
    if getattr(args,"json",False):
        print(diagnostics_as_json(results))
    else:
        for result in results:
            print(f"[{result.status.upper():7}] {result.name}: {result.message}")
    return 1 if any(item.status=="error" for item in results) else 0


def main(argv:Sequence[str]|None=None)->int:
    try:
        return _main(argv)
    except KeyboardInterrupt:
        print("\nOperação cancelada.")
        return 130


if __name__=="__main__":
    raise SystemExit(main())
