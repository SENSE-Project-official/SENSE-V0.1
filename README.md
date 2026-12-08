# SENSE v0.1

**A conversational AI companion for the Arduino UNO Q — wake word, Italian voice, hybrid local/cloud brain.**

You say *"SENSE"*, ask anything in Italian, and the device answers out loud through a Bluetooth speaker — like a small, private Alexa that can run its brain fully on-device when you want it to.

<p align="center">
  <img src="SENSE_V02_render.png" alt="SENSE v0.1 render" width="480">
</p>

---

## Why

Most voice assistants are black boxes: they live in the cloud, they only speak a handful of languages well, and you never control where your data goes. SENSE explores a different design:

- **Runs fully on-device** — local wake word, local speech recognition, local language model, local speech synthesis.
- **Optional cloud brain** — one environment variable switches to a cloud LLM, with *automatic* fallback to the local model if the connection drops.
- **Native Italian voice** — the assistant thinks and speaks Italian, not "English AI translated on the fly".
- **Real product feel, not a breadboard demo** — OLED interface, personality, wake word, stop command, and latency low enough to feel like a conversation.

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
SENSE V01/
├── firmware/
│   └── SENSE_V02/          STM32 sketch: OLED, sensors, buttons, piezo, UDP link
├── server/
│   ├── sense_server.py     the whole voice pipeline (wake → ASR → LLM → TTS → BT)
│   ├── sense.service       systemd user unit (starts at boot)
│   ├── install1.sh … 3.sh  setup scripts (models, piper, whisper, llama.cpp)
│   └── README.md           install & run instructions
├── *.kicad_pro / _pcb      SENSE V01 & V02 board (KiCad 9)
├── PCBWay_export/          production Gerbers + drill files
├── STL/  GCODE/  *.3mf     3D-printable enclosure (designed in Fusion)
├── *.FCStd                 Autodesk Fusion source files
└── hackster_story.md       the full project story
```

---

## Hardware

- **Arduino UNO Q (ABX00162)** — Qualcomm QRB2210 application processor running Linux + STM32U585 real-time microcontroller.
- **Custom PCB (SENSE_V02)** — designed in KiCad, DRC-clean, exported for production.
- **USB microphone** — capture opened directly on ALSA (`hw:V8S,0`) for minimum latency.
- **Generic Bluetooth speaker** — A2DP output over BlueZ/PipeWire with automatic reconnection.
- **1.3" SH1107 OLED (128×64)** — visual interface driven by the STM32 side.
- **LSM6DSO 6-axis IMU · SHT41 temp/humidity · SGP41 air quality · USB camera · LRA haptic motor · Li-Po battery** — sensing & feedback layer.
- **Enclosure designed in Autodesk Fusion** — parametric, M3 standoffs, battery compartment, camera mount, USB-C docking, lanyard attachment.

---

## Quick start

Full instructions live in [`server/README.md`](server/README.md). In short:

```bash
# 1. on the UNO Q (Linux side)
bash server/install2.sh        # llama.cpp + GGUF model + Piper + Whisper
bash server/install3.sh        # fixes for piper asset + whisper install

# 2. put your Gemini key (optional, cloud mode)
mkdir -p ~/.gemini_key_dir && echo "YOUR_KEY" > ~/sense/.gemini_key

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

1. WirePlumber runs with the **`main-embedded`** profile (`systemd` drop-in), which disables logind seat monitoring — otherwise a seat state of `online` instead of `active` prevents A2DP endpoints from being registered and the speaker is stolen by the desktop session.
2. The desktop session's WirePlumber unit is masked so only one audio policy manager owns the Bluetooth adapter.

---

## License

MIT — see [LICENSE](LICENSE).

## Credits

Built on [Arduino UNO Q](https://docs.arduino.cc/hardware/uno-q/), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Vosk](https://alphacephei.com/vosk/), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Piper](https://github.com/rhasspy/piper), [Qwen2.5](https://huggingface.co/Qwen), and the Google Gemini API.
