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

## Etapa 3 — Perfil de voz e autenticação do locutor (implementada; calibração no hardware pendente)

- Cadastro guiado de cinco frases e instruções de privacidade.
- SpeechBrain ECAPA com embeddings locais, sem gravar amostras brutas.
- Verificação em cada turno e nas confirmações faladas.
- Limiar configurável, teste, recadastro e métricas de amostras rotuladas.
- Armazenamento em `data/voice-profile`, ignorado pelo Git.

## Etapa 4 — Núcleo de intenção e IA local (implementada; Ollama/modelo pendentes de configuração local)

- Roteador determinístico e calculadora com AST restrito.
- Cliente local Ollama em loopback com tool calling.
- Ferramentas de plugins com schemas, permissões e risco.
- Confirmação para ações ambíguas/sensíveis.
- Respostas vinculadas ao resultado real da ferramenta.

## Etapa 5 — Segurança e automações do sistema (base implementada)

- Políticas livre, confirmação falada e PIN digitado com scrypt.
- Proteção de caminhos, backup antes da edição, lixeira e undo.
- Atalho de emergência, auditoria e bloqueio de ações sem TTY para PIN.
- Plugins para sistema, arquivos, produtividade, pesquisa web e desenvolvimento; ferramentas em allowlist e sem terminal genérico.
- Conteúdo de arquivos tratado como dado não confiável.

## Etapa 6 — Plugins e memória (implementada)

- Manifestos, permissões, risco e schemas validados.
- Instalação desativada por padrão, enable/disable/reload/remove.
- Erros de plugin isolados no processo principal.
- SQLite para preferências, notas, tarefas, lembretes e auditoria.
- Arquivos ZIP com validação de path traversal; Git status/log e pytest com PIN.
- Métricas de biometria e comandos de gestão.

## Etapa 7 — Interface e distribuição (base implementada)

- Interface PySide6 escura com histórico e controles de áudio.
- Bandeja, gerenciador de plugins e acesso à configuração.
- Autostart Linux opcional.
- Instaladores e documentação para Linux/Windows.
- CI executa testes, lint e tipagem. Validação física continua necessária.

## Critério de conclusão

Uma etapa só será marcada como concluída quando os testes forem executados, os limites conhecidos estiverem documentados e as instruções de instalação e verificação estiverem disponíveis. Recursos que dependem de hardware ou modelos externos serão identificados como não testados até que exista evidência de execução.
