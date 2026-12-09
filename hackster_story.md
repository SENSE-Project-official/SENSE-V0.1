# SENSE v0.1 — Story (Hackster, sezioni pronte da incollare)

---

## [Titolo / tagline]

SENSE v0.1

SENSE is a conversational AI companion that listens, thinks and speaks — with the wake word "SENSE", an Italian voice, and a hybrid local/cloud brain running on the Arduino UNO Q.

---

## [Intro]

My name is Mario, and I'm passionate about electronics, embedded systems, industrial design, and artificial intelligence.

For the Autodesk University 2027 Product Challenge, I wanted to design something that feels like a real product rather than a traditional Arduino prototype. The result is SENSE v0.1: a conversational AI companion built on the Arduino UNO Q — a voice interface that listens, thinks and speaks.

The idea started with a simple question:

> What if a device could understand its surroundings instead of simply measuring them?

SENSE runs on the Arduino UNO Q as its computing platform, with a software architecture built for a real product: a complete voice pipeline, an on-device brain, and a cloud brain as an optional upgrade.

With SENSE v0.1 the project took its biggest leap yet: SENSE now has a voice.

> What if a device could understand its surroundings — and talk to you about them?

v0.1 answers that question end-to-end: you say "SENSE", ask anything in Italian, and the device answers out loud through a Bluetooth speaker — like a small, private Alexa that can run its brain locally when you want it to.

---

## [Why was it created?]

Most voice assistants are black boxes: they live in the cloud, they only speak a handful of languages well, and you never control where your data goes.

I wanted to explore something different:

- **A voice assistant that can run fully on-device** — local wake word, local speech recognition, local language model, local speech synthesis.
- **An optional cloud brain** — when you want better answers, a cloud LLM can take over with a single environment variable, and the system falls back to the local model automatically if the connection drops.
- **Native Italian voice** — the assistant thinks and speaks Italian, not "English AI translated on the fly".
- **Real product feel, not a breadboard demo** — a personality, a wake word, a stop command, and latency low enough to feel like a conversation.

SENSE is aimed at makers, engineers, students and professionals who want to see how a complete, production-style voice pipeline fits inside a single Arduino board.

---

## [What did I use?]

**UNO Q**

The heart of SENSE is the Arduino UNO Q, a powerful AI development board that combines a Qualcomm QRB2210 application processor with an STM32U585 real-time microcontroller.

**Hardware (v0.1)**

Everything v0.1 needs to talk — nothing more:

- **Arduino UNO Q (ABX00162)** — the computing platform: Qualcomm QRB2210 application processor running Linux + STM32U585 real-time microcontroller.
- **USB microphone** — audio capture, opened directly on ALSA (hw:V8S,0) for the lowest possible capture latency.
- **Generic Bluetooth speaker** — A2DP audio output, managed through BlueZ/PipeWire.
- **Monitor** — the display used during the development session.
- **USB-C hub** — connecting the peripherals to the board.

**Software & AI services**

- **Arduino IDE / VS Code Arduino extension** — firmware for the STM32 microcontroller.
- **Vosk** — local streaming speech recognition, used for the wake word and the first-pass ASR.
- **Whisper** — local automatic speech recognition (ASR) as a safety net.
- **Piper TTS** — local text-to-speech with the Italian voice it_IT-riccardo-x_low at 16 kHz.
- **qwen2.5-1.5b-instruct (Q4_K_M GGUF)** — the local language model, served by llama.cpp on the UNO Q's Linux side.
- **Google AI Studio / Gemini API** — the optional cloud LLM for the demo, with automatic fallback to the local model.
- **Hugging Face Model Library** — where the open models come from.
- **PipeWire / BlueZ / WirePlumber** — the audio graph and Bluetooth stack.

**Enclosure**

- **Custom enclosure** — designed in Autodesk Fusion (`.f3d` and `.step` attached), 3D printed by **PCBWay** in PA12 nylon, sized to the official Arduino ABX00162 mounting holes.

---

## [How it works?]

Everything runs on the Linux side of the UNO Q: the QRB2210 owns the entire AI voice pipeline — audio capture, voice activity detection, wake word, ASR, LLM, TTS and Bluetooth playback. The STM32U585 real-time side stays free for low-level hardware; the firmware shipped in the repository drives display, sensors and buttons over the Arduino Router Bridge whenever they get wired in.

The whole interaction happens through one output: **voice, out loud through the Bluetooth speaker.**

**A single turn of conversation flows through six stages:**

1. **Capture** — arecord streams the USB microphone straight from ALSA at 48 kHz. No extra buffering, no PulseAudio in the capture path.
2. **Voice Activity Detection** — a custom, adaptive VAD watches RMS against a running noise floor, so it opens and closes utterances robustly even with background noise.
3. **Wake word** — fuzzy matching on "SENSE" works with accents, mumbling and partial recognitions. After a successful wake, a 12-second follow-up window opens: you can keep talking without repeating the wake word, Alexa-style.
4. **ASR** — Vosk transcribes *in streaming* while you are still speaking, so the wake word shows up on the partial results and the acceptance beep fires mid-sentence; when Vosk comes up empty, Whisper `tiny` runs as a safety net.
5. **LLM** — with a cloud key the answer comes from Gemini (first token in 0.5–0.8 s) and llama.cpp + Qwen2.5-1.5B takes over automatically on any failure; without a key the whole brain runs on-device. The conversation history is continuously cleaned so garbage transcripts never pollute the context.
6. **TTS + playback** — Piper synthesizes Italian speech, streamed chunk-by-chunk to the Bluetooth speaker through PipeWire, so audio starts before the whole sentence is generated.

**Conversation design:** saying "STOP" (or "ZITTO") halts the response immediately — a stop event and a turn ID cancel the streaming player, the TTS process and the LLM request mid-flight. The stop is enforced at socket level (the SSE connection is killed, so even a slow first token cannot keep the turn busy) and no fallback request is ever started after a stop, so an interrupted answer never leaves a ghost model running at 100 % CPU. Anything else you say during a response is transcribed and discarded, so it never blocks the turn. The agent also has a written personality in its system prompt: its name, its tone, its rules, always answering in Italian.

**Latency:** the first working version needed ~98 seconds per answer; after pipeline optimization it dropped to 8.6–11.1 seconds, and with the cloud LLM the first token arrives in 0.5–0.8 seconds and the first audible sentence in about 1–2 seconds. The wins came from loading Piper in parallel with ASR, streaming TTS chunk-by-chunk, pre-loading Whisper and Vosk at boot, keeping the microphone open (half-duplex muting instead of restarting it) between turns, and — the last fix — killing the LLM connection on stop.

Everything is designed to remain useful without cloud connectivity: local processing first, cloud as an enhancement.

---

## [AI + Human interaction]

**Voice conversation** — Say "SENSE", ask in Italian, and get a spoken answer through the Bluetooth speaker — locally or in the cloud.

**Private by design** — with no cloud key configured, the assistant runs entirely on-device: no account, no data leaving the board.

**Fast enough to feel natural** — an acceptance beep the moment it hears "SENSE", answers that start while the model is still generating, and a stop command that cuts everything in a fraction of a second.

**One board, one file** — the entire pipeline lives in a single Python server next to the firmware, so the whole system is easy to read, change and re-deploy.

---

## [Current development status]

SENSE v0.1 is currently progressing through the following stages:

**Done**
- Full voice pipeline on the UNO Q: capture → VAD → wake word → ASR → LLM → TTS → Bluetooth playback.
- Wake word "SENSE" with follow-up window, stop command, agent personality, echo-safe half-duplex audio.
- Hybrid local/cloud LLM with automatic fallback.
- Boot-to-listening in seconds via a systemd user service, with the Bluetooth speaker coming up as the default sink (WirePlumber `main-embedded` profile).
- Stop hardened at socket level: no blocked turns, no ghost fallback requests.

**In progress**
- Latency round two: reducing ASR and time-to-first-audio.
- Bluetooth session hardening: one persistent connection, no reconnect loops with speakers that announce their own status.

**Next**
- Sensors, display and enclosure integrated around the board for the next revision.

**The vision**

SENSE is intended to become more than a voice demo — it is a compact AI companion that bridges digital intelligence and the physical world through thoughtful design, accessible interaction, and the powerful capabilities of the Arduino UNO Q.

---

## [Conclusion]

SENSE v0.1 is more than a gadget — it's an exploration of how artificial intelligence and embedded electronics can come together in a compact everyday product.

The next stages will focus on integrating the sensor suite, the display and an enclosure designed around the Arduino UNO Q.

---

## [Code]

The whole project is open source (MIT license):

**[github.com/SENSE-Project-official/SENSE-V0.1](https://github.com/SENSE-Project-official/SENSE-V0.1)**

It contains:

- the **STM32 firmware** (display UI, sensors, buttons, piezo, UDP link to Linux),
- the complete **Python voice server** — `sense_server.py`, the entire pipeline in a single file,
- the **systemd unit** and setup scripts (models, Piper, Whisper, llama.cpp).

The hardware design files are kept outside of this repository (the enclosure CAD is attached to this project page).

---

## [Credits & licenses]

The whole project is MIT licensed (see `LICENSE` in the repository). Third-party components are used under their own terms:

- **Vosk** — Apache-2.0
- **faster-whisper** — MIT
- **Piper** — MIT
- **llama.cpp** — MIT
- **Qwen2.5-1.5B-Instruct** — Apache-2.0
- **Google Gemini API** — Google Terms of Service
- **Arduino UNO Q (ABX00162)** — © Arduino S.r.l., used under the Arduino trademark guidelines

Models are downloaded from the Hugging Face Model Library at install time.
