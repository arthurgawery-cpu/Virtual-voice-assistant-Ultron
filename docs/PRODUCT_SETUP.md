# Primeira configuração do Ultron

A instalação Python não baixa pesos grandes automaticamente.

## Instalação completa

Linux Mint: execute ./scripts/install-full-linux.sh.  
Windows PowerShell: execute scripts/install-full-windows.ps1.

## Modelos

~~~bash
ultron init
ultron models download-vad
ultron models download-whisper --size tiny
ultron models download-voice --name pt_BR-cadu-medium
ultron models download-speaker
~~~

## Cadastro vocal e PIN

~~~bash
ultron voice enroll
ultron voice test --label owner
ultron voice metrics
ultron security set-pin
~~~

Use ultron voice test --label stranger com amostras de outras pessoas para medir falsas aceitações. As amostras não são gravadas em disco; somente embeddings ficam em data/voice-profile.

## Ollama

Instale Ollama e inicie o serviço local. Depois:

~~~bash
ultron ai status
ultron ai pull qwen2.5:3b
ultron ai use qwen2.5:3b
~~~

O pull baixa o modelo pela internet de forma explícita. O cliente de conversa só aceita o serviço em loopback.

## Plugins

Revise os pedidos antes da ativação. O plugin developer executa pytest local e exige PIN; browser abre pesquisa externa após confirmação.

~~~bash
ultron plugins list
ultron plugins info system
ultron plugins enable system
ultron plugins enable files
ultron plugins enable productivity
ultron plugins enable browser
ultron plugins enable developer
~~~

Plugins Python executam com os privilégios do usuário. Permissões do manifesto não são sandbox do sistema operacional.

## Interface e autostart

~~~bash
ultron desktop
ultron autostart enable
ultron autostart status
ultron autostart disable
~~~

Autostart está implementado para Linux desktop.

## Wake word Ultron

Não há modelo português pré-treinado incluído. Treine/exporte um classificador ONNX próprio para “Ultron”, coloque-o em data/models/wakeword/ultron.onnx e execute ultron models prepare-wakeword. Depois altere activation_mode para wakeword em config/settings.toml. Até lá, use Ctrl+Espaço.

## Teste final

~~~bash
ultron diagnose
ultron devices
ultron listen
python -m pytest
ruff check ultron tests
mypy ultron
~~~
