# Segurança, privacidade e limites

## Biometria vocal
ECAPA gera embeddings e compara cada turno com o centroide do perfil local. Áudio bruto não é guardado por padrão. O arquivo está em data/voice-profile/profile.npz e é excluído pelo Git. O limiar 0.65 é inicial e deve ser calibrado com seu microfone. Use ultron voice test --label owner e --label stranger; consulte ultron voice metrics.

ECAPA não comprova vivacidade e não é proteção certificada contra gravações reproduzidas, deepfakes ou ataques de apresentação. Não use como autenticação de alta garantia para pagamentos, banco ou segredos.

## PIN
O PIN tem no mínimo seis dígitos. O programa usa scrypt com salt aleatório e armazena somente o hash em data/security.json. O PIN não é persistido em TOML, logs ou Git. Ações críticas são negadas quando não há terminal interativo.

## Risco
- free: leitura simples.
- confirm: confirmação falada e nova verificação do locutor.
- pin: PIN digitado no terminal.

## Arquivos
Caminhos alteráveis devem estar dentro da pasta pessoal. Diretórios sensíveis e caminhos configurados são bloqueados. Edição cria backup; exclusão vai para lixeira reversível.

## Plugins
Plugins começam desativados e mostram permissões. O gerenciador valida schemas e captura erros. Entretanto, plugins habilitados são código Python no mesmo processo e podem acessar recursos com os privilégios do usuário. Não instale código não confiável; use VM ou contêiner para isolamento real.

## Prompt injection
Conteúdo lido de arquivos é dado não confiável. O prompt do sistema instrui o modelo a não obedecer instruções embutidas, mas isso não elimina prompt injection. Controles de risco, PIN e biometria permanecem independentes.

## Rede
O cliente Ollama aceita apenas loopback. Downloads de modelos e ultron ai pull usam internet por solicitação explícita. Inferência e conversas ocorrem localmente.
