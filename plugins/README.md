# Sistema de plugins

Cada plugin vive em uma pasta com `manifest.json` e `plugin.py`. O Ultron lê manifestos, mas não importa módulos novos até a ativação explícita.

## Usar plugins fornecidos

```bash
ultron plugins list
ultron plugins info system
ultron plugins enable system
ultron plugins enable files
ultron plugins enable productivity
```

A ativação exibe permissões e exige confirmação. Novos plugins são desativados por padrão. Para administrar:

```bash
ultron plugins disable files
ultron plugins reload
ultron plugins remove my_plugin
```

## Criar um plugin

Copie `plugins/template`, dê um novo ID e ajuste o manifesto. Cada comando precisa começar com o ID do plugin. A classe `Plugin` deve implementar `execute(command, parameters, context)` e devolver um dicionário com `ok` booleano e `message`.

O manifesto declara nome, versão, descrição, comandos, schemas, permissões e risco (`free`, `confirm`, `pin`).

## Limite de segurança

Permissões e riscos são controles de aplicação, não sandbox de sistema operacional. Plugins são código Python e, após habilitados, executam com os privilégios do usuário. Erros de execução são capturados e não encerram o assistente, mas código malicioso pode acessar recursos do processo. Instale apenas código revisado e confiável; use VM/contêiner para plugins não confiáveis.


## Plugins adicionais

- `browser`: abre pesquisas DuckDuckGo no navegador padrão, sempre após confirmação. O acesso à internet é explícito.
- `developer`: lê `git status` e `git log` em projetos locais; executa apenas pytest em projeto Python e exige PIN, pois testes podem executar código do repositório.
