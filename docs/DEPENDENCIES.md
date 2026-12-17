# Política de dependências e modelos

O núcleo e os comandos básicos não dependem de IA em nuvem. Os componentes de áudio são instalados somente quando o usuário executa o instalador de voz.

## Componentes da Etapa 2

| Componente | Uso | Licença | Observação |
|---|---|---|---|
| sounddevice 0.5+ / PortAudio | Captura e reprodução contínua | MIT (wrapper); PortAudio BSD-like | Linux requer bibliotecas PortAudio do sistema. |
| NumPy / SciPy | Buffers PCM e processamento de sinal | BSD-3-Clause | Usados em processamento local. |
| noisereduce | Redução espectral não estacionária | MIT | Aplicada ao áudio temporário em memória; em erro usa o sinal original. |
| Silero VAD ONNX | Detecção de fala em blocos | MIT | Executado via onnxruntime CPU; não instala PyTorch. |
| faster-whisper | Transcrição pt-BR offline | MIT | CPU int8; modelo tiny é o ponto inicial no i7-2600. |
| Piper TTS | Síntese pt-BR offline | GPL-3.0-or-later | Voz e código têm licenças separadas; o MODEL_CARD da voz é preservado. |
| openWakeWord | Detector de palavra de ativação | Apache-2.0 (código) | Necessita classificador ONNX próprio para “Ultron” em português. |
| pynput | Atalhos globais | LGPL-3.0 | No Linux a captura global pode depender de Xorg/XWayland. |

## Política dos modelos

Os instaladores não baixam modelos grandes automaticamente. Os comandos `ultron models` iniciam downloads explícitos e os guardam em `data/models/`, diretório ignorado pelo Git.

- **Silero VAD:** modelo ONNX baixado de commit fixado do repositório oficial e salvo localmente.
- **Whisper:** `tiny` é o padrão para começar no i7-2600 / 16 GB. `base` pode ter melhor qualidade, mas tende a custar mais CPU e memória. A latência precisa ser medida no equipamento.
- **Piper:** a voz `pt_BR-cadu-medium` é baixada do manifesto oficial de vozes. O código confere tamanho e MD5 de cada arquivo e preserva o `MODEL_CARD`. O cartão atual deve citar a base rdh e não lessac.
- **openWakeWord:** os recursos auxiliares são baixados separadamente. Modelos fornecidos pelo projeto incluem frases em inglês; eles não são tratados como um detector de “Ultron”. O classificador personalizado é instalado localmente em `data/models/wakeword/ultron.onnx`.

Arquivos de áudio de treinamento, perfil vocal e classificadores personalizados não são enviados ao GitHub.

## Instalação sem pacote tflite

Em Linux + Python 3.12, o instalador usa `pip install --no-deps openwakeword==0.6.0` após instalar as dependências ONNX necessárias. Isso evita uma dependência tflite-runtime separada que não acompanha todas as versões do Python. O código seleciona explicitamente o backend ONNX. O helper oficial de download interpreta uma lista vazia como “baixar todos os classificadores”; por isso o Ultron baixa diretamente somente os dois modelos de extração de atributos e não baixa os detectores prontos.

## Fontes oficiais

- [sounddevice](https://python-sounddevice.readthedocs.io/)
- [Silero VAD](https://github.com/snakers4/silero-vad)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [Piper Python API](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md)
- [Piper licensing](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md)
- [Piper voice licensing list](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)
- [Manifesto de vozes Piper](https://huggingface.co/rhasspy/piper-voices/blob/main/voices.json)
- [openWakeWord](https://github.com/dscripka/openWakeWord)
- [pynput](https://pynput.readthedocs.io/)

Licenças, tamanhos e requisitos de modelos devem ser revalidados ao atualizar as dependências. Esta documentação não é aconselhamento jurídico.
