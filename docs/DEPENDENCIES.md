# Política de dependências e modelos

A fundação do Ultron usa apenas a biblioteca padrão do Python. Dependências opcionais são instaladas por etapa para não baixar frameworks grandes antes de serem necessários.

## Seleção preliminar

| Componente | Uso previsto | Licença/compatibilidade observada | Decisão |
|---|---|---|---|
| sounddevice / PortAudio | Captura e reprodução de áudio | sounddevice declara MIT e suporte a Linux, macOS e Windows | Extra opcional de áudio; Linux precisa de PortAudio no sistema. |
| Silero VAD | Detecção de atividade de voz | Repositório declara MIT; Python 3.8+; requer PyTorch ou caminho ONNX | Avaliar ONNX CPU para reduzir dependências. |
| faster-whisper | Transcrição offline | MIT; Python 3.9+; CPU com quantização int8 é possível | Candidato principal para STT; tamanho do modelo será escolhido por benchmark. |
| openWakeWord | Palavra de ativação | Código Apache-2.0; os modelos pré-treinados incluídos têm CC BY-NC-SA 4.0 | Não redistribuir os modelos pré-treinados sem validar a licença; preferir modelo próprio com dados licenciados. |
| Piper (OHF-Voice) | Síntese de voz local | Piper atual é GPL-3.0-or-later; Python 3.9+; vozes têm licenças individuais | Candidato para TTS; escolher voz pt-BR após verificar o MODEL_CARD. |
| SpeechBrain ECAPA | Verificação de locutor | Apache-2.0; documentação atual indica Python 3.8.1–3.12 | Candidato para speaker verification; medir custo em CPU antes de fixar. |
| Ollama | Execução de LLM local | Aplicação separada, executada localmente | Opcional; nenhum modelo será baixado automaticamente. |

As licenças acima se referem ao código/projeto das bibliotecas, não necessariamente aos pesos, datasets ou vozes disponibilizados à parte.

## Hardware de referência

O alvo inicial é um Intel Core i7-2600, 16 GB de RAM e GPU integrada, sem pressupor aceleração CUDA. Isso significa:

- Priorizar inferência CPU, quantização e modelos pequenos.
- Não baixar modelos grandes durante a instalação.
- Medir latência real em vez de prometer resposta abaixo de dois segundos.
- Tratar transcrição, verificação de locutor e LLM como processos com limites de memória e timeout.
- Manter comandos determinísticos independentes do LLM.

## Fontes oficiais consultadas

- [sounddevice no PyPI](https://pypi.org/project/sounddevice/)
- [Silero VAD](https://github.com/snakers4/silero-vad)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [openWakeWord e licenças dos modelos](https://pypi.org/project/openwakeword/)
- [Piper OHF-Voice](https://github.com/OHF-Voice/piper1-gpl)
- [SpeechBrain — instalação](https://github.com/speechbrain/speechbrain/blob/develop/docs/installation.md)
- [Ollama — suporte a GPU](https://github.com/ollama/ollama/blob/main/docs/gpu.mdx)

Essa análise é preliminar e será repetida antes de adicionar cada dependência à instalação. Versões, licenças e requisitos de sistema podem mudar.
