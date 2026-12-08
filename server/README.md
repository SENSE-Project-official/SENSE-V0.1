# SENSE — voice server

The whole voice pipeline lives in a single Python file: `sense_server.py`.

```
mic (ALSA hw:V8S,0) → VAD → Vosk streaming → wake word + beep
                                          → Whisper (fallback ASR)
                                          → Gemini cloud → llama.cpp local (fallback)
                                          → Piper TTS (sentence streaming)
                                          → Bluetooth A2DP
```

Runs as a **systemd user service** so it starts automatically at boot.

---

## Requirements

- Arduino UNO Q (Linux side), Python 3.11+
- `pipewire` + `wireplumber`, `bluez`, `alsa-utils`
- ~2 GB free disk for models

---

## Install

```bash
# llama.cpp binaries + GGUF model + Piper + voice + Whisper
bash install2.sh
bash install3.sh        # fixes for the piper asset and a non-root whisper install
```

Downloaded pieces:

| Component | Path |
|---|---|
| llama.cpp server | `~/sense/llama/.../llama-server` |
| Local LLM (Qwen2.5-1.5B-Instruct Q4_K_M) | `~/sense/models/qwen2.5-1.5b-instruct-q4_k_m.gguf` |
| Piper + Italian voice | `~/sense/piper/piper`, `~/sense/voices/it_IT-riccardo-x_low.onnx` |
| Whisper `tiny` (faster-whisper) | installed with `pip3 install --user` |
| Vosk model | `/home/arduino/sense_models/vosk-model-small-it-0.22` |

> Vosk is what makes the wake word and the 0.03 s ASR possible — Whisper alone would add seconds to every turn.

---

## Cloud brain (optional)

Without a key the assistant runs **fully local**. With a key it prefers the cloud and falls back to the local model automatically:

```bash
echo "YOUR_GEMINI_API_KEY" > ~/sense/.gemini_key      # or export SENSE_GEMINI_KEY
```

---

## Run as a boot service

```bash
mkdir -p ~/.config/systemd/user
cp sense.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now sense.service

tail -f ~/sense/server.log        # logs
```

---

## Audio stack (important on this board)

Two settings make Bluetooth audio deterministic. Without them the desktop session's
PipeWire/WirePlumber can steal the speaker, or A2DP endpoints never get registered:

**1. WirePlumber embedded profile** — `~/.config/systemd/user/wireplumber.service.d/embedded.conf`

```ini
[Service]
ExecStart=
ExecStart=/usr/bin/wireplumber -p main-embedded
```

The `main-embedded` profile disables logind seat monitoring: the SSH/linger session
reports seat state `online` instead of `active`, so the monitor never starts and no
A2DP endpoint is created (`br-connection-profile-unavailable`).

**2. Mask the desktop session's WirePlumber** (lightdm), so only one policy manager owns the adapter:

```bash
sudo systemctl --global mask wireplumber.service   # or mask the lightdm user unit specifically
```

Set your speaker once:

```bash
wpctl set-default <SINK_ID>       # e.g. 57. KIDSPARTYRGB
```

---

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `SENSE_MIC` | `v8s` | capture source (`v8s` USB mic / `mcu` board mic) |
| `SENSE_OUT` | `bt` | playback (`bt`, `lineout`, `default`, `piezo`) |
| `SENSE_BT_MAC` | `12:11:68:46:49:53` | paired speaker |
| `SENSE_BT_SINK` | `KIDSPARTYRGB` | sink name to match |
| `SENSE_WAKE` | `sense,sensi,scense,senso` | wake-word fuzzy variants |
| `SENSE_FOLLOWUP` | `12.0` | seconds of wake-free follow-up after an answer |
| `SENSE_BEEP` | `1` | acceptance beep on wake |
| `SENSE_ASR` | `tiny` | Whisper model (`tiny`/`base`…) |
| `SENSE_VOSK` | `/home/arduino/sense_models/...` | Vosk model path |
| `SENSE_LLM` | *(1.5B)* | `0.5b` for the small model, `local` to disable cloud |
| `SENSE_CLOUD_MODEL` | `gemini-3.5-flash-lite` | cloud model id |
| `SENSE_GEMINI_KEY` | *(none)* | API key (or `~/sense/.gemini_key`) |

---

## Flashing the STM32 side

```bash
arduino-cli compile --fqbn arduino:zephyr:unoq firmware/SENSE_V02
arduino-cli upload  -p COM3   --fqbn arduino:zephyr:unoq firmware/SENSE_V02
```

Avoid power-cycling the USB port during upload — the board enumerates the serial
port through `arduino-router` and a power cycle can race with it.

---

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| No sound from the Bluetooth speaker | WirePlumber not in `main-embedded` profile, or the desktop session owns the adapter |
| `br-connection-profile-unavailable` | same as above — no A2DP endpoint registered |
| Speaker announces "Connected/Disconnected" loops | the app reconnects too often; keep a single persistent connection |
| CPU pinned at 100 % after an answer | fixed: on **stop** the server closes the SSE socket and skips the local fallback (no ghost request) |
| Wake word not detected | check `server.log` for `wake rilevata`; adjust `SENSE_WAKE` |
| Very slow answers | cloud unreachable → check `LLM ... FAIL` lines in the log |
