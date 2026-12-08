#!/bin/bash
cd "$HOME" || exit 1
mkdir -p sense
cd sense || exit 1
df -h / | tail -1 > progress.log

# 1) OLLAMA (install in home, no sudo)
if [ ! -x ollama/bin/ollama ]; then
  echo "== ollama download ==" >> progress.log
  curl -fL --retry 3 -o ollama.tgz https://ollama.com/download/ollama-linux-arm64.tgz || { echo OLLAMA_DL_FAIL >> progress.log; exit 1; }
  mkdir -p ollama
  tar -xzf ollama.tgz -C ollama --strip-components=1 || { echo OLLAMA_EXTRACT_FAIL >> progress.log; exit 1; }
  rm -f ollama.tgz
fi
echo "== ollama serve ==" >> progress.log
if ! pgrep -f "ollama serve" > /dev/null; then
  (OLLAMA_MODELS="$HOME/sense/models" ./ollama/bin/ollama serve > ollama.log 2>&1 &)
  sleep 4
fi
echo "== pull model ==" >> progress.log
OLLAMA_MODELS="$HOME/sense/models" ./ollama/bin/ollama pull qwen2.5:1.5b >> progress.log 2>&1 || echo MODEL_PULL_FAIL >> progress.log

# 2) PIPER TTS + voce italiana
echo "== piper ==" >> progress.log
if [ ! -d piper ]; then
  curl -fL --retry 3 -o piper.zip https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_aarch64.zip && \
  mkdir -p piper && python3 -m zipfile -e piper.zip piper/ && rm -f piper.zip || echo PIPER_FAIL >> progress.log
fi
mkdir -p voices
if [ ! -f voices/it_IT-riccardo-x_low.onnx ]; then
  curl -fL --retry 3 -o voices/it_IT-riccardo-x_low.onnx "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/it/it_IT/riccardo-x_low/it_IT-riccardo-x_low.onnx" || echo VOICE_FAIL >> progress.log
  curl -fL --retry 3 -o voices/it_IT-riccardo-x_low.onnx.json "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/it/it_IT/riccardo-x_low/it_IT-riccardo-x_low.onnx.json" || echo VOICE_JSON_FAIL >> progress.log
fi
ls -la voices/ >> progress.log 2>&1

# 3) ASR: faster-whisper in venv
echo "== whisper ==" >> progress.log
if [ ! -d venv ]; then
  python3 -m venv venv || echo VENV_FAIL >> progress.log
fi
./venv/bin/pip install -q faster-whisper >> progress.log 2>&1 || echo PIP_FAIL >> progress.log

echo "== DONE ==" >> progress.log
df -h / | tail -1 >> progress.log
