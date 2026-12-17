# Configuração de áudio e voz

## 1. Instalar dependências

No Linux Mint / Ubuntu, na raiz do repositório:

```bash
./scripts/install-voice-linux.sh
source .venv/bin/activate
```

O instalador prepara o ambiente Python e as bibliotecas de áudio. Não baixa modelos grandes automaticamente.

## 2. Baixar os modelos locais

```bash
ultron models download-vad
ultron models download-whisper --size tiny
ultron models download-voice --name pt_BR-cadu-medium
```

Tamanhos aproximados: o modelo Whisper tiny ocupa dezenas de MB e a voz Piper cadu medium cerca de 63 MB, além dos arquivos auxiliares. O VAD também ocupa poucos MB. Os arquivos ficam em `data/models/`.

## 3. Selecionar dispositivos

```bash
ultron devices
```

Edite `config/settings.toml`:

```toml
[audio]
input_device = -1
output_device = -1
sample_rate = 16000
channels = 1
output_volume = 1.0
speech_rate = 1.0
```

Use `-1` para o dispositivo padrão. Para selecionar um dispositivo específico, informe o índice exibido por `ultron devices`.

## 4. Testar voz de saída

```bash
ultron speak "Olá. Eu sou o Ultron."
```

## 5. Testar microfone e transcrição

```bash
ultron listen --push-to-talk
```

Pressione ENTER no terminal para ativar, fale uma frase e aguarde a transcrição. O modo `--once` encerra depois da primeira fala. Digite `q` e pressione ENTER para sair.

Atalhos globais:
- `Ctrl + Espaço`: ativar escuta.
- `Ctrl + Alt + Espaço`: interromper fala.
- `Ctrl + Shift + Esc`: parada de emergência.

No Wayland, atalhos globais podem não ser capturados pelo compositor. Use `--push-to-talk` como alternativa ou uma sessão Xorg/XWayland compatível.

## 6. Conversa e interrupção

Após ativar, o Ultron aceita várias falas dentro do intervalo `conversation_seconds`. A detecção de silêncio finaliza cada trecho. Durante a reprodução do Piper, “para”, “cancela”, “silêncio” e equivalentes podem interromper a fala quando o microfone capta claramente a voz. O atalho de interrupção é o caminho mais confiável, sobretudo com caixas de som; um headset reduz a chance de captar a própria voz sintetizada.

## 7. Palavra de ativação “Ultron”

Por padrão, `activation_mode = "hotkey"`. Os classificadores prontos do openWakeWord não são tratados como detectores da palavra portuguesa “Ultron”. Para usar um classificador personalizado:

1. Treine um detector com a ferramenta/documentação oficial openWakeWord para a expressão em português.
2. Exporte o classificador em ONNX.
3. Coloque-o em `data/models/wakeword/ultron.onnx`.
4. Prepare somente os recursos auxiliares ONNX: `ultron models prepare-wakeword`. O comando não baixa classificadores pré-treinados.
5. Edite:

```toml
[voice]
activation_mode = "wakeword"
wake_model_path = "data/models/wakeword/ultron.onnx"
wake_model_threshold = 0.65
wake_assets_dir = "data/models/wakeword-assets"
```

O limiar exige calibração com sua voz, microfone e ruído ambiente. Um classificador mal treinado pode gerar falsos disparos ou deixar de detectar a palavra. O atalho continua ativo como alternativa.

## Limitações desta etapa

- O sistema transcreve e confirma o texto em voz; o cérebro conversacional com Ollama chega na Etapa 4.
- A verificação biométrica de que o locutor é você será implementada na Etapa 3. Não use reconhecimento de voz como mecanismo de autorização para ações sensíveis.
- A interrupção por voz depende da acústica. O atalho interrompe diretamente o player.
- No hardware de referência, tiny/CPU int8 é o ponto inicial; latência menor que dois segundos não é garantida.
- Nenhuma amostra do microfone é salva por padrão.
