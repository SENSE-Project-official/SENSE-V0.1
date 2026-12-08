# SENSE v0.1 — Story (Hackster, sezioni pronte da incollare)

---

## [Titolo / tagline]

SENSE v0.1

SENSE is a conversational AI companion that listens, thinks and speaks — with the wake word "SENSE", an Italian voice, and a hybrid local/cloud brain running on the Arduino UNO Q.

---

## [Intro]

My name is Mario, and I'm passionate about electronics, embedded systems, industrial design, and artificial intelligence.

For the Autodesk University 2027 Product Challenge, I wanted to design something that feels like a real product rather than a traditional Arduino prototype. The result is SENSE v0.1: a compact AI-powered wearable companion that combines computer vision, environmental sensing, and an intuitive OLED interface into a single portable device.

The idea started with a simple question:

> What if a wearable device could understand its surroundings instead of simply measuring them?

SENSE is being designed entirely in Autodesk Fusion, using the Arduino UNO Q as its computing platform and a fully parametric mechanical workflow suitable for rapid prototyping and future manufacturing.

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
- **Real product feel, not a breadboard demo** — an OLED interface, a personality, a wake word, a stop command, and latency low enough to feel like a conversation.

SENSE is aimed at makers, engineers, students and professionals who want to see how a complete, production-style voice pipeline fits inside a single Arduino board.

---

## [What did I use?]

**UNO Q**

The heart of SENSE is the Arduino UNO Q, a powerful AI development board that combines a Qualcomm QRB2210 application processor with an STM32U585 real-time microcontroller.

**Hardware**

- **Arduino UNO Q (ABX00162)** — the computing platform: Qualcomm QRB2210 application processor running Linux + STM32U585 real-time microcontroller.
- **USB microphone** — audio capture, opened directly on ALSA (hw:V8S,0) for the lowest possible capture latency.
- **Generic Bluetooth speaker** — A2DP audio output, managed through BlueZ/PipeWire with automatic reconnection.
- **1.3" SH1107 OLED display (128×64)** — the visual interface, driven by the STM32 side.
- **LSM6DSO 6-axis IMU · SHT41 temperature & humidity · SGP41 air quality · USB camera module · LRA haptic motor · rechargeable Li-Po battery** — the sensing and feedback layer of the wearable.
- **Enclosure designed in Autodesk Fusion** — parametric, M3 standoffs, battery compartment, camera mount, USB-C docking opening, lanyard attachment.

**Software & AI services**

- **Arduino IDE / VS Code Arduino extension** — firmware for the STM32 microcontroller.
- **Whisper** — local automatic speech recognition (ASR).
- **Piper TTS** — local text-to-speech with the Italian voice it_IT-riccardo-x_low at 16 kHz.
- **qwen2.5-1.5b-instruct (Q4_K_M GGUF)** — the local language model, served by llama.cpp on the UNO Q's Linux side.
- **Google AI Studio / Gemini API** — the optional cloud LLM for the demo, with automatic fallback to the local model.
- **Hugging Face Model Library** — where the open models come from.
- **PipeWire / BlueZ / WirePlumber** — the audio graph and Bluetooth stack.
- **Autodesk Fusion** — mechanical design of the enclosure and internal assembly.

---

## [How it works?]

The system is split across the two processors of the UNO Q, exactly like a real product:

- **The STM32U585 (real-time side)** owns the OLED display, buttons, and low-level hardware. It talks to the Linux side over the Arduino Router Bridge (RPC with timeouts and keepalive).
- **The QRB2210 (Linux side)** runs the entire AI voice pipeline: audio capture, voice activity detection, wake word, ASR, LLM, TTS and Bluetooth playback.

Sensor and vision data are fused and presented through three complementary outputs:

- **OLED** for visual information,
- **haptic motor** for silent notifications,
- **speaker** for voice — now the star of the show.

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

## [Mechanical Design]

The enclosure is one of the most important parts of the project.

Rather than creating a simple box, the internal architecture is being developed around the real STEP model of the Arduino UNO Q imported into Autodesk Fusion.

Current mechanical features include:

- Parametric enclosure
- Internal M3 mounting standoffs
- Dedicated battery compartment
- OLED support frame
- Camera alignment mount
- USB-C reinforced docking opening
- Sensor ventilation channels
- Integrated lanyard attachment for backpacks, badges, or keychains

The entire assembly is designed to be manufacturable using 3D printing for prototyping and adaptable for future injection molding.

[immagine: Screenshot 2026-10-03 221146.png]

3D Model For SENSE

[immagine: image.png]

PCB For SENSE

---

## [AI + Human interaction]

**Environmental awareness** — Temperature, humidity and air quality summarized into clear information.

**Computer vision** — AI identifies objects and provides contextual information through the OLED display.

**Voice conversation** — Say "SENSE", ask in Italian, and get a spoken answer through the Bluetooth speaker — locally or in the cloud.

**Silent feedback** — Haptic patterns notify the user without requiring visual attention.

**Portable by design** — Rechargeable via USB-C and designed to be carried or worn anywhere.

---

## [Current development status]

SENSE v0.1 is currently progressing through the following stages:

**Done**
- Full voice pipeline on the UNO Q: capture → VAD → wake word → ASR → LLM → TTS → Bluetooth playback.
- Wake word "SENSE" with follow-up window, stop command, agent personality, echo-safe half-duplex audio.
- Hybrid local/cloud LLM with automatic fallback.
- Boot-to-listening in seconds via a systemd user service, with the Bluetooth speaker coming up as the default sink (WirePlumber `main-embedded` profile).
- Stop hardened at socket level: no blocked turns, no ghost fallback requests.
- OLED UI, Fusion enclosure, sensor suite, custom PCB (DRC-clean, Gerbers exported).

**In progress**
- Latency round two: reducing ASR and time-to-first-audio.
- Bluetooth session hardening: one persistent connection, no reconnect loops with speakers that announce their own status.

**Next**
- Enclosure refinement, PCB assembly, and the first fully functional prototype.

[immagine: dev status image.png]

**The vision**

SENSE is intended to become more than a wearable sensor — it is a compact AI companion that bridges digital intelligence and the physical world through thoughtful industrial design, accessible interaction, and the powerful capabilities of the Arduino UNO Q.

---

## [Conclusion]

SENSE v0.1 is more than a wearable gadget — it's an exploration of how artificial intelligence, industrial design, and embedded electronics can come together in a compact everyday product.

The next stages will focus on refining the enclosure, assembling the custom PCB, and bringing the first fully functional prototype to life using Autodesk Fusion, Arduino UNO Q, and PCBWay.

---

## [Code]

The whole project is open source (MIT license):

**[github.com/SENSE-Project-official/SENSE-V01](https://github.com/SENSE-Project-official/SENSE-V01)**

It contains:

- the **STM32 firmware** (OLED UI, sensors, buttons, piezo, UDP link to Linux),
- the complete **Python voice server** — `sense_server.py`, the entire pipeline in a single file,
- the **systemd unit** and setup scripts (models, Piper, Whisper, llama.cpp),
- the **KiCad project** with production Gerbers, the **Fusion/STL** enclosure sources and the **G-code** ready to print.
