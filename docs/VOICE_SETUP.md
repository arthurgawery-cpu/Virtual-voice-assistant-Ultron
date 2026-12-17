# Configuração de áudio, fala e wake word

## Dependências e modelos

~~~bash
./scripts/install-full-linux.sh
source .venv/bin/activate
ultron models download-vad
ultron models download-whisper --size tiny
ultron models download-voice --name pt_BR-cadu-medium
ultron models download-speaker
~~~

## Dispositivos e testes

~~~bash
ultron devices
ultron speak "Olá. Eu sou o Ultron."
ultron listen --push-to-talk
~~~

Use -1 em config/settings.toml para usar o dispositivo padrão. Para seleção específica, informe o índice mostrado por ultron devices.

No push-to-talk, ENTER ativa, m silencia, u reativa e q encerra. Atalhos globais: Ctrl+Espaço ativa, Ctrl+Alt+Espaço interrompe e Ctrl+Shift+Esc encerra. No Wayland, atalhos globais podem ser limitados; use push-to-talk como alternativa.

## Cadastro e calibração do locutor

~~~bash
ultron voice enroll
ultron voice test --label owner
ultron voice calibrate
ultron voice metrics
~~~

O cadastro usa cinco frases. As gravações são processadas na memória e somente embeddings são guardados em data/voice-profile. Calibração pede várias amostras próprias e amostras de outra pessoa. A pontuação obtida não certifica que a voz é ao vivo.

Para operações de risco médio, o Ultron solicita duas palavras aleatórias e exige uma frase de confirmação dinâmica. Isso dificulta reproduzir uma confirmação fixa, mas não impede clonagem de voz em tempo real.

## Treinar “Ultron” em português

O classificador é treinado localmente porque a pronúncia depende de sua voz. Use variedade na forma de dizer “Ultron”, distância do microfone e ruído ambiente.

~~~bash
ultron wake collect positive --count 30
ultron wake collect negative --count 60
ultron wake train
ultron wake status
~~~

Nas positivas, fale apenas “Ultron”. Nas negativas, grave fala comum sem dizer a palavra. O treinamento exige pelo menos 15 positivas e 25 negativas; 30/60 é o ponto de partida recomendado. Os WAVs são preservados em data/wakeword até você executar:

~~~bash
ultron wake clear
~~~

O modelo exportado fica em data/models/wakeword/ultron.onnx, com limiar e métricas de validação em ultron.metadata.json. Revise o desempenho, repita a coleta se necessário e teste em cada ambiente. A amostra de validação não garante falsos disparos baixos.

Quando o detector estiver adequado, altere em config/settings.toml:

~~~toml
[voice]
activation_mode = "wakeword"
wake_model_path = "data/models/wakeword/ultron.onnx"
~~~

Mantenha o atalho como alternativa.

## Solução de problemas

- Sem captura: confira ultron devices, permissões do microfone e PulseAudio/PipeWire.
- Sem som: teste ultron speak, escolha output_device e confira a voz Piper.
- STT lento: inicie com Whisper tiny, CPU int8 e até quatro threads.
- Wake word dispara demais: acrescente exemplos negativos com vozes, ruídos e palavras parecidas; aumente o limiar manualmente se necessário.
- Atalhos não funcionam: no Wayland use push-to-talk ou sessão Xorg compatível.
