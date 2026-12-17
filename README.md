# Ultron — assistente pessoal local

Assistente pessoal em português brasileiro com voz local, IA via Ollama, biometria vocal, ferramentas de produtividade e automação de desktop.

**Versão:** 0.5.0 | **Python:** 3.12+ | **Licença:** GPL-3.0-or-later  
**Plataforma principal:** Linux Mint / Ubuntu.

O projeto é local-first: modelos de voz, memória, documentos, playlists, rotinas e credenciais ficam no computador. Não há API paga nem backend obrigatório. Downloads de modelos e instalação de dependências usam a internet quando solicitados.

## Instalação — Linux Mint / Ubuntu

~~~bash
sudo apt update
sudo apt install -y git python3.12 python3.12-venv
git clone https://github.com/arthurgawery-cpu/Virtual-voice-assistant-Ultron.git
cd Virtual-voice-assistant-Ultron
./scripts/install-full-linux.sh
source .venv/bin/activate
~~~

Windows: scripts/install-full-windows.ps1. O app e parte dos plugins podem funcionar; janelas via wmctrl, player mpv por socket Unix e serviço systemd --user são recursos Linux.

O instalador prepara as dependências de voz, interface, biometria, documentos, controle de desktop, navegador, treinamento ONNX e plugins Linux. Pesos de modelos grandes não são baixados automaticamente.

## Primeiro uso

~~~bash
./scripts/setup-local-models.sh
ultron security set-pin
ultron voice enroll
ultron voice calibrate
~~~

Instale o Ollama e prepare o modelo local com:

~~~bash
./scripts/setup-ollama-linux.sh
ultron ai status
ultron ask "Resuma as ferramentas disponíveis"
~~~

Depois do download, a conversa e a inferência são locais; o primeiro download do modelo exige internet.

## Palavra de ativação “Ultron”

O projeto inclui coletor, treinamento em CPU e exportação ONNX próprios. Como o detector precisa aprender sua pronúncia e seu microfone, gere o modelo no próprio computador:

~~~bash
ultron wake collect positive --count 30
ultron wake collect negative --count 60
ultron wake train
ultron wake status
~~~

Nas amostras positivas, diga somente “Ultron”. Nas negativas, fale frases variadas sem dizer “Ultron”. Grave em ambiente e distâncias variados. As amostras WAV permanecem em data/wakeword; remova-as após treinar com ultron wake clear. O classificador fica em data/models/wakeword/ultron.onnx.

Após testar falsos disparos, altere em config/settings.toml:

~~~toml
[voice]
activation_mode = "wakeword"
wake_model_path = "data/models/wakeword/ultron.onnx"
~~~

Mantenha Ctrl+Espaço como alternativa. Acurácia de validação local não garante funcionamento em ruído ou microfone diferentes.

## Biometria e segurança

- ultron voice enroll: cadastra cinco frases; somente embeddings são mantidos.
- ultron voice calibrate: mede amostras do proprietário e de outra pessoa e sugere limiar.
- A confirmação falada de ações gera duas palavras aleatórias a cada solicitação.
- Ações críticas exigem PIN digitado no terminal.
- O PIN usa scrypt e é guardado localmente em data/security.json.
- Os plugins começam desativados e precisam ser autorizados individualmente.

ECAPA e desafio aleatório não são autenticação com vivacidade certificada. Não use como única proteção de banco, pagamentos ou segredos críticos. Plugins Python executam com os privilégios da conta; os grants não são sandbox do sistema operacional.

## Plugins

Exiba as permissões e ative apenas os recursos necessários:

~~~bash
ultron plugins list
ultron plugins info documents
ultron plugins enable documents
ultron plugins enable windows
ultron plugins enable input
ultron plugins enable music
ultron plugins enable automation
~~~

| Plugin | Recursos principais |
|---|---|
| system | CPU, RAM, bateria, volume, brilho, bloqueio, energia e apps permitidos |
| files | Arquivos locais, pesquisa, edição com backup, lixeira, undo, ZIP |
| productivity | Notas, tarefas e lembretes SQLite |
| browser | Pesquisa web e controle de abas Chromium via CDP |
| windows | Listar, focar, minimizar, restaurar, maximizar, mover/redimensionar e fechar janelas no X11 |
| input | Mouse, arraste, clique, rolagem, texto Unicode e teclas permitidas |
| documents | DOCX, PDFs e planilhas XLSX |
| music | Biblioteca de áudio local, player mpv e playlists |
| automation | Rotinas com agenda, condições e etapas encadeadas |
| developer | Git status/log e pytest local protegido por PIN |

### Documentos

O plugin documents lê DOCX/PDF/XLSX; cria, acrescenta, formata parágrafos e tabelas em DOCX; lê, atualiza células e aplica estilos em XLSX; extrai texto, gira, mescla, divide, reordena, marca páginas e edita metadados de PDFs. Alterações criam backup. Não é um editor Office completo: macros, arquivos legados .doc/.xls, PDFs criptografados e edição avançada de layout não são suportados. A substituição de texto em DOCX pode simplificar a formatação do parágrafo editado.

### Abas do navegador

O controle de abas usa Playwright e Chromium DevTools Protocol em loopback. Instale o navegador do Playwright:

~~~bash
python -m playwright install chromium
~~~

Inicie uma instância Chromium dedicada, com perfil separado, somente na interface local:

~~~bash
mkdir -p "$HOME/.local/share/ultron-chromium"
chromium --user-data-dir="$HOME/.local/share/ultron-chromium" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222
~~~

O executável pode se chamar chromium-browser ou google-chrome na distribuição. Não exponha a porta 9222 à rede. Use um perfil separado, sem sessões sensíveis.

### Música

Instale mpv (sudo apt install mpv) e indexe sua pasta. Peça ao Ultron para indexar ~/Music, pesquisar faixas, criar playlists e reproduzi-las. O player também expõe estado, fila, anterior/próxima faixa, busca relativa, repetição e remoção de faixas das playlists. A biblioteca é local e não baixa nem contorna DRM.

### Rotinas

As rotinas suportam gatilho manual, intervalo e horário diário, filtros por dia da semana/horário e até 12 etapas seguras, inclusive condições. Exemplo pela CLI:

~~~bash
ultron routines create "Começar o dia" --trigger daily --time 08:00 --steps-json '[{"action":"notify","message":"Bom dia!"},{"action":"condition","when":{"weekday":[0,1,2,3,4]},"then":[{"action":"open_app","app":"browser"}],"else":[{"action":"notify","message":"Hoje é fim de semana."}]}]'
ultron routines list
ultron routines enable ID_DA_ROTINA
~~~

Também é possível gerenciar as rotinas por voz/IA com o plugin automation. Rotinas agendadas começam desativadas e só executam etapas de uma lista permitida; não existe execução de shell genérico.

## Lembretes em segundo plano

Para receber notificações mesmo com a janela do Ultron fechada, instale o serviço do usuário:

~~~bash
ultron service install
ultron service status
~~~

Para desinstalar: ultron service uninstall. O serviço usa systemd --user e notify-send; a sessão Linux do usuário precisa estar ativa. Sem o serviço, as notificações de voz são anunciadas enquanto ultron listen estiver aberto.

## Uso diário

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

Atalhos: Ctrl+Espaço ativa, Ctrl+Alt+Espaço interrompe, Ctrl+Shift+Esc encerra. No push-to-talk: ENTER ativa, m silencia, u reativa, q encerra.

## Validação

~~~bash
python -m pytest
ruff check ultron tests
mypy ultron
~~~

GitHub Actions executa essas verificações em cada push. CI verde não substitui testes do microfone, saída de áudio, biometria, GUI, atalhos, Chromium, wmctrl e dispositivos do seu PC.
