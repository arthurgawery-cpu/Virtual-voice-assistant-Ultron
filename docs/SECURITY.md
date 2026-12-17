# Segurança, privacidade e limites

## Dados locais
Configuração, banco SQLite, PIN, embeddings de voz, modelos, rotinas, biblioteca musical, backups e gravações de treinamento ficam em data/, que não é versionada pelo Git. Os WAVs de wake word são retidos intencionalmente para treinar seu detector e podem ser apagados com ultron wake clear. O cadastro biométrico ECAPA não preserva os cinco áudios brutos; grava embeddings e metadados locais.

## Biometria vocal
ECAPA compara os embeddings de cada fala com o centroide do perfil local. ultron voice calibrate coleta amostras do dono e de outra pessoa para estimar o limiar. Varie frases, distância e condições do microfone; uma coleta pequena não representa todos os cenários.

A confirmação de ações faladas apresenta duas palavras aleatórias e exige a frase correspondente, reduzindo a reutilização de uma gravação fixa. Isso não prova vivacidade: deepfakes em tempo real, voz sintética condicionada e ataques de apresentação ainda podem contornar a biometria. Não use ECAPA como fator único de autenticação de alta garantia.

## PIN
PIN com pelo menos seis dígitos, salt aleatório e derivação scrypt. O código guarda apenas o derivado em data/security.json. Ações críticas são bloqueadas sem PIN válido e terminal interativo.

## Risco
- free: leitura simples.
- confirm: confirmação contextual em voz/terminal.
- pin: PIN digitado no terminal.

## Arquivos
Ferramentas de arquivo restringem caminhos à pasta pessoal e bloqueiam diretórios sensíveis. Edições fazem backup; exclusões são reversíveis por lixeira/undo. DOCX/XLSX/PDF recebem backup antes de alterações. Somente formatos e operações explicitamente listados são aceitos.

## Navegador e controle de desktop
O plugin browser usa CDP em 127.0.0.1:9222. CDP permite controlar abas e pode expor cookies e sessões do perfil conectado. Use uma instância Chromium dedicada, sem contas sensíveis, com endereço de depuração restrito ao loopback; nunca exponha a porta à rede.

Mouse, teclado e janelas executam ações reais no desktop. Cada ação de entrada exige confirmação, atalhos são whitelist e o fail-safe do PyAutoGUI permanece habilitado. Mesmo assim, uma ação confirmada pode clicar no alvo errado; observe a tela e não deixe automações interagir com operações financeiras/sensíveis.

## Rotinas
Rotinas têm etapas allowlist, gatilhos manual/intervalo/diário e condição de dia/horário. São criadas desativadas. Ao ativar, o usuário autoriza a execução agendada das ações contidas. Não há shell genérico, execução de script ou laço arbitrário. Desative rotinas que não deseja mais executar.

## Plugins
Plugins começam desativados, validam manifestos, schemas e grants. Código Python habilitado roda no mesmo processo e com os privilégios do usuário; permissões do manifesto não são sandbox. Não instale código de terceiros sem revisão.

## Rede
O cliente Ollama conecta apenas em loopback. Navegação abre páginas externas conforme solicitado; downloads de modelos são explícitos. Documentos, memória e áudio não são enviados para serviço remoto pelo núcleo local.
