# Solução de problemas

## O comando `ultron` não é encontrado

Ative o ambiente virtual do projeto:

```bash
source .venv/bin/activate
```

No Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Também é possível chamar o módulo diretamente com `python -m ultron diagnose`.

## Erro ao carregar PortAudio no Linux

Instale as bibliotecas do sistema e reinstale o extra de áudio:

```bash
sudo apt install libportaudio2 portaudio19-dev
source .venv/bin/activate
python -m pip install --force-reinstall "sounddevice>=0.5"
ultron diagnose
```

## Nenhum microfone aparece

Confirme se o dispositivo está conectado e selecionado nas configurações de som do sistema. Depois rode:

```bash
ultron diagnose
```

O diagnóstico consulta os dispositivos, mas não grava áudio. A seleção por índice pode ser definida em `config/settings.toml` usando `input_device`.

## Configuração TOML inválida

O programa informa a seção ou a chave problemática. Verifique aspas, valores numéricos e seções duplicadas em `config/settings.toml`.

## Ollama não está instalado

Isso não impede a conclusão da Etapa 1. A integração de IA é opcional e será configurada em uma etapa própria.
