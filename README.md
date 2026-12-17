# Ultron — assistente pessoal local

Assistente de voz em português brasileiro com execução local, autenticação vocal, memória SQLite, ferramentas seguras e plugins.

**Versão:** 0.3.0 | **Python:** 3.12+ | **Licença:** GPL-3.0-or-later

> As etapas 1–7 estão integradas no código. O primeiro uso exige downloads/cadastro de modelos, PIN e perfil vocal. A wake word “Ultron” requer classificador ONNX treinado especificamente em português; até lá, Ctrl+Espaço é a ativação funcional. Hardware de áudio e interface precisam de validação no seu PC.

## Instalação — Linux Mint / Ubuntu

~~~bash
sudo apt update
sudo apt install -y git python3.12 python3.12-venv libportaudio2 portaudio19-dev pulseaudio-utils xdg-utils libgomp1
git clone https://github.com/arthurgawery-cpu/Virtual-voice-assistant-Ultron.git
cd Virtual-voice-assistant-Ultron
./scripts/install-full-linux.sh
source .venv/bin/activate
~~~

Windows PowerShell: scripts/install-full-windows.ps1.

A instalação inclui PyTorch CPU, SpeechBrain, PySide6 e dependências de voz. Os pesos de modelos não são baixados automaticamente.

## Configuração inicial

~~~bash
ultron init
ultron models download-vad
ultron models download-whisper --size tiny
ultron models download-voice --name pt_BR-cadu-medium
ultron models download-speaker
ultron voice enroll
ultron security set-pin
ultron ai pull qwen2.5:3b
ultron ai use qwen2.5:3b
~~~

## Plugins

Os plugins incluídos começam desativados:

~~~bash
ultron plugins list
ultron plugins info system
ultron plugins enable system
ultron plugins enable files
ultron plugins enable productivity
ultron plugins enable browser
ultron plugins enable developer
~~~

system: status, volume e abertura de aplicativos allowlist. files: operações dentro da pasta pessoal, backups e lixeira reversível. productivity: notas, tarefas e lembretes SQLite. browser: pesquisa no navegador após confirmação. developer: Git status/log e pytest local com PIN.

Plugins Python habilitados executam com os privilégios do usuário. Grants não são sandbox de sistema operacional; habilite apenas código confiável.

## Uso

~~~bash
ultron listen
ultron listen --push-to-talk
ultron ask "Que horas são?"
ultron speak "Olá. Eu sou o Ultron."
ultron devices
ultron diagnose
ultron desktop
ultron autostart enable
~~~

Atalhos: Ctrl+Espaço ativa, Ctrl+Alt+Espaço interrompe, Ctrl+Shift+Esc para tudo. Em push-to-talk, ENTER ativa, m silencia, u reativa e q encerra.

## Recursos incluídos

- Captura de áudio, Silero VAD, redução de ruído, faster-whisper CPU int8 e Piper.
- Biometria ECAPA em cada turno, perfil local e métricas de aceitação.
- Ollama local com tools, comandos determinísticos e calculadora restrita.
- PIN scrypt, confirmações, auditoria, diretórios protegidos, backup, lixeira e desfazer.
- SQLite para preferências, notas, tarefas, lembretes e métricas.
- Plugins desativados por padrão com manifesto, grants e validação de parâmetros.
- Interface PySide6, bandeja, mute, histórico, configurações, gerenciador de plugins e autostart Linux.

## Limitações

- Não existe classificador Ultron em português incluso; treine o ONNX próprio. Mantenha ativação por atalho até então.
- ECAPA não é sistema anti-spoofing certificado; calibre limiar e teste com amostras genuínas/estranhas.
- Lembretes são persistidos e entregues enquanto o assistente está aberto, não quando o processo está desligado.
- Compactação/extração ZIP com defesa contra path traversal, status de bateria, brilho, bloqueio e energia em Linux, busca do navegador e ferramentas Git/pytest foram adicionados aos plugins. Controle completo de abas/janelas, Office/PDF avançado, envio de mensagens e terminal genérico não estão incluídos.
- Teste áudio, biometria, atalhos e GUI no PC físico antes de usar ações sensíveis.

## Testes

~~~bash
python -m pytest
ruff check ultron tests
mypy ultron
~~~

GitHub Actions roda testes, lint e tipagem em cada push. Consulte docs/SECURITY.md, docs/PLUGINS.md, docs/PRODUCT_SETUP.md e docs/VOICE_SETUP.md.
