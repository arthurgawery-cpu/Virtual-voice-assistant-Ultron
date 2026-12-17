# Configuração completa

## Instalação

Linux Mint/Ubuntu: execute ./scripts/install-full-linux.sh. O instalador prepara Python 3.12, áudio, PyTorch CPU, SpeechBrain, Qt, bibliotecas de documentos, PyAutoGUI, Playwright e utilitários do desktop.

Para o navegador Playwright, instale o Chromium uma vez:

~~~bash
python -m playwright install chromium
~~~

Windows: scripts/install-full-windows.ps1; alguns plugins são específicos do Linux/X11.

## Ollama local

O instalador prepara Ollama, inicia o serviço local, baixa o modelo Qwen 2.5 3B por padrão e seleciona o modelo no Ultron:

~~~bash
./scripts/setup-ollama-linux.sh
~~~

Passe outro nome de modelo como primeiro argumento ou defina `ULTRON_OLLAMA_MODEL`. O modelo escolhido é executado localmente após o download. Para preparar os modelos de voz:

~~~bash
./scripts/setup-local-models.sh
ultron security set-pin
ultron voice enroll
ultron voice calibrate
~~~

A calibração solicita amostras de voz do proprietário e de outra pessoa. O limiar estimado deve ser testado novamente em condições reais. Não é proteção anti-spoofing certificada.

## Palavra de ativação em português

O detector CNN é treinado localmente com exemplos da sua pronúncia; não é um arquivo genérico previamente instalado.

~~~bash
ultron wake collect positive --count 30
ultron wake collect negative --count 60
ultron wake train
ultron wake status
~~~

As amostras positivas devem conter a palavra “Ultron” isolada. As negativas devem conter fala variada sem a palavra-alvo. Os WAVs ficam em data/wakeword e são excluídos do Git; remova após treinar com ultron wake clear.

Somente depois de testar em seu ambiente edite:

~~~toml
[voice]
activation_mode = "wakeword"
wake_model_path = "data/models/wakeword/ultron.onnx"
~~~

A validação é uma amostra pequena e local; ajuste quantidade de falas, ruído e limiar se houver falsos positivos/negativos.

## Ollama local

O script `./scripts/setup-ollama-linux.sh` automatiza a instalação oficial, o início do serviço local, o download do modelo e sua seleção. O modelo pode ser trocado passando outro identificador como argumento. O cliente do Ultron conversa apenas com o serviço em loopback; o download exige internet.

## Ativação dos plugins

Cada plugin começa desativado. Revise as permissões antes de habilitar:

~~~bash
ultron plugins list
ultron plugins info documents
ultron plugins enable system
ultron plugins enable files
ultron plugins enable productivity
ultron plugins enable browser
ultron plugins enable windows
ultron plugins enable input
ultron plugins enable documents
ultron plugins enable music
ultron plugins enable automation
ultron plugins enable developer
~~~

A habilitação exige confirmação e PIN. Plugins habilitados executam sob os privilégios do usuário.

## Abas Chromium

Instale o Chromium do Playwright e inicie uma instância separada com a porta de depuração restrita ao loopback:

~~~bash
python -m playwright install chromium
mkdir -p "$HOME/.local/share/ultron-chromium"
chromium --user-data-dir="$HOME/.local/share/ultron-chromium" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222
~~~

Use o perfil dedicado, não um perfil que contenha sessões de banco, trabalho ou contas sensíveis. Nunca exponha a porta 9222 à rede.

## Janelas e teclado/mouse

- windows: Linux X11/XWayland com wmctrl. Wayland nativo pode limitar o controle.
- input: PyAutoGUI, X11/Wayland conforme permissões do compositor; ações exigem confirmação.
- input.type_text: usa clipboard para texto Unicode; no Linux, instale xclip.

## Edição de documentos

O plugin documents também pode formatar parágrafos e orientação/margens DOCX, inserir tabelas, aplicar estilo a intervalos XLSX, criar planilhas, ler/editar metadados PDF, reordenar páginas e inserir texto sobre uma página ou em todas elas. O carimbo PDF é uma camada gráfica sobre o conteúdo, não altera os caracteres originais da página. Os arquivos recebem backup antes da gravação e as atualizações são publicadas por substituição atômica.

Exemplos de ferramentas disponíveis: `documents.docx_format`, `documents.docx_table`, `documents.docx_page_setup`, `documents.xlsx_style`, `documents.xlsx_add_sheet`, `documents.pdf_metadata`, `documents.pdf_set_metadata`, `documents.pdf_reorder` e `documents.pdf_stamp`.


~~~bash
sudo apt install mpv
ultron plugins enable music
~~~

O plugin indexa arquivos de áudio locais em formatos comuns. Não há streaming, download, pirataria ou remoção de DRM.

## Rotinas e agendamento

Crie uma rotina com JSON de etapas seguras, iniciando desativada:

~~~bash
ultron routines create "Começar o dia" --trigger daily --time 08:00 --steps-json '[{"action":"notify","message":"Bom dia!"},{"action":"add_reminder","message":"Revisar agenda","in_minutes":5}]'
ultron routines list
ultron routines enable ID_DA_ROTINA
~~~

Gatilhos: manual, interval e daily. Etapas: notificação, abrir app permitido, abrir URL pública, bloquear a sessão, volume, brilho, lembrete e condição por dia/horário/bateria. No máximo 12 etapas, com condições de um nível.

## Lembretes com janela fechada

~~~bash
ultron service install
ultron service status
~~~

O daemon Linux usa systemd --user e notify-send. A sessão do usuário precisa permanecer ativa. Para remover: ultron service uninstall.

## Verificação

~~~bash
ultron devices
ultron diagnose
python -m pytest
ruff check ultron tests
mypy ultron
~~~

Teste pessoalmente áudio, microfone, perfil biométrico, interface, bandeja, atalhos e controles de desktop antes de habilitar ações sensíveis.
