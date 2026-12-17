# Plugins incluídos

Todos os plugins começam desativados. Consulte ultron plugins info ID, avalie as permissões e habilite somente os recursos necessários. A ativação exige confirmação e PIN.

| ID | Recursos | Risco / dependências |
|---|---|---|
| system | CPU, RAM, bateria, volume, brilho, bloqueio, energia e apps permitidos | Confirmação/PIN; pactl, brightnessctl |
| files | Listagem, busca, leitura, criação, edição com backup, cópia, lixeira, desfazer, ZIP | Confirmação/PIN |
| productivity | Notas, tarefas e lembretes SQLite | Leitura/criação; confirmação para remoção |
| browser | Pesquisa e abas Chromium via CDP | Playwright, Chromium dedicado em 127.0.0.1:9222 |
| windows | Listar, focar, minimizar/restaurar, maximizar, mover/redimensionar e fechar janela | X11/XWayland e wmctrl; fechar exige PIN |
| input | Posição, movimento, clique, arraste, scroll, texto Unicode e teclas permitidas | PyAutoGUI, xclip; ações confirmadas |
| documents | DOCX, PDF e XLSX; backup antes de escrita | python-docx, pypdf, openpyxl |
| music | Biblioteca de áudio, reprodução, volume, fila e playlists | mpv e arquivos locais |
| automation | Rotinas manuais/agendadas, condições e sequência de etapas | Ações em allowlist; scheduler do serviço |
| developer | Git status/log e execução local de pytest | PIN para testes, pois código de teste pode executar código arbitrário |
| template | Estrutura-base para plugin personalizado | Código Python local |

## Ativar

~~~bash
ultron plugins list
ultron plugins info documents
ultron plugins enable documents
ultron plugins enable windows
ultron plugins enable input
ultron plugins enable music
ultron plugins enable automation
~~~

Desativar/recarregar:

~~~bash
ultron plugins disable input
ultron plugins reload
~~~

Instalar plugin próprio começa desativado:

~~~bash
ultron plugins install ./meu-plugin
ultron plugins remove meu_plugin
~~~

## Browser control

A instância Chromium deve ser separada e usar um perfil dedicado. O protocolo CDP dá controle sobre páginas e sessões daquele perfil. O Ultron conecta apenas a 127.0.0.1:9222. Nunca exponha essa porta e nunca use perfil com cookies sensíveis. Navegação HTTP/HTTPS para host local/endereço IP não global é bloqueada na validação inicial.

## Documentos

DOCX: leitura, criação, acréscimo e substituição de texto em parágrafos. PDF: extração de texto, rotação, mesclagem e divisão. XLSX: prévia e atualização de valores em células. Escritas fazem backup. Arquivos criptografados, macros e edição avançada do layout não são suportados. Substituição no DOCX pode simplificar o estilo do parágrafo.

## Entrada

PyAutoGUI mantém o fail-safe ativado: mover o ponteiro para o canto superior esquerdo interrompe a automação. O plugin não oferece execução de comandos de shell; atalhos são whitelist e cada interação é confirmada.

## Rotinas

Cada rotina tem até 12 etapas, gatilho manual/intervalo/horário diário e condições por dia da semana/horário, sem aninhamento de condições. Ações permitidas: notificar, abrir browser/files/code, volume, brilho e criar lembrete. Rotinas são criadas desativadas. A ativação autoriza o scheduler a executar as ações permitidas sem perguntar de novo em cada ciclo; desative-as quando não precisar.

## Segurança

Grants controlam as ferramentas expostas ao modelo, mas não formam sandbox. Plugins Python são carregados no processo do Ultron e executam com os privilégios do usuário. Revise código de terceiros; para código não confiável, use VM/contêiner. Ações de alto risco têm confirmação/PIN, mas a confirmação não substitui o julgamento do usuário.
