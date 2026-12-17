# Plugins incluídos

| ID | Recursos | Risco |
|---|---|---|
| system | CPU/RAM, volume por pactl e abertura de browser/files/code/terminal allowlist | free/confirm |
| files | listar, pesquisar, ler, criar, editar com backup, copiar, mover, lixeira e undo | free/confirm/pin |
| productivity | notas, tarefas e lembretes SQLite | free/confirm |
| template | modelo para plugins personalizados | free |

~~~bash
ultron plugins list
ultron plugins info files
ultron plugins enable files
ultron plugins disable files
ultron plugins reload
ultron plugins install ./meu-plugin
ultron plugins remove meu_plugin
~~~

Novos plugins ficam desativados. Ativação imprime permissões e pede confirmação; remoção exige PIN. Plugins Python não são sandbox de sistema operacional.
