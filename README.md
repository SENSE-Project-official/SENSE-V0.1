<p align="center">
  <img src="immagini_progetto/logo.jpeg" alt="SENSE logo" width="200">
</p>

# SENSE v0.1

**A conversational AI companion for the Arduino UNO Q — wake word, Italian voice, hybrid local/cloud brain.**

You say *"SENSE"*, ask anything in Italian, and the device answers out loud through a Bluetooth speaker — like a small, private Alexa that can run its brain fully on-device when you want it to.

<p align="center">
  <img src="immagini_progetto/progetto_su_tavolo.jpeg" alt="SENSE v0.1 setup: USB microphone, Arduino UNO Q, USB-C hub and Bluetooth speaker" width="760">
</p>

---

## Why

Most voice assistants are black boxes: they live in the cloud, they only speak a handful of languages well, and you never control where your data goes. SENSE explores a different design:

- **Runs fully on-device** — local wake word, local speech recognition, local language model, local speech synthesis.
- **Optional cloud brain** — one environment variable switches to a cloud LLM, with *automatic* fallback to the local model if the connection drops.
- **Native Italian voice** — the assistant thinks and speaks Italian, not "English AI translated on the fly".
- **Real product feel, not a breadboard demo** — a written personality, a wake word, a stop command, and latency low enough to feel like a conversation.

---

## How it works

```
   ┌────────────┐   UART/UDP    ┌──────────────────────────────────────────┐
   │  STM32U585 │ ────────────► │  Linux side (Python voice server)        │
   │  (sensors, │               │                                          │
   │   OLED,    │               │  Vosk streaming ──► wake word "SENSE"    │
   │   buttons) │               │       │              + beep (Alexa-like) │
   └────────────┘               │       ▼                                  │
        ▲                       │  Whisper (fallback ASR)                 │
        │ display               │       │                                  │
        │                       │       ▼                                  │
   ┌────┴─────┐                 │  Gemini API ──(fail)──► llama.cpp local  │
   │ OLED UI  │                 │  (cloud LLM)            (Qwen2.5 1.5B)  │
   └──────────┘                 │       │                                  │
                                │       ▼                                  │
   USB mic ──► ALSA (hw:V8S) ─► │  Piper TTS (it_IT-riccardo) ──► BT A2DP │
                                └──────────────────────────────────────────┘
```

| Stage | Primary | Fallback |
|---|---|---|
| Wake word | fuzzy match on Vosk partials (`sense, sensi, scense, senso`) | — |
| ASR | **Vosk** streaming (0.03 s) | **Whisper** `tiny` (int8) |
| LLM | **Google Gemini** (cloud, first token 0.5–0.8 s) | **llama.cpp** + Qwen2.5-1.5B Q4_K_M |
| TTS | **Piper** `it_IT-riccardo-x_low`, sentence-by-sentence streaming | — |
| Output | Bluetooth A2DP (PipeWire / WirePlumber `main-embedded`) | — |

**Stop command:** say *"stop"* or *"zitto"* at any moment — the SSE stream is closed at socket level and playback is cut in a fraction of a second, with no ghost fallback request left running.

---

## Latency

| Metric | Value |
|---|---|
| Wake word detection | immediate (on ASR partials, with acceptance beep) |
| ASR (Vosk) | ~0.03 s |
| First LLM token (cloud) | 0.5–0.8 s |
| First audible sentence | ~1–2 s |
| Stop command → silence | < 0.2 s |

The wins came from loading Piper in parallel with ASR, streaming TTS chunk-by-chunk, pre-loading Whisper/Vosk at boot, keeping the microphone open between turns (half-duplex muting instead of restarting it), and killing the LLM connection at socket level on stop.

---

## Repository layout

```
SENSE-V0.1/
├── firmware/SENSE_V02/   STM32 sketch: OLED UI, sensors, buttons, piezo, UDP link
├── server/
│   ├── sense_server.py   the whole voice pipeline (wake → ASR → LLM → TTS → BT)
│   ├── sense.service     systemd user unit (starts at boot)
│   ├── install1.sh … 3.sh setup scripts (llama.cpp, models, Piper, Whisper)
│   └── README.md         install & run instructions
├── hackster_story.md     the full project story
└── immagini_progetto/    logo and cover image
```

> Hardware design files are kept out of this repository — this repo is the software that makes SENSE talk.

---

## Hardware

Everything v0.1 actually runs on — the bench setup in the photo above:

- **Arduino UNO Q (ABX00162)** — Qualcomm QRB2210 application processor running Linux + STM32U585 real-time microcontroller.
- **USB microphone** — capture opened directly on ALSA (`hw:V8S,0`) for minimum latency.
- **Generic Bluetooth speaker** — A2DP output over BlueZ/PipeWire with automatic reconnection.
- **Monitor** — the display used during the development session.
- **USB-C hub** — power and peripherals connected to the board.

The STM32 firmware also ships the drivers for the OLED display, the sensor suite, the buttons and the piezo: they light up as soon as they are wired in for the next revision.

---

## Quick start

Full instructions live in [`server/README.md`](server/README.md). In short:

```bash
# 1. on the UNO Q (Linux side)
bash server/install2.sh        # llama.cpp + GGUF model + Piper + Whisper
bash server/install3.sh        # fixes for piper asset + whisper install

# 2. put your Gemini key (optional, cloud mode)
echo "YOUR_KEY" > ~/sense/.gemini_key

# 3. install the voice server as a boot service
mkdir -p ~/.config/systemd/user
cp server/sense.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now sense.service

# 4. flash the STM32 side
arduino-cli compile --fqbn arduino:zephyr:unoq firmware/SENSE_V02
arduino-cli upload  -p COM3   --fqbn arduino:zephyr:unoq firmware/SENSE_V02
```

Then just say **"SENSE"**.

---

## Notes on the audio stack

The Bluetooth speaker announces *"Connected / Disconnected"* from firmware, so reconnection loops must be avoided. Two things make audio deterministic on this board:

1. WirePlumber runs with the **`main-embedded`** profile (systemd drop-in), which disables logind seat monitoring — otherwise a seat state of `online` instead of `active` prevents A2DP endpoints from being registered and the speaker is stolen by the desktop session.
2. The desktop session's WirePlumber unit is masked so only one audio policy manager owns the Bluetooth adapter.

---

## Schematics

<p align="center">
  <img src="immagini_progetto/schema_connessioni.png" alt="SENSE v0.1 connection diagram: USB microphone and monitor through a USB-C hub into the Arduino UNO Q, Bluetooth audio out" width="900">
</p>

---

## License

MIT — see [LICENSE](LICENSE).

## Credits

Built on [Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q/), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Vosk](https://alphacephei.com/vosk/), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Piper](https://github.com/rhasspy/piper), [Qwen2.5](https://huggingface.co/Qwen), and the Google Gemini API.

Third-party components are used under their own licenses:

| Component | License |
|---|---|
| [Vosk](https://github.com/alphacep/vosk-api) | Apache-2.0 |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT |
| [Piper](https://github.com/rhasspy/piper) | MIT |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | MIT |
| [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | Apache-2.0 |
| [Google Gemini API](https://ai.google.dev/gemini-api/terms) | Google Terms of Service |
| Arduino UNO Q (ABX00162) | © Arduino S.r.l. — used under the [Arduino trademark guidelines](https://www.arduino.cc/en/about/trademarks) |
