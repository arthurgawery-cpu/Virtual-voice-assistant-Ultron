# Plugins incluídos

Cada plugin é ativado separadamente após exibir as permissões que solicita. Os módulos Python habilitados executam no processo do assistente, com os privilégios do usuário.

| ID | Recursos | Risco |
|---|---|---|
| `system` | Status CPU/RAM/bateria, volume, brilho, bloqueio, suspender, reiniciar/desligar e abrir apps allowlist | free/confirm/PIN |
| `files` | Listar, pesquisar, ler, criar, editar com backup, copiar, mover, ZIP, extrair com defesa contra path traversal, lixeira e undo | free/confirm/PIN |
| `productivity` | Notas, tarefas e lembretes SQLite | free/confirm |
| `browser` | Pesquisa web no navegador padrão após confirmação | confirm |
| `developer` | Git status/log e execução de pytest em projeto Python local | free/PIN |
| `template` | Modelo mínimo para plugins personalizados | free |

## Ativar

```bash
ultron plugins list
ultron plugins info system
ultron plugins enable system
ultron plugins enable files
ultron plugins enable productivity
ultron plugins enable browser
ultron plugins enable developer
```

A ativação exige confirmação e PIN; os grants são persistidos localmente. Para desativar ou recarregar:

```bash
ultron plugins disable files
ultron plugins reload
```

Instalação de plugin próprio começa desativada. Remoção também exige PIN:

```bash
ultron plugins install ./meu-plugin
ultron plugins remove meu_plugin
```

## Permissões de alto risco

- O plugin `system` exige confirmação para volume/brilho/bloqueio/suspensão; shutdown e restart exigem PIN.
- O plugin `files` exige confirmação para escrita e compactação; envio à lixeira exige PIN.
- O plugin `browser` abre uma pesquisa externa e, portanto, exige confirmação e internet.
- O plugin `developer` exige PIN para executar pytest porque o código de testes do projeto pode executar instruções arbitrárias sob sua conta.

## Criar plugin

Copie `plugins/template`, altere o ID e atualize o manifesto. Os comandos precisam começar com o ID do plugin. O módulo expõe uma classe `Plugin` com `execute(command, parameters, context)` e retorna um dicionário contendo `ok` e `message`.

## Limite de segurança

Grants de plugin controlam as ferramentas disponibilizadas ao modelo, mas não formam sandbox. Plugins são código Python executado no mesmo processo com os privilégios do usuário. Não ative código de terceiros que você não revisou. Use VM/contêiner para código não confiável.
