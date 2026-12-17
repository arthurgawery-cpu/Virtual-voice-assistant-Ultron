# Roadmap de desenvolvimento

Cada etapa precisa ter implementação, testes, instruções de instalação e critérios verificáveis antes de ser considerada concluída.

## Etapa 1 — Fundação (concluída nesta entrega)

- Estrutura Python instalável e comando `ultron`.
- Configuração única TOML com validação.
- Diretórios privados locais e logs rotativos.
- Diagnóstico sem gravação de áudio e sem acesso à internet.
- Testes automatizados da configuração e dos caminhos.
- Instaladores iniciais para Linux e Windows.

## Etapa 2 — Captura de áudio e interação por voz (implementada; validação no hardware do usuário pendente)

- Captura selecionável de microfone em blocos de 512 amostras a 16 kHz.
- Redução espectral de ruído opcional, Silero VAD ONNX e buffers limitados.
- faster-whisper local CPU int8 para transcrição em português brasileiro.
- Piper TTS local com controle de velocidade e volume.
- Modo conversa com janela de continuação e segmentação por silêncio.
- Atalhos globais, alternativa por ENTER no terminal e interrupção de fala.
- Wake word com classificador ONNX personalizado; modelos ingleses não são confundidos com “Ultron” em português.
- Downloads explícitos de modelos fora do Git e testes automatizados.
- Latência, microfone e estabilidade no equipamento de destino ainda dependem de validação local.

## Etapa 3 — Perfil de voz e autenticação do locutor

- Cadastro guiado de amostras e instruções de privacidade.
- Verificação de locutor em cada comando e em cada turno da conversa.
- Limiar configurável, teste e recadastro.
- Métricas de falsa aceitação e falsa rejeição.
- Armazenamento exclusivo em `data/voice-profile`, ignorado pelo Git.

## Etapa 4 — Núcleo de intenção e IA local

- Roteador de comandos determinísticos antes do LLM.
- Integração local com Ollama, sem modelos de nuvem por padrão.
- Classificação de intenção, parâmetros e confirmação de ambiguidades.
- Execução composta com resultado por etapa e rollback quando aplicável.
- Respostas vinculadas ao resultado real das ferramentas.

## Etapa 5 — Segurança e automações do sistema

- Políticas livre, confirmação por voz e PIN digitado.
- Bloqueio de diretórios protegidos, cópia antes da edição e lixeira.
- Atalho de emergência, auditoria e comando de desfazer.
- Plugins para sistema, janelas, arquivos, navegador e produtividade.
- Separação entre conteúdo externo e instruções autorizadas.

## Etapa 6 — Plugins e memória

- Manifestos versionados, permissões e classificação de risco.
- Instalação desativada por padrão, ativação, desativação e recarga.
- Isolamento de falhas e validação de parâmetros.
- SQLite para preferências, histórico, notas e tarefas.
- Comandos para consultar, editar e excluir memórias.

## Etapa 7 — Interface e distribuição

- Interface desktop escura com estados de escuta e fala.
- Bandeja, histórico, configurações, plugins e mute físico/lógico.
- Inicialização opcional com o sistema.
- Pacotes, instaladores e diagnóstico multiplataforma.
- Testes de integração, acessibilidade, documentação e release.

## Critério de conclusão

Uma etapa só será marcada como concluída quando os testes forem executados, os limites conhecidos estiverem documentados e as instruções de instalação e verificação estiverem disponíveis. Recursos que dependem de hardware ou modelos externos serão identificados como não testados até que exista evidência de execução.
