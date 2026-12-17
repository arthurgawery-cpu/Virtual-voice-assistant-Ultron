# Ultron — Assistente de voz local

Assistente pessoal de voz inspirado no Jarvis, com foco em português brasileiro, privacidade, automação segura e execução local.

> **Estado atual:** Etapa 1 concluída — fundação do projeto, configuração, inicialização de diretórios, logs e diagnóstico básico. O reconhecimento de voz, a verificação de locutor, o cérebro local, os plugins e a interface serão implementados nas próximas etapas. Este repositório ainda não é um assistente de voz funcional.

## Princípios

- Sem APIs pagas, assinaturas ou chaves obrigatórias.
- Processamento local e offline como padrão. Recursos que dependem de internet serão opcionais e identificados.
- Configuração central em `config/settings.toml`.
- Dados privados, modelos, banco de memória e amostras de voz ficam em `data/`, fora do Git.
- Ações destrutivas ou sensíveis terão políticas de confirmação e proteção.
- Falhas de componentes opcionais não devem derrubar o núcleo.

## Requisitos

- Python 3.12 ou superior.
- Linux, Windows ou macOS.
- Para captura de áudio no Linux, PortAudio disponibilizado pelo sistema.
- Espaço em disco para os modelos de voz e IA que serão baixados opcionalmente nas próximas etapas.

O desenvolvimento está sendo direcionado inicialmente ao Linux Mint com Python 3.12.3. Os instaladores para Windows e Linux são fornecidos; a compatibilidade completa entre plataformas será validada conforme os módulos de áudio e interface forem adicionados.

## Instalação — Linux Mint / Ubuntu

Instale os requisitos do sistema:

```bash
sudo apt update
sudo apt install -y python3.12-venv libportaudio2 portaudio19-dev
```

Clone o repositório e execute o instalador:

```bash
git clone https://github.com/arthurgawery-cpu/Virtual-voice-assistant-Ultron.git
cd Virtual-voice-assistant-Ultron
./scripts/install-linux.sh
```

O script cria o ambiente virtual, instala o projeto com ferramentas de desenvolvimento e a integração opcional de áudio, inicializa os diretórios locais e executa o diagnóstico.

## Instalação manual

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,audio]"
ultron init
ultron diagnose
```

No Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,audio]"
ultron init
ultron diagnose
```

Ou execute `powershell -ExecutionPolicy Bypass -File scripts/install-windows.ps1`.

## Comandos disponíveis

Com o ambiente virtual ativo:

| Comando | Função |
|---|---|
| `ultron init` | Cria os diretórios locais necessários. |
| `ultron diagnose` | Verifica Python, sistema, CPU, memória, microfone, armazenamento e Ollama local. |
| `ultron diagnose --json` | Emite o diagnóstico em JSON. |
| `ultron config` | Exibe um resumo seguro das configurações. |
| `ultron --version` | Exibe a versão instalada. |

Também é possível executar sem instalar o entry point:

```bash
python -m ultron diagnose
```

## Configuração

Edite somente `config/settings.toml` para personalizar os parâmetros gerais. O arquivo concentra idioma, palavra de ativação desejada, dispositivo de áudio, limites de detecção, modelo local, política de segurança e caminhos.

O valor `input_device = -1` seleciona o dispositivo de entrada padrão do sistema. O microfone não é gravado durante o diagnóstico: o comando apenas consulta os dispositivos disponíveis.

A opção `allow_network = false` mantém a política padrão sem chamadas externas. O diagnóstico do Ollama consulta exclusivamente o endereço local configurado quando ele aponta para loopback.

## Dados locais e privacidade

O diretório `data/` é criado no primeiro comando `ultron init` e é ignorado pelo Git. Ele será usado para modelos, perfil de voz, logs e banco SQLite. **Não envie amostras de voz, PINs, bancos de dados ou modelos privados em commits.**

Não configure um PIN em texto puro. A implementação de autenticação armazenará apenas um verificador derivado, nunca o PIN legível.

## Testes

```bash
python -m pytest
ruff check .
mypy ultron
```

## Dependências e licenças

A fundação não exige bibliotecas de IA ou modelos grandes. As integrações pesadas serão extras separados. Consulte [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md) antes de instalar ou redistribuir modelos.

## Etapas do projeto

Veja [docs/ROADMAP.md](docs/ROADMAP.md) para a divisão de desenvolvimento e os critérios de conclusão de cada etapa.

## Licença

Este projeto é distribuído sob GNU GPL v3.0 ou posterior. Veja [LICENSE](LICENSE). Os pesos de modelos e vozes podem ter licenças próprias, independentes da licença do código.
