#!/bin/bash
cd "$HOME/sense" || exit 1
df -h / | tail -1 > progress3.log

# 1) Piper TTS (asset .tar.gz) + voce italiana (path main)
echo "== piper ==" >> progress3.log
if [ ! -x piper/piper ]; then
  curl -fL --retry 3 -o piper.tar.gz \
    "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_aarch64.tar.gz" \
    || { echo PIPER_DL_FAIL >> progress3.log; exit 1; }
  mkdir -p piper
  tar -xzf piper.tar.gz -C piper --strip-components=1 || tar -xzf piper.tar.gz -C piper || { echo PIPER_EXTRACT_FAIL >> progress3.log; exit 1; }
  rm -f piper.tar.gz
  find piper -maxdepth 2 -type f | head -10 >> progress3.log
  chmod +x piper/piper 2>/dev/null
fi
mkdir -p voices
if [ ! -f voices/it_IT-riccardo-x_low.onnx ]; then
  curl -fL --retry 3 -o voices/it_IT-riccardo-x_low.onnx \
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT/riccardo/x_low/it_IT-riccardo-x_low.onnx" || echo VOICE_FAIL >> progress3.log
  curl -fL --retry 3 -o voices/it_IT-riccardo-x_low.onnx.json \
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT/riccardo/x_low/it_IT-riccardo-x_low.onnx.json" || echo VOICE_JSON_FAIL >> progress3.log
fi
ls -la voices/ >> progress3.log 2>&1

# 2) ASR: faster-whisper con pip --user (venv non disponibile senza sudo)
echo "== whisper ==" >> progress3.log
pip3 install -q --user --break-system-packages faster-whisper >> progress3.log 2>&1 \
  && echo PIP_OK >> progress3.log || echo PIP_FAIL >> progress3.log

echo "== DONE ==" >> progress3.log
df -h / | tail -1 >> progress3.log
