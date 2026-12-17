# Roadmap técnico

## 0.4.0 — recursos avançados integrados ao código

- Palavra de ativação pt-BR: coleta de áudio local, CNN compacta treinada em CPU e exportação ONNX personalizada.
- Biometria: fluxo de calibração com amostras genuínas/estranhas e desafio falado dinâmico por duas palavras.
- Navegador: pesquisa e controle Chromium por CDP em loopback.
- Janelas: controles via wmctrl em X11/XWayland.
- Documentos: operações práticas em DOCX, PDF e XLSX com backups.
- Entrada: mouse, clique/arraste, rolagem, teclado permitido e clipboard Unicode.
- Música: biblioteca local, playlists e player mpv.
- Rotinas: sequências allowlist, gatilhos manual/intervalo/diário e condições por dia/horário.
- Lembretes e rotinas entregues pelo daemon Linux systemd --user, independentes da janela principal.
- Instaladores, dependências, CLI, documentação e testes ampliados.

## Dependências externas e validação

- Ollama e modelo local: instalação e download explícitos pelo usuário.
- Wake word: exige amostras gravadas no microfone da máquina de destino e treinamento posterior.
- Controle de abas: exige uma instância Chromium dedicada em CDP loopback.
- Janelas: usa wmctrl e exige X11/XWayland; Wayland pode restringir.
- Música: mpv no Linux; somente arquivos locais.
- Interface, microfone, saída, biometria, hotkeys e ferramentas de desktop precisam de teste físico.
- ECAPA e desafio aleatório não são anti-spoofing certificados.
- Plugins Python não são sandbox de sistema operacional.

## Testes e critérios

CI cobre testes automatizados, estilo e análise estática no runner Ubuntu/Python 3.12. Isso não substitui validação com os dispositivos do usuário. Recursos condicionados a serviços, hardware e perfis locais permanecem sujeitos a configuração.
