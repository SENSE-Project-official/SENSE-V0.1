#!/bin/bash
cd "$HOME/sense" || exit 1
df -h / | tail -1 > progress2.log

# 1) llama.cpp binari linux arm64
if [ ! -x llama/build/bin/llama-server ]; then
  echo "== llama.cpp download ==" >> progress2.log
  curl -fL --retry 3 -o llama.tar.gz \
    "https://github.com/ggml-org/llama.cpp/releases/download/b12328/llama-b12328-bin-ubuntu-arm64.tar.gz" \
    || { echo LLAMA_DL_FAIL >> progress2.log; exit 1; }
  mkdir -p llama
  tar -xzf llama.tar.gz -C llama || { echo LLAMA_EXTRACT_FAIL >> progress2.log; exit 1; }
  rm -f llama.tar.gz
  find llama -name 'llama-server' -o -name 'llama-cli' | head -5 >> progress2.log
fi

# 2) Modello GGUF leggero (Qwen2.5 0.5B istruzione, ~400 MB)
if [ ! -f models/qwen2.5-0.5b-instruct-q4_k_m.gguf ]; then
  echo "== modello gguf ==" >> progress2.log
  mkdir -p models
  curl -fL --retry 3 -o models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf" \
    || echo MODEL_GGUF_FAIL >> progress2.log
fi

# 3) Piper TTS + voce italiana
echo "== piper ==" >> progress2.log
if [ ! -x piper/piper ]; then
  curl -fL --retry 3 -o piper.zip \
    "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_aarch64.zip" || echo PIPER_DL_FAIL >> progress2.log
  mkdir -p piper
  python3 -m zipfile -e piper.zip piper/ && rm -f piper.zip || echo PIPER_EXTRACT_FAIL >> progress2.log
  chmod +x piper/piper 2>/dev/null
fi
mkdir -p voices
if [ ! -f voices/it_IT-riccardo-x_low.onnx ]; then
  curl -fL --retry 3 -o voices/it_IT-riccardo-x_low.onnx \
    "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/it/it_IT/riccardo-x_low/it_IT-riccardo-x_low.onnx" || echo VOICE_FAIL >> progress2.log
  curl -fL --retry 3 -o voices/it_IT-riccardo-x_low.onnx.json \
    "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/it/it_IT/riccardo-x_low/it_IT-riccardo-x_low.onnx.json" || echo VOICE_JSON_FAIL >> progress2.log
fi

# 4) ASR: faster-whisper in venv
echo "== whisper ==" >> progress2.log
if [ ! -x venv/bin/pip ]; then
  python3 -m venv venv || echo VENV_FAIL >> progress2.log
fi
./venv/bin/pip install -q faster-whisper >> progress2.log 2>&1 || echo PIP_FAIL >> progress2.log

echo "== DONE ==" >> progress2.log
df -h / | tail -1 >> progress2.log
