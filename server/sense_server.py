#!/usr/bin/env python3
"""
SENSE server di dialogo (gira sul Linux della UNO Q, user arduino, no sudo).

UDP 5005  MCU -> server : SPKS (inizio utterance), SPMM +128B PCM u8 8k,
                             SPME (fine utterance), keepalive NTP reindirizzato
UDP 8888  server -> MCU : SPKS (reset buffer), SPKM + dati PCM, SPMF (play),
                             SPKH (keepalive AI -> status bar "AI ok")

Pipeline: whisper (faster-whisper) -> llama-server (llama.cpp, Qwen2.5-0.5B)
          -> piper (voce it) -> PCM u8 8k -> MCU -> piezo D5
"""
import json
import os
import re
import difflib
import socket
import struct
import subprocess
import threading
import time
import wave
import io

import numpy as np

HOME = os.path.expanduser("~")
SENSE = os.path.join(HOME, "sense")
LLAMA = os.path.join(SENSE, "llama", "build", "bin", "llama-server")
# fallback: l'estratto può mettere i binari in posizioni diverse
if not os.path.exists(LLAMA):
    for root, _dirs, files in os.walk(os.path.join(SENSE, "llama")):
        if "llama-server" in files:
            LLAMA = os.path.join(root, "llama-server")
            break
# modello LLM: 1.5B (default, risposte molto migliori) oppure 0.5B
# (piu' veloce) con SENSE_LLM=0.5b
_LLM_15 = os.path.join(SENSE, "models", "qwen2.5-1.5b-instruct-q4_k_m.gguf")
_LLM_05 = os.path.join(SENSE, "models", "qwen2.5-0.5b-instruct-q4_k_m.gguf")
MODEL = _LLM_05 if os.environ.get("SENSE_LLM") == "0.5b" else _LLM_15

# ------------------------------------------------------------- cloud (LLM)
# Modalita' online per la demo: Google Gemini API, tier GRATUITO (nessuna
# carta di credito, limiti generosi per uso non commerciale). Endpoint
# OpenAI-compatible -> stesso codice del modello locale.
# Key: env SENSE_GEMINI_KEY oppure file /home/arduino/sense/.gemini_key
# (SENSE_LLM=local disattiva il cloud anche con la key presente).
CLOUD_URL = ("https://generativelanguage.googleapis.com/v1beta/openai/"
             "chat/completions")
CLOUD_MODEL = os.environ.get("SENSE_CLOUD_MODEL", "gemini-3.5-flash-lite")
LOCAL_URL = "http://127.0.0.1:8080/v1/chat/completions"


def _cloud_key() -> str:
    k = os.environ.get("SENSE_GEMINI_KEY", "").strip()
    if k:
        return k
    try:
        with open(os.path.join(SENSE, ".gemini_key")) as f:
            return f.read().strip()
    except OSError:
        return ""


def _endpoints():
    """Endpoint LLM in ordine: cloud (demo online) -> locale (fallback).

    Se la key manca, la rete cade o il cloud e' in rate-limit, la chiamata
    ripiega subito sul modello locale: la demo non si ferma mai.
    """
    eps = []
    key = _cloud_key()
    if key and os.environ.get("SENSE_LLM") != "local":
        eps.append((CLOUD_URL, key, CLOUD_MODEL))
    eps.append((LOCAL_URL, "", None))
    return eps
PIPER = os.path.join(SENSE, "piper", "piper")
VOICE = os.path.join(SENSE, "voices", "it_IT-riccardo-x_low.onnx")

MCU_IP = "127.0.0.1"
MCU_PORT = 8888      # porta a cui il MCU ascolta (BridgeUDP locale)
SRV_PORT = 5005      # porta che il MCU usa come origine/destinazione

# ---------------------------------------------------------------- microfono
# "v8s"  : microfono USB V8S sulla board (cattura ALSA, digitale, pulito)
# "mcu"  : MAX9814 su A0 -> PCM via UDP dal firmware
MIC_SOURCE = os.environ.get("SENSE_MIC", "v8s")
# per NOME, non per indice: al ricollegamento USB il V8S puo' cambiare
# card number (e' successo: 1 -> 0) e hw:1,0 avrebbe puntato alla scheda
# audio della board causando silenzio digitale / "Invalid argument"
MIC_DEV = "hw:V8S,0"      # V8S: solo stereo 48k S16_LE


def _find_mic_dev() -> str:
    """Risolve il device di cattura per NOME card.

    Al ricollegamento USB il V8S puo' cambiare card number (successo:
    1 -> 0): un hw:1,0 fisso avrebbe puntato alla scheda audio della
    board -> silenzio digitale o 'Invalid argument'.
    """
    try:
        with open("/proc/asound/cards") as f:
            for line in f:
                # es: " 0 [V8S            ]: USB-Audio - V8S"
                if "V8S" in line and "[" in line:
                    return "hw:V8S,0"
    except OSError:
        pass
    return MIC_DEV
MIC_SR = 48000
# VAD lato server (valori RMS su frame 6.25 ms; misurati: rumore 0.0001-0.003,
# voce 0.008-0.119 -> soglie con margine sotto la voce)
VAD_OPEN = 0.010
VAD_CLOSE = 0.005
VAD_SILENCE_S = 0.50     # silenzio per chiudere l'utterance (0.40 frammentava
                         # la frase in pezzi, 0.80 costava 0.3 s in più a
                         # ogni frase: 0.50 compromesso misurato)
VAD_MIN_S = 0.80         # parlato minimo per non scartare un colpo di rumore
VAD_MAX_S = 15.0         # sicurezza: utterance massimo
# half-duplex: il microfono resta muto per MUTE_AFTER_S dopo ogni playback,
# cosi' l'eco dello speaker non riattiva il VAD (utterance fantasma = CPU bruciata)
MUTE_AFTER_S = 0.8

LOG = os.path.join(SENSE, "server.log")

# ---------------------------------------------------------------- audio out
# "bt"      : PipeWire -> sink predefinito (Bluetooth KIDSPARTYRGB)
# "default" : PipeWire -> sink predefinito (stesso di "bt", esplicito)
# "lineout" : uscita analogica Arduino (LOUT / cuffie)
# "piezo"   : PCM via UDP -> MCU -> piezo D5 (storico)
PLAYBACK = os.environ.get("SENSE_OUT", "bt")
# se True, riproduce anche sul piezo D5 insieme all'uscita principale
PLAYBACK_PIEZO = os.environ.get("SENSE_OUT_PIEZO", "0") == "1"
# nodo PipeWire per l'uscita analogica (risolto a runtime da wpctl)
LINEOUT_MATCH = "Lineout"

# ---------------------------------------------------------------- BT keepalive
# Cassa Bluetooth accoppiata (KIDSPARTYRGB). La cassa e' "pigra": ogni
# evento di connessione le fa pronunciare l'annuncio di fabbrica ad alto
# volume, quindi il supervisor riconnette SOLO se disconnessa, con backoff
# lento, e non disconnette mai di proposito.
# MAC della cassa. Vuoto = auto-scoperta dalla lista dei dispositivi
# accoppiati (matcha l'alias con BT_SINK_MATCH; mai il microfono V8S, che
# e' anch'esso accoppiato e espone un UUID Audio Sink).
BT_MAC = os.environ.get("SENSE_BT_MAC", "12:11:68:46:49:53")
# match del sink PipeWire creato dalla cassa ("bluez_output.XX.XX..." o
# "KIDSPARTYRGB"): entrambi i pattern basta che compaiano in wpctl status
BT_SINK_MATCH = os.environ.get("SENSE_BT_SINK", "KIDSPARTYRGB")
BT_SINK_ALT = "bluez_output"
BT_CHECK_S = 15          # quanto spesso verifica lo stato
BT_RETRY_S = 60          # backoff quando la cassa non risponde (spenta)
BT_RETRY_MAX_S = 300     # backoff massimo con tentativi ripetuti falliti

llama_proc = None
_whisper = None
_whisper_lock = threading.Lock()
conv = []            # storico breve (prompt LLM)
BUSY = threading.Lock()
# timestamp (time.time()) fino al quale il microfono e' muto (anti-eco)
_mute_until = 0.0
_mute_lock = threading.Lock()
# fermo volontario durante la risposta (STOP/ZITTO): interrompe stream LLM
# + playback. Il microfono resta APERTO durante la risposta (deve sentire
# il fermo): tutto cio' che non e' un fermo viene trascritto e scartato.
_stop_event = threading.Event()
_active_player = None       # _StreamPlayer del turno corrente
_turn_id = 0                # contatore turni (scarta utterance orfane)
_spoken = []                # frasi recenti dette da SENSE (rileva eco)
_spoken_lock = threading.Lock()

# connessione SSE aperta dallo stream LLM in corso.
# Senza questo, un fermo dell'utente durante l'ATTESA del primo token
# (cloud lento o prefill del modello locale: fino a 30 s) restava bloccato
# in `for raw in r`: il turno restava occupato, le parole successive venivano
# scartate e la CPU restava al 100% (llama-server che finiva il prefill di
# una richiesta a cui nessuno ascoltava piu'). Il watchdog chiude il socket
# appena scatta lo stop, cosi' la read in corso viene interrotta subito.
_conn_lock = threading.Lock()
_cur_conn = None            # response SSE corrente
_cur_gen = 0                # generazione (evita che un watchdog vecchio
                            # chiuda la connessione del turno successivo)

# ------------------------------------------------------------ wake word
# stile Alexa: SENSE risponde solo se lo chiami. La wake word viene cercata
# nella trascrizione (fuzzy: l'ASR sente 'sensi'/'scense'/'assenso').
# Dopo una risposta resta aperta una finestra di follow-up in cui si
# risponde anche SENZA wake word (come la modalita' conversazione di Alexa).
WAKE_WORDS = [w.strip().lower()
              for w in os.environ.get("SENSE_WAKE", "sense,sensi,scense,senso")
              .split(",") if w.strip()]
WAKE_FOLLOWUP_S = float(os.environ.get("SENSE_FOLLOWUP", "12.0"))
# 'ding' di accettazione emesso APPENA la wake word e' rilevata sui
# risultati parziali di vosk (stile Alexa): l'utente sa che SENSE ha
# sentito mentre sta ancora parlando, senza aspettare la fine della frase.
WAKE_BEEP = os.path.join(SENSE, "wake_beep.wav")
WAKE_BEEP_EN = os.environ.get("SENSE_BEEP", "1") == "1"
_wake_until = 0.0          # finestra follow-up attiva fino a questo timestamp
_wake_lock = threading.Lock()


def _is_wake(text: str) -> bool:
    """True se il testo contiene la wake word (fuzzy, tollerante all'ASR).

    L'ASR italiano sente spesso "SENSE" come "senza"/"senso": serve una
    soglia piu' bassa quando la parola ha lo stesso inizio della wake word
    (stessa radice), altrimenti la wake word va perduta e SENSE non risponde.
    """
    t = " " + re.sub(r"[^a-zàèéìòù ]", " ", text.lower()) + " "
    for w in WAKE_WORDS:
        if f" {w} " in t:
            return True
        for tok in t.split():
            if len(tok) < 4:
                continue
            if difflib.SequenceMatcher(None, tok, w).ratio() >= 0.75:
                return True
            # stessa radice (es. "senza"/"sense" = 0.60, "sensi"/"sense")
            if tok[:3] == w[:3] and \
                    difflib.SequenceMatcher(None, tok, w).ratio() >= 0.55:
                return True
    return False


def _strip_wake(text: str) -> str:
    """Rimuove la wake word dal testo, anche nelle varianti fuzzy note.

    Prima partiva solo "sense"/"senso" letterali: la wake word sentita
    dall'ASR come "senza" restava nella frase e arrivava all'LLM come se
    fosse la domanda dell'utente -> risposte comiche a proposito di nulla.

    Per le varianti fuzzy si usa una lista esplicita (le mishear reali
    dei log: senza/senze) + alta similarita' (>=0.75): la sola regola
    della radice "sen..." avrebbe tolto parole legittime come "senti"
    o "sentire" in testo all'indietro. La variante fuzzy vale solo se
    e' la PRIMA parola: li l'utente mette la wake word.
    """
    toks = re.sub(r"[^a-z0-9àèéìòù ]", " ", text.lower()).split()
    variants = set(WAKE_WORDS) | {"senza", "senze"}
    out = []
    for i, tok in enumerate(toks):
        if tok in WAKE_WORDS:
            continue                      # wake word letterale, dovunque
        if tok.startswith("sent"):
            out.append(tok)               # "senti"/"sentire": parole vere,
            continue                      # matchano con "sensi" (0.8)
        if i == 0 and tok in variants:
            continue                      # "senza"/"senze" all'inizio
        if i == 0 and len(tok) <= 7 and any(
                difflib.SequenceMatcher(None, tok, w).ratio() >= 0.75
                for w in WAKE_WORDS):
            continue                      # es. "sens"/"sensa" iniziale
        out.append(tok)
    return " ".join(out)


def _followup_active() -> bool:
    with _wake_lock:
        return time.time() < _wake_until


def _make_beep():
    """Genera una volta sola il wav del 'ding' di accettazione."""
    if not WAKE_BEEP_EN or os.path.exists(WAKE_BEEP):
        return
    sr = 16000
    out = []
    for f, d in ((523.25, 0.08), (659.25, 0.14)):   # Do5 -> Mi5
        n = int(sr * d)
        env = np.minimum(1.0, np.linspace(0, 1, n) * 20.0) \
            * np.exp(-np.linspace(0, 1, n) * 2.5)
        out.append(0.65 * env * np.sin(2 * np.pi * f * np.arange(n) / sr))
    pcm = np.clip(np.concatenate(out) * 32767.0,
                  -32768, 32767).astype(np.int16)
    with wave.open(WAKE_BEEP, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def _wake_beep():
    """'Ding' di accettazione emesso appena la wake word e' sentita.

    Stile Alexa: due note brevi (Do5 -> Mi5) con fade, riprodotte con
    pw-cat NON bloccante (il loop mic deve continuare a ascoltare il resto
    della frase). Non tocca _mute_until: il microfono resta aperto,
    altrimenti la seconda meta' della frase andrebbe perduta.
    """
    if not WAKE_BEEP_EN:
        return
    try:
        _make_beep()
        # niente --media-role: con "Notification" WirePlumber puo' routare
        # il flusso su un sink diverso da quello predefinito (il ding finiva
        # dove non si sentiva). Senza role va al sink di default, come il TTS.
        subprocess.Popen(["pw-cat", "--playback", WAKE_BEEP],
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        log("beep emesso")
    except Exception as e:
        log(f"wake beep FAIL: {e}")


# comandi di fermo: interrompono la risposta in corso. Tutto il resto
# (domande, commenti, "ok" a meta') NON deve bloccare la risposta.
_STOP_RE = re.compile(
    r"\b(?:stop|fermati|ferma|zitto|zitta|basta|silenzio|taci|pausa|"
    r"stoppa|cessa|tai|basta così)\b", re.IGNORECASE)


def _is_stop(text: str) -> bool:
    """True se l'utterance e' un comando di fermo (fuzzy sull'ASR)."""
    t = " " + re.sub(r"[^a-zàèéìòù ]", " ", text.lower()) + " "
    t = re.sub(r"\s{2,}", " ", t)
    if _STOP_RE.search(t):
        return True
    # tolleranza ASR: "zitto"/"zita", "stop"/"stoppa", "basta"/"bastaaa"
    # (stessa lettera iniziale: altrimenti "stai" -> "taci" = 0.75)
    for tok in t.split():
        if len(tok) < 4:
            continue
        for w in ("stop", "zitto", "fermati", "basta", "silenzio", "taci"):
            if tok[0] == w[0] and \
                    difflib.SequenceMatcher(None, tok, w).ratio() >= 0.72:
                return True
    return False


def _remember_spoken(sentence: str):
    with _spoken_lock:
        _spoken.append(sentence)
        del _spoken[:-12]           # tiene solo le ultime 12 frasi


def _is_echo(text: str) -> bool:
    """True se il testo somiglia a qualcosa che SENSE sta/appena dicendo.

    Serve a non far scattare il fermo sull'eco della propria voce (lo
    speaker viene ripreso dal microfono): se la maggior parte delle parole
    compare nelle frasi recenti, e' eco, non un comando dell'utente.
    """
    toks = [w for w in re.sub(r"[^a-zàèéìòù ]", " ", text.lower()).split()]
    if len(toks) < 2:
        return False                # una parola sola: troppo poco per dire
    with _spoken_lock:
        blob = " ".join(_spoken).lower()
    if not blob:
        return False
    hit = sum(1 for w in toks if w in blob)
    return hit >= max(2, int(0.7 * len(toks)))


def log(msg):
    # stdout e' già rediretto su server.log (>> server.log): solo print,
    # altrimenti ogni riga finisce due volte nel file
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


# ---------------------------------------------------------------- UDP
tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
tx.bind(("127.0.0.1", 0))

# porta reale del MCU: il firmware può aprire 8888..8891 (8888 può restare
# occupata da un socket fantasma nel router). La apprendiamo dal sorgente
# dei pacchetti ricevuti.
mcu_addr = ("127.0.0.1", 8888)


def send_mc(data: bytes):
    tx.sendto(data, mcu_addr)


def keepalive_loop():
    """SPKH ogni 10 s: il firmware accende 'AI ok' con TTL 30 s."""
    while True:
        try:
            send_mc(b"SPKH")
        except Exception:
            pass
        time.sleep(10)


# ---------------------------------------------------------------- LLM
def start_llama():
    global llama_proc
    if not os.path.exists(LLAMA):
        log(f"llama-server non trovato ({LLAMA})")
        return
    if not os.path.exists(MODEL):
        log(f"modello GGUF non trovato ({MODEL})")
        return
    llama_proc = subprocess.Popen(
        [LLAMA, "-m", MODEL, "--host", "127.0.0.1", "--port", "8080",
         "-c", "1024", "-t", "4", "--no-warmup"],
        stdout=open(os.path.join(SENSE, "llama.log"), "a"),
        stderr=subprocess.STDOUT,
    )
    log("llama-server avviato (PID %s), attesa readiness..." % llama_proc.pid)
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=1)
            log("llama-server pronto")
            return
        except Exception:
            time.sleep(1)
    log("llama-server non pronto dopo 60s")


# (la wake word viene rimossa da _strip_wake, che gestisce anche le
# varianti fuzzy tipo "senza" sentite dall'ASR al posto di "SENSE")


# risposte di rifiuto: NON vanno nello storico, altrimenti il modello
# impara il pattern "utente -> non ho capito" e lo ripete (bug visto)
_REFUSAL_RE = re.compile(
    r"non\s+(?:ho\s+)?capito|non\s+riesco\s+a\s+capire|"
    r"non\s+capisco\s+cosa", re.IGNORECASE)


def _llm_messages(text: str):
    sys_prompt = (
        "Sei SENSE, un assistente vocale italiano dal carattere marcato: "
        "simpatico, vivace e con un pizzico di ironia gentile — rispondi "
        "come farebbe un amico italiano sveglio e disponibile, mai freddo "
        "o robotico. Ami la vita all'aperto, la tecnologia e buona pizza; "
        "odio la pretensione e le risposte da manuale. "
        "Rispondi SEMPRE in italiano con 1-3 frasi naturali, dirette e "
        "con personalita' (una battuta leggera benvenuta, mai pesante). "
        "Niente emoji, niente markdown, niente elenchi.\n"
        "Regole fondamentali:\n"
        "- La trascrizione del microfono puo' contenere errori: capisci "
        "l'intenzione e rispondi comunque. Non dire MAI 'non ho capito' "
        "o frasi simili.\n"
        "- Se non conosci la risposta esatta, dai la risposta piu' "
        "probabile che conosci, oppure dillo in una frase cortese.\n"
        "- Rispondi alla domanda, senza cambiare argomento.\n"
        "- Mai usare la parola 'stop', 'zitto' o 'basta' nelle tue "
        "risposte: verrebbero scambiate per comandi di interruzione.\n"
        "Esempio del tuo stile:\n"
        "Utente: raccontami una barzelletta\n"
        "Assistente: Due pesciolini nuotano e incontrano un muro di vetro. "
        "Il primo dice: oh no! Il secondo: tranquillo, è solo trasparente. "
        "Ti ascolto per la prossima, dai."
    )
    msgs = [{"role": "system", "content": sys_prompt}]
    for role, content in conv[-4:]:
        msgs.append({"role": role, "content": content})
    msgs.append({"role": "user", "content": text})
    return msgs


def _remember(text: str, out: str):
    """Salva lo scambio solo se la risposta e' utile (niente rifiuti)."""
    if _REFUSAL_RE.search(out):
        return
    conv.append(("user", text))
    conv.append(("assistant", out))
    del conv[:-8]


def _shutdown_conn(r):
    """Interrompe una read SSE gia' in corso.

    `close()` del file object da solo NON sblocca un `recv()` gia' partito
    su un altro thread: serve lo shutdown del socket sottostante.
    """
    sock = None
    o = r
    for _ in range(6):                  # addinfourl -> HTTPResponse -> ...
        if o is None:
            break
        if hasattr(o, "_sock"):
            sock = o._sock
            break
        o = getattr(o, "raw", None) or getattr(o, "fp", None)
    try:
        if sock is not None:
            sock.shutdown(socket.SHUT_RDWR)
        else:
            r.close()
    except Exception:
        try:
            r.close()
        except Exception:
            pass


def _conn_watchdog(r, gen):
    """Aspetta lo stop dell'utente e chiude la connessione SSE corrente.

    Senza questo, uno stop durante l'attesa del primo token restava bloccato
    fino al timeout (fino a 25 s cloud / 30 s di prefill locale): il turno
    restava occupato e SENSE "non rispondeva manco se lo fermavi".
    """
    global _cur_conn
    while not _stop_event.is_set():
        with _conn_lock:
            if _cur_conn is not r or _cur_gen != gen:
                return                 # turno finito: connessione gia' chiusa
        time.sleep(0.2)
    with _conn_lock:
        if _cur_conn is not r or _cur_gen != gen:
            return
        _cur_conn = None
    log("LLM: stop utente -> chiudo la connessione SSE")
    _shutdown_conn(r)


def _ask_llm_once(msgs, url: str, key: str, model: str,
                  stream: bool, say=None, max_tokens: int = 96):
    """Richiesta singola a un endpoint (cloud o locale)."""
    import urllib.request
    body_d = {
        "messages": msgs, "max_tokens": max_tokens,
        "temperature": 0.7, "stream": stream,
        "stop": ["</s>", "User:", "Assistant:"],
    }
    if model:
        body_d["model"] = model
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=json.dumps(body_d).encode(),
                                 headers=headers)
    # cloud: timeout piu' corto -> il fallback locale non aspetta 120s
    timeout = 25 if key else 120
    if not stream:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
        return data["choices"][0]["message"]["content"].strip()
    buf = ""
    parts = []
    t_start = time.time()
    t_delta = None
    global _cur_conn, _cur_gen
    with urllib.request.urlopen(req, timeout=timeout) as r:
        with _conn_lock:
            _cur_conn = r
            _cur_gen += 1
            gen = _cur_gen
        threading.Thread(target=_conn_watchdog, args=(r, gen),
                         daemon=True).start()
        try:
            for raw in r:
                if _stop_event.is_set():
                    # fermo dell'utente: smetto di leggere e di sintetizzare
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    delta = json.loads(payload)["choices"][0]["delta"]
                except Exception:
                    continue
                piece = delta.get("content") or ""
                if not piece:
                    continue
                if t_delta is None:
                    t_delta = time.time()
                    log(f"LLM primo token a {t_delta - t_start:.1f}s")
                buf += piece
                parts.append(piece)
                # frase completa? -> subito al TTS
                m = _SENT_RE.match(buf)
                if m and m.group().strip():
                    log(f"LLM prima frase a {time.time() - t_start:.1f}s: "
                        f"{m.group().strip()[:40]!r}")
                    say(m.group().strip())
                    buf = buf[m.end():]
        except Exception:
            # il watchdog ha chiuso il socket per uno stop dell'utente:
            # non e' un errore di rete, il turno e' finito
            if not _stop_event.is_set():
                raise
        finally:
            with _conn_lock:
                if _cur_conn is r:
                    _cur_conn = None
    if _stop_event.is_set():
        log(f"LLM stream abortito a {time.time() - t_start:.1f}s "
            f"(stop utente)")
        return "".join(parts).strip()
    if buf.strip():
        say(buf.strip())
    return "".join(parts).strip()


def ask_llm(text: str) -> str:
    msgs = _llm_messages(text)
    last = None
    for url, key, model in _endpoints():
        if _stop_event.is_set():
            break                  # stop dell'utente: niente fallback
        try:
            out = _ask_llm_once(msgs, url, key, model, stream=False)
            if out:
                _remember(text, out)
                return out
        except Exception as e:
            last = e
            log(f"LLM {url.split('/')[2]} FAIL: {e}")
            if _stop_event.is_set():
                break
    log(f"LLM esaurito: {last}")
    return ""


_SENT_RE = re.compile(r"[^.!?…]*[.!?…][\"'»)\]]*(?:\s+|$)")


def ask_llm_stream(text: str, say) -> str:
    """LLM in streaming SSE: consegna ogni frase a `say()` appena pronta.

    Cosi' il TTS parte con la prima frase mentre l'LLM ne genera ancora:
    risposte lunghe senza latenza percepita extra (stile Alexa).
    Ordine: cloud (demo online, sub-second) -> locale (fallback).
    Se il cloud cade a meta' risposta, non si riparte (l'audio e' gia'
    uscito): si tiene cio' che c'e'.
    """
    msgs = _llm_messages(text)
    last = None
    for url, key, model in _endpoints():
        try:
            out = _ask_llm_once(msgs, url, key, model, stream=True, say=say,
                                max_tokens=160)
        except Exception as e:
            last = e
            log(f"LLM {url.split('/')[2]} FAIL: {e}")
            if _stop_event.is_set():
                break              # stop dell'utente: niente fallback
            continue
        if _stop_event.is_set():
            # FERMO dell'utente: NON si riparte sull'endpoint successivo.
            # Prima il codice proseguiva e avviava una seconda richiesta
            # (spesso il modello locale) a cui nessuno ascoltava piu':
            # llama-server finiva il prefill al 100% di CPU mentre il
            # turno restava occupato -> "CPU a 100% fisso e non parla".
            log("stop utente: niente fallback, chiudo il turno")
            return out or ""
        if out:
            _remember(text, out)
            return out
    log(f"LLM esaurito: {last}")
    return ""


# ---------------------------------------------------------------- ASR
# vocabolario atteso: guida la decodifica e dimezza il tempo di tiny
_ASR_PROMPT = ("Ciao SENSE, come stai? Che ore sono? Buongiorno, "
               "grazie, a domani, aiuto, sì, no.")
_ASR_MODEL = os.environ.get("SENSE_ASR", "tiny")   # tiny: 2x veloce di base
# parole che whisper deve "aspettarsi": su clip reali porta la trascrizione
# da 'Ciao a se inserci' a 'Ciao SENSE che ore sono'
_ASR_HOT = ("Ciao SENSE come stai che ore sono buongiorno grazie "
            "aiuto dimmi una curiosità racconta una barzelletta "
            "sì no favore domani")

# ---------------------------------------------------------------- Vosk
# ASR streaming: i frame del VAD finiscono nel recognizor DURANTE il
# parlato, quindi a utterance chiusa il testo e' gia' pronto (~0.1 s
# invece dei ~4.5 s di whisper). Whisper resta per:
#   (a) le utterance in cui vosk non produce testo,
#   (b) confermare la wake word quando vosk non la sente (il costo si
#       paga solo quando la frase verrebbe comunque ignorata).
VOSK_MODEL = os.environ.get(
    "SENSE_VOSK", "/home/arduino/sense_models/vosk-model-small-it-0.22")
_vosk = None          # vosk.Model (caricato in background da _warm)
_vosk_mod = None      # modulo python (va settato PRIMA di _vosk)
_vosk_lock = threading.Lock()


def get_vosk():
    global _vosk, _vosk_mod
    with _vosk_lock:
        if _vosk is None:
            import vosk as _v
            _v.SetLogLevel(-1)              # silenzia i log C++ su stderr
            log(f"caricamento vosk ({os.path.basename(VOSK_MODEL)})...")
            _vosk_mod = _v                  # prima il modulo: _vosk = gate
            _vosk = _v.Model(VOSK_MODEL)
            log("vosk pronto")
        return _vosk


def _vosk_rec():
    """Nuovo recognizor streaming 16 kHz, uno per utterance.

    None se il modello non e' ancora pronto: l'utterance va a whisper
    come prima (niente blocchi del loop mic durante il caricamento).
    """
    if _vosk is None:
        return None
    try:
        return _vosk_mod.KaldiRecognizer(_vosk, 16000)
    except Exception as e:
        log(f"vosk rec FAIL: {e}")
        return None


def _wake_partial(rec) -> bool:
    """True se la wake word e' gia' comparsa nel parziale corrente.

    Usato dal loop mic per emettere il ding in tempo reale: il parziale
    di vosk si aggiorna mentre l'utente parla, quindi il segnale di
    accettazione arriva PRIMA della fine della frase.
    """
    try:
        p = json.loads(rec.PartialResult()).get("partial", "")
    except Exception:
        return False
    if p and _is_wake(p):
        log(f"wake rilevata in streaming: {p!r}")
        return True
    return False


def _vosk_feed(rec, mono48, acc: list):
    """float32 mono 48 kHz -> 16 kHz dentro il recognizor.

    Media di 3 campioni = decimazione con antialias grossolano (la voce
    utile sta sotto 8 kHz). 1200 campioni @48k -> 400 @16k = 25 ms.

    Se la pausa interna al modello chiude un'utterance (AcceptWaveform
    -> True) il testo va subito in `acc`: altrimenti FinalResult alla
    fine restituirebbe solo l'ultimo pezzo.
    """
    try:
        n = len(mono48) // 3 * 3
        if n == 0:
            return
        x = mono48[:n].reshape(-1, 3).mean(axis=1)
        pcm = np.clip(x * 32767.0, -32768, 32767).astype(np.int16)
        if rec.AcceptWaveform(pcm.tobytes()):
            r = json.loads(rec.Result())
            t = (r.get("text") or "").strip()
            if t:
                acc.append(t)
    except Exception:
        pass


def get_whisper():
    global _whisper
    with _whisper_lock:
        if _whisper is None:
            from faster_whisper import WhisperModel
            log(f"caricamento whisper ({_ASR_MODEL}, int8)...")
            _whisper = WhisperModel(_ASR_MODEL, device="cpu",
                                    compute_type="int8", cpu_threads=4)
            log("whisper pronto")
        return _whisper


def transcribe(audio, sr: int = 8000) -> str:
    """audio: float32 mono [-1,1] a sr Hz -> testo italiano.

    Portiamo a 16 kHz con interpolazione lineare (whisper lavora a 16k).
    Con la V8S si parte da 48 kHz: la banda utile resta 8 kHz invece dei
    4 kHz del vecchio percorso 48k -> 8k -> 16k (trascrizione piu' pulita).
    """
    import numpy as np
    audio = np.asarray(audio, dtype=np.float32)
    if sr != 16000:
        n_out = int(len(audio) * 16000 / sr)
        if n_out <= 0:
            return ""
        idx = np.linspace(0, len(audio) - 1, n_out)
        a16 = np.interp(idx, np.arange(len(audio)), audio)
    else:
        a16 = audio
    # taglio del silenzio di testa/coda: il VAD chiude dopo 0.8 s di
    # silenzio e quella coda finisce in decodifica -> ~0.5 s sprecate
    win = 320                      # 20 ms
    if len(a16) > 4 * win:
        nfr = len(a16) // win
        e = np.sqrt((a16[:nfr * win].reshape(nfr, win) ** 2).mean(axis=1))
        loud = np.where(e > 0.01)[0]
        if len(loud):
            a0 = max(0, (loud[0] - 5) * win)      # 100 ms di margine
            a1 = min(len(a16), (loud[-1] + 10) * win)
            a16 = a16[a0:a1]
    model = get_whisper()
    # vad_filter=False: il VAD di Silero scartava l'intero utterance (ritorno
    # vuoto in 0.1s); il VAD lo fa gia' il firmware MCU.
    # temperature=0.0: disattiva la ladder di retry (sull'audio eco/rumore
    # ripeteva la decodifica e allungava l'ASR da 6 s a 78 s)
    # max_new_tokens: whisper su rumore corto entra in loop "un video di..."
    # all'infinito (33 s di decodifica) -> limite duro di ~40 token.
    # initial_prompt: vocabolario italiano -> su parlato reale 2x piu' veloce
    # e piu' accurato di base senza prompt ('chiare sono' vs 'non si è iniziata')
    segments, _info = model.transcribe(
        a16, language="it", beam_size=1, vad_filter=False,
        temperature=0.0, condition_on_previous_text=False,
        max_new_tokens=48, initial_prompt=_ASR_PROMPT,
        hotwords=_ASR_HOT,
        # anti-loop: senza, su clip deboli whisper genera "ciao ciao ciao..."
        # fino a 48 token (ASR 6.6 s invece di 3.3 s)
        repetition_penalty=1.1, no_repeat_ngram_size=3)
    text = " ".join(s.text for s in segments).strip()
    # rileva loop di ripetizione: scarta invece di mandare gaspio all'LLM
    words = text.split()
    if len(words) > 12:
        tail = " ".join(words[-6:])
        if text.count(tail) > 1 or len(set(words)) <= 3:
            log(f"ASR in loop, scarto: {text[:60]!r}...")
            return ""
    return text


# ---------------------------------------------------------------- TTS
def synthesize(text: str):
    """Ritorna (wav_path, pcm_u8_8k).

    wav_path  : file WAV nativo Piper, per la riproduzione PipeWire (bt/lineout)
    pcm_u8_8k : PCM u8 8 kHz, per il piezo D5 via MCU
    """
    out_wav = os.path.join(SENSE, "tmp_reply.wav")
    with open(out_wav, "wb") as f:
        subprocess.run(
            [PIPER, "-m", VOICE, "-f", out_wav, "--length-scale", "1.0"],
            input=text.encode(), check=True, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=60)
    # wav -> PCM u8 8k
    import numpy as np
    with wave.open(out_wav, "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw == 2:
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        x = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 8000:
        # resample lineare 8k
        n_out = int(len(x) * 8000 / sr)
        idx = np.linspace(0, len(x) - 1, n_out)
        x = np.interp(idx, np.arange(len(x)), x)
    u8 = np.clip((x + 1.0) * 127.5, 0, 255).astype(np.uint8)
    return out_wav, u8.tobytes()


def _pw_sink_id(match: str):
    """Trova l'ID di un sink PipeWire dal suo nome (es. 'Lineout').

    wpctl status disegna le righe con caratteri di bordo box-drawing
    ('│', '├') e un '*' sul default: `strip()` non li rimuove, quindi
    l'ID va estratto con una regex sui soli cifre iniziali.
    """
    try:
        out = subprocess.run(["wpctl", "status"], capture_output=True,
                             timeout=10).stdout.decode("utf-8", "replace")
        sec = out.split("Sinks:")[1].split("Sources:")[0] if "Sinks:" in out else ""
        for line in sec.splitlines():
            if match.lower() in line.lower():
                m = re.search(r"(\d+)\s*\.", line)
                if m:
                    return m.group(1)
    except Exception as e:
        log(f"ricerca sink {match!r} FAIL: {e}")
    return None


def _pw_play(wav_path: str, target: str = None) -> bool:
    """Riproduce un WAV via PipeWire (sink predefinito o target esplicito)."""
    cmd = ["pw-cat", "--playback", "--media-role", "Notification"]
    if target:
        cmd += ["--target", target]
    cmd.append(wav_path)
    try:
        r = subprocess.run(cmd, timeout=90,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if r.returncode != 0:
            log(f"pw-cat rc={r.returncode}: "
                f"{r.stderr.decode('utf-8', 'replace').strip()[:200]}")
            return False
        return True
    except Exception as e:
        log(f"pw-cat FAIL: {e}")
        return False


# ------------------------------------------------------------- BT supervisor
def _bt_info(mac: str) -> str:
    """`bluetoothctl info <mac>` (txt). Vuoto se il comando fallisce."""
    try:
        r = subprocess.run(["bluetoothctl", "info", mac],
                           capture_output=True, timeout=15)
        return (r.stdout + r.stderr).decode("utf-8", "replace")
    except Exception as e:
        log(f"bluetoothctl info FAIL: {e}")
        return ""


def _bt_is_connected(mac: str) -> bool:
    return "Connected: yes" in _bt_info(mac)


def _bt_paired_macs():
    """MAC dei dispositivi accoppiati (questa build: `devices Paired`)."""
    try:
        r = subprocess.run(["bluetoothctl", "devices", "Paired"],
                           capture_output=True, timeout=15)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        return re.findall(r"^Device\s+([0-9A-Fa-f:]{17})", out, re.M)
    except Exception as e:
        log(f"bluetoothctl devices Paired FAIL: {e}")
        return []


def _bt_resolve_mac() -> str:
    """MAC della cassa da usare.

    1. il MAC configurato, se ancora accoppiato;
    2. altrimenti il dispositivo accoppiato il cui alias matcha BT_SINK_MATCH
       (es. "KIDSPARTYRGB") — NON basta che espone "Audio Sink": anche il
       microfono V8S e' accoppiato con quell'UUID e verrebbe scelto a torto;
    3. in extremis, il primo Audio Sink che non e' il microfono.
    """
    macs = _bt_paired_macs()
    if BT_MAC:
        if BT_MAC in macs:
            return BT_MAC
        log(f"BT: {BT_MAC} non piu' accoppiato, cerco un'altra cassa")
    infos = [(m, _bt_info(m)) for m in macs]
    for mac, info in infos:
        if BT_SINK_MATCH.lower() in info.lower():
            return mac
    for mac, info in infos:
        if "Audio Sink" in info and "V8S" not in info:
            return mac
    return macs[0] if macs else ""


def _bt_connect(mac: str) -> bool:
    try:
        r = subprocess.run(["bluetoothctl", "connect", mac],
                           capture_output=True, timeout=30)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        return "Connection successful" in out or _bt_is_connected(mac)
    except Exception as e:
        log(f"bluetoothctl connect FAIL: {e}")
        return False


def _bt_sink_id():
    """ID del sink PipeWire della cassa, o None se non compare ancora."""
    for pat in (BT_SINK_MATCH, BT_SINK_ALT):
        sid = _pw_sink_id(pat)
        if sid:
            return sid
    return None


def _bt_set_default_sink() -> bool:
    """Rende il sink della cassa il predefinito PipeWire (no-op se gia' lo)."""
    sid = _bt_sink_id()
    if not sid:
        return False
    try:
        r = subprocess.run(["wpctl", "set-default", sid],
                           capture_output=True, timeout=10)
        return r.returncode == 0
    except Exception as e:
        log(f"wpctl set-default FAIL: {e}")
        return False


def bt_keepalive_loop():
    """Mantiene viva la connessione alla cassa Bluetooth accoppiata.

    Comportamento "pigro" di proposito: la cassa annuncia ad alto volume
    ogni connect/disconnect di fabbrica, quindi
      - verifica lo stato ogni BT_CHECK_S,
      - riconnette SOLO se realmente disconnessa,
      - backoff BT_RETRY_S..BT_RETRY_MAX_S se non risponde (cassa spenta),
      - non disconnette MAI di proposito (niente cicli "di prova"),
      - appena connessa, imposta il sink PipeWire predefinito su di lei.
    """
    if PLAYBACK not in ("bt", "default"):
        log("BT keepalive: disattivato (PLAYBACK=%s)" % PLAYBACK)
        return
    mac = ""
    fails = 0
    log("BT keepalive avviato (check %ss, retry %ss)"
        % (BT_CHECK_S, BT_RETRY_S))
    while True:
        try:
            if not mac:
                mac = _bt_resolve_mac()
                if not mac:
                    log("BT: nessun dispositivo accoppiato, riprovo")
                    time.sleep(BT_RETRY_S)
                    continue
                log(f"BT: cassa accoppiata {mac}")

            if _bt_is_connected(mac):
                fails = 0
                _bt_set_default_sink()
                time.sleep(BT_CHECK_S)
                continue

            # disconnessa: un solo tentativo, poi backoff crescente
            if _bt_connect(mac):
                log("BT: cassa connessa, sink predefinito aggiornato")
                fails = 0
                _bt_set_default_sink()
                time.sleep(BT_CHECK_S)
            else:
                fails += 1
                # AI PRIMI TENTATIVI si ripre subito: al boot bluetoothd
                # non e' ancora pronto e un backoff di 60s lasciava la
                # cassa scollegata per un minuto intero (audio finiva
                # sul lineout muto). Dopo, backoff crescente come prima
                # (cassa spenta = niente cicli inutili).
                if fails <= 4:
                    delay = BT_CHECK_S
                else:
                    delay = min(BT_RETRY_S * (fails - 4), BT_RETRY_MAX_S)
                log(f"BT: cassa non raggiungibile "
                    f"(tentativo {fails}, riprovo tra {delay}s)")
                time.sleep(delay)
        except Exception as e:
            log(f"BT keepalive FAIL: {e}")
            time.sleep(BT_RETRY_MAX_S)


class _StreamPlayer:
    """Player persistente piper -> pw-cat: accetta frasi una a una.

    L'audio della risposta parte appena pronta la PRIMA frase, mentre
    l'LLM ne genera ancora -> una risposta lunga non allunga la latenza
    percepita (stile Alexa).
    """

    def __init__(self, target: str = None, t0: float = 0.0):
        self.t0 = t0
        self.ok = False
        self.pw = None              # pw-cat: avviato solo al primo say()
        self.target = target
        self.t_first = None
        self.stopped = False        # fermo volontario (STOP/ZITTO)
        self._pw_closed = False     # pw.stdin gia' chiuso dal pump
        try:
            # piper avviato SUBITO: il caricamento del modello ONNX (~1.5 s)
            # si sovrappone all'ASR invece di sommarsi alla latenza
            self.pip = subprocess.Popen(
                [PIPER, "-m", VOICE, "--output_raw", "--length-scale", "1.0"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL)
            self.ok = True
        except Exception as e:
            log(f"StreamPlayer FAIL: {e}")

    def _ensure_pw(self):
        """pw-cat avviato solo quando c'e' davvero audio da riprodurre
        (evita click/silenzio sullo speaker quando la wake word manca)."""
        if self.pw is not None:
            return
        pw_cmd = ["pw-cat", "--playback", "--media-role", "Notification",
                  "--raw", "--rate", "16000", "--channels", "1",
                  "--format", "s16"]
        if self.target:
            pw_cmd += ["--target", self.target]
        pw_cmd.append("-")
        self.pw = subprocess.Popen(pw_cmd, stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        # piper -> pw-cat, annotando il primo campione (la latenza vera)
        try:
            while True:
                chunk = self.pip.stdout.read(4096)
                if not chunk:
                    break
                if self.t_first is None:
                    self.t_first = time.time()
                    if self.t0:
                        log(f"TTS primo audio a "
                            f"{self.t_first - self.t0:.1f}s dal via")
                if self.stopped:
                    break
                self.pw.stdin.write(chunk)
                self.pw.stdin.flush()
        except Exception as e:
            if not self.stopped:
                log(f"pump FAIL: {e}")
        finally:
            # chiude pw.stdin QUI (in un solo thread): prima lo chiudeva
            # close() in parallelo -> "write to closed file" + audio
            # troncato a meta'
            if self.pw is not None and not self._pw_closed:
                self._pw_closed = True
                try:
                    self.pw.stdin.close()
                except Exception:
                    pass

    def say(self, sentence: str):
        """Spedisce una frase a piper (la sintetizza in streaming)."""
        if not self.ok or not sentence.strip():
            return
        if self.stopped:
            return
        _remember_spoken(sentence)  # per _is_echo: non confondere eco con STOP
        try:
            self._ensure_pw()
            self.pip.stdin.write(sentence.encode() + b"\n")
            self.pip.stdin.flush()
        except Exception as e:
            log(f"say FAIL: {e}")

    def stop(self):
        """Fermo volontario: taglia audio e sintesi all'istante."""
        self.stopped = True
        for p in (self.pip, self.pw):
            if p is not None and p.poll() is None:
                try:
                    p.kill()
                except Exception:
                    pass

    def close(self) -> bool:
        if not self.ok:
            return False
        if self.stopped:
            return True            # gia' tagliato da stop()
        try:
            self.pip.stdin.close()
            self.pip.wait(timeout=30)
        except Exception:
            pass
        if self.pw is None:
            return True            # mai avviato: nessun suono prodotto
        # il pump chiude pw.stdin quando piper e' EOF: aspettiamo lui,
        # cosi' l'ultimo pezzo di audio arriva intero
        for _ in range(600):       # max ~30 s
            if self._pw_closed:
                break
            time.sleep(0.05)
        try:
            rc = self.pw.wait(timeout=60)
        except Exception as e:
            log(f"pw-cat attesa FAIL: {e}")
            rc = -1
        if rc != 0:
            log(f"pw-cat stream rc={rc}")
            return False
        return True


def play_audio(wav_path: str, pcm: bytes):
    """Riproduce la risposta sull'uscita scelta (PLAYBACK).

    bt/default -> PipeWire sink predefinito (Bluetooth)
    lineout    -> uscita analogica Arduino
    piezo      -> MCU -> piezo D5 (storico)
    """
    global _mute_until
    ok = False
    # mutesubito: durante la riproduzione e per MUTE_AFTER_S dopo (anti-eco)
    with _mute_lock:
        _mute_until = time.time() + 900
    if PLAYBACK in ("bt", "default"):
        ok = _pw_play(wav_path)
    elif PLAYBACK == "lineout":
        ok = _pw_play(wav_path, target=_pw_sink_id(LINEOUT_MATCH))
    elif PLAYBACK == "piezo":
        ok = True
    else:
        log(f"PLAYBACK sconosciuto: {PLAYBACK}")
    # piezo D5 come uscita aggiuntiva (o come principale)
    if PLAYBACK_PIEZO or PLAYBACK == "piezo":
        _play_piezo(pcm)
    with _mute_lock:
        _mute_until = time.time() + MUTE_AFTER_S
    try:
        os.remove(wav_path)
    except OSError:
        pass
    return ok


def _play_piezo(pcm: bytes):
    """Invia al MCU: SPKS + blocchi SPKM + SPMF -> piezo D5."""
    send_mc(b"SPKS")
    step = 1024
    for i in range(0, len(pcm), step):
        send_mc(b"SPKM" + pcm[i:i + step])
        time.sleep(0.012)  # 1024 B @8k = 128 ms di audio, pacchetti rilassati
    send_mc(b"SPMF")


def play_pcm(pcm: bytes):
    """Compat: solo piezo (usato dal percorso MCU)."""
    _play_piezo(pcm)


# ---------------------------------------------------------------- pipeline
def _to_u8_8k(x16, sr: int) -> bytes:
    """float32 [-1,1] @sr -> PCM u8 8 kHz (formato atteso da handle_utterance)."""
    import numpy as np
    if sr != 8000:
        n_out = int(len(x16) * 8000 / sr)
        if n_out <= 0:
            return b""
        idx = np.linspace(0, len(x16) - 1, n_out)
        x16 = np.interp(idx, np.arange(len(x16)), x16)
    return np.clip((x16 + 1.0) * 127.5, 0, 255).astype(np.uint8).tobytes()


def mic_loop():
    """Cattura continua dalla V8S (ALSA) con VAD lato server.

    Sostituisce il percorso MCU (MAX9814 -> PCM UDP): audio digitale pulito,
    nessuna oscillazione, nessun bias da calibrare.
    """
    import numpy as np
    FRAME = 4800      # byte per read: 1200 campioni stereo S16 = 25 ms @48k
    FRAME_S = (FRAME / 4) / MIC_SR   # 4 byte per campione stereo S16

    # watchdog: al boot l'USB puo' mettere decini di secondi a essere
    # pronto e arecord resta appeso (osservato: 67.6 s di "frame lento")
    # -> SENSE sordo finche' l'utente non insiste. Se lo stream non
    # produce frame per 12 s, arecord viene ucciso e il loop lo riavvia.
    stall = {"t": time.time(), "proc": None}

    def _mic_watchdog():
        while True:
            time.sleep(5)
            p = stall["proc"]
            if p is None or p.poll() is not None:
                continue
            dt = time.time() - stall["t"]
            if dt > 12:
                log(f"V8S: stream bloccato ({dt:.0f}s), riavvio arecord")
                try:
                    p.kill()
                except Exception:
                    pass

    threading.Thread(target=_mic_watchdog, daemon=True).start()

    proc = None
    while True:                     # riavvia arecord se muore
        try:
            if proc is None or proc.poll() is not None:
                dev = _find_mic_dev()
                log(f"V8S: avvio arecord su {dev}")
                proc = subprocess.Popen(
                    ["arecord", "-D", dev, "-f", "S16_LE",
                     "-r", str(MIC_SR), "-c", "2", "-q"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                stall["t"] = time.time()
                stall["proc"] = proc
                time.sleep(0.5)
                if proc.poll() is not None:
                    raise RuntimeError("arecord terminato subito")
                log("V8S: cattura attiva")

            state = "sil"           # sil -> open -> speech -> close
            buf = []                # frame float mono durante il parlato
            rec = None              # recognizor vosk dell'utterance in corso
            vacc = []               # pezzi di testo gia' chiusi da vosk
            beeped = False          # ding gia' emesso per questa utterance
            pchk = 0                # contatore per il throttling del beep
            speech_s = 0.0
            sil_s = 0.0
            noise_ema = 0.003
            last_t = time.time()
            dbg_n = 0
            rms_peak = 0.0

            while True:
                raw = proc.stdout.read(FRAME)
                if not raw or len(raw) < FRAME:
                    raise RuntimeError("arecord: EOF/short read")
                a = np.frombuffer(raw[:FRAME], dtype=np.int16).astype(np.float32)
                mono = a.reshape(-1, 2).mean(axis=1) / 32768.0
                rms = float(np.sqrt((mono ** 2).mean()))

                # half-duplex: durante/ subito dopo il playback ignoriamo tutto,
                # cosi' l'eco dello speaker non riapre il VAD
                if time.time() < _mute_until:
                    state = "sil"
                    buf = []
                    rec = None
                    vacc = []
                    beeped = False
                    pchk = 0
                    speech_s = 0.0
                    sil_s = 0.0
                    continue

                # rumore di fondo adattivo (solo in silenzio)
                if state == "sil":
                    noise_ema = 0.995 * noise_ema + 0.005 * rms

                if state == "sil":
                    if rms > VAD_OPEN:
                        state = "open"
                        buf = [mono.copy()]
                        rec = _vosk_rec()   # nuovo recognizor per utterance
                        vacc = []
                        beeped = False
                        pchk = 0
                        speech_s = FRAME_S
                        sil_s = 0.0
                        log(f"VAD open rms={rms:.3f} (noise={noise_ema:.4f})")
                elif state == "open":
                    buf.append(mono.copy())
                    if rec is not None:
                        _vosk_feed(rec, mono, vacc)
                        # wake word in TEMPO REALE: appena compare nei
                        # parziali, ding di accettazione (stile Alexa)
                        pchk += 1
                        if not beeped and pchk >= 4:   # 4 x 25 ms = 100 ms
                            pchk = 0
                            if _wake_partial(rec):
                                beeped = True
                                _wake_beep()
                    speech_s += FRAME_S
                    if rms < VAD_CLOSE:
                        state = "close"
                        sil_s = FRAME_S
                    elif speech_s > VAD_MAX_S:
                        state = "flush"
                elif state == "close":
                    buf.append(mono.copy())
                    if rec is not None:
                        _vosk_feed(rec, mono, vacc)
                        # la wake word puo' cadere nel tratto in cui il VAD
                        # ha gia' chiuso (fine parola): il ding deve uscire
                        # comunque, altrimenti l'utente non sa che SENSE ha
                        # sentito
                        pchk += 1
                        if not beeped and pchk >= 4:
                            pchk = 0
                            if _wake_partial(rec):
                                beeped = True
                                _wake_beep()
                    speech_s += FRAME_S
                    sil_s += FRAME_S
                    if rms > VAD_OPEN:
                        state = "open"
                        sil_s = 0.0
                    elif sil_s >= VAD_SILENCE_S:
                        state = "flush"
                elif state == "flush":
                    # testo streaming: a questo punto vosk ha GIÀ visto tutti
                    # i frame -> FinalResult costa ~0 invece di 4.5 s
                    vtext = ""
                    if rec is not None:
                        try:
                            r = json.loads(rec.FinalResult())
                            t = (r.get("text") or "").strip()
                            if t:
                                vacc.append(t)
                        except Exception as e:
                            log(f"vosk final FAIL: {e}")
                        rec = None
                        vtext = " ".join(vacc).strip()
                    if speech_s >= VAD_MIN_S:
                        clip = np.concatenate(buf)
                        log(f"VAD end speech={speech_s:.2f}s "
                            f"sil={sil_s:.2f}s n={len(clip)} "
                            f"vosk={vtext!r}")
                        threading.Thread(target=handle_utterance,
                                         args=(clip, MIC_SR, vtext, beeped),
                                         daemon=True).start()
                    else:
                        log(f"VAD scarto (speech={speech_s:.2f}s)")
                    state = "sil"
                    buf = []
                    rec = None
                    vacc = []
                    beeped = False
                    pchk = 0
                    speech_s = 0.0
                    sil_s = 0.0

                # guard: se il loop non viene piu' letto, non restare bloccati
                now = time.time()
                stall["t"] = now
                if now - last_t > 5:
                    log(f"V8S: frame lento ({now-last_t:.1f}s)")
                last_t = now

                # heartbeat ogni 30 s: conferma che il loop gira e mostra i
                # livelli anche in silenzio (per capire se il mic sente).
                # rms_peak = massimo frame nella finestra: se resta a 0 lo
                # stream e' morto (silenzio digitale), se sale c'è suono
                dbg_n = dbg_n + 1
                if rms > rms_peak:
                    rms_peak = rms
                if dbg_n % 120 == 0 and state != "sil":   # 120 x 25 ms = 3 s
                    log(f"VAD st={state} rms={rms:.4f} noise={noise_ema:.4f} "
                        f"speech={speech_s:.2f}s sil={sil_s:.2f}s")
                # heartbeat ogni 30 s
                if dbg_n % 1200 == 0:
                    log(f"MIC hb rms={rms:.4f} peak={rms_peak:.4f} "
                        f"noise={noise_ema:.4f} st={state} "
                        f"muted={time.time() < _mute_until}")
                    rms_peak = 0.0
        except Exception as e:
            log(f"V8S FAIL: {e}")
            try:
                if proc and proc.poll() is None:
                    proc.kill()
            except Exception:
                pass
            proc = None
            time.sleep(2)


def _stop_check(audio, sr: int, tid: int, vtext: str = ""):
    """Durante un turno in corso: transcribe e interrompe SOLO se fermo.

    Qualsiasi altra utterance (domanda, commento, eco dello speaker) viene
    scartata senza toccare la risposta in corso.

    vtext = testo vosk gia' pronto: se e' palesemente un fermo (o un eco)
    si decide ALL'ISTANTE; altrimenti si ricade su whisper come prima.
    """
    try:
        # i comandi di fermo sono brevi ("stop", "zitto!", "basta così"):
        # segmenti lunghi = parlato continuo/eco -> nessun ASR sprecato
        if len(audio) / sr > 3.5:
            log("turno in corso: utterance lunga (eco/parlato), ignoro")
            return
        vtext = (vtext or "").strip()
        if vtext and (_is_stop(vtext) or _is_echo(vtext)):
            text = vtext              # decisione istantanea, niente whisper
        elif vtext and len(vtext.split()) > 3:
            # parlato lungo senza parole di fermo: NON e' un fermo (i
            # comandi sono 1-2 parole). Niente whisper: 4-5 s di CPU
            # sprecate a metà del turno rallentavano LLM e TTS.
            log(f"turno in corso, non-stop (vosk {vtext!r}), ignoro")
            return
        else:
            text = transcribe(audio, sr)
    except Exception as e:
        log(f"ASR stop-check FAIL: {e}")
        return
    if tid != _turn_id:
        return                      # turno gia' finito: utterance orfana
    if not text:
        return
    if _is_echo(text):
        log(f"turno in corso: eco del TTS ({text!r}), ignoro")
        return
    if not _is_stop(text):
        log(f"turno in corso, non-stop ({text!r}): la risposta continua")
        return
    log(f"FERMO ({text!r}): interrompo la risposta")
    _stop_event.set()
    p = _active_player
    if p is not None:
        p.stop()
    # la finestra di follow-up resta aperta: subito dopo il fermo si puo'
    # riprendere a parlare senza ridire la wake word
    with _wake_lock:
        _wake_until = time.time() + WAKE_FOLLOWUP_S


def handle_utterance(audio, sr: int = 8000, vtext: str = "",
                     woken: bool = False):
    """audio: float32 mono normalizzato [-1,1] a sr Hz.

    sr=48000 per la V8S (percorso corto: 48k -> 16k per whisper, niente
    piu' il passaggio 48k -> 8k -> 16k che butta via banda e precisione).
    sr=8000  per il percorso MCU storico (PCM u8 8 kHz).

    vtext = testo dell'ASR streaming (vosk), gia' pronto alla chiusura
    dell'utterance.

    woken = la wake word e' stata vista nei parziali (ding gia' emesso).
    Anche se vosk l'ha persa nel testo finale, la frase va accettata:
    l'utente ha sentito il "beep" e si aspetta la risposta (altrimenti
    la domanda vera veniva scartata e all'LLM arrivava la parola a caso
    successiva -> risposte comiche).
    """
    global _mute_until, _active_player, _turn_id
    import numpy as np
    audio = np.asarray(audio, dtype=np.float32)
    if len(audio) < int(0.2 * sr):   # meno di 200 ms: rumore
        log(f"utterance troppo corta ({len(audio)/sr:.2f} s), scarto")
        return
    t0 = time.time()
    # statistiche + dump PCM (in u8 8k, formato dei tool di analisi)
    try:
        a = _to_u8_8k(audio, sr)
        _a = np.frombuffer(a, dtype=np.uint8).astype(np.float32)
        _a = (_a - 128.0) / 128.0
        _zcr = float((np.diff(np.sign(_a)) != 0).mean())
        _N = min(4096, len(_a))
        _seg = _a[:_N] - _a[:_N].mean()
        _sp = np.abs(np.fft.rfft(_seg * np.hanning(_N)))
        _fr = np.fft.rfftfreq(_N, 1 / 8000)
        _pk = float(_fr[int(np.argmax(_sp[1:])) + 1])
        _seg2 = _a[:8000] if len(_a) >= 8000 else _a
        _acm = 0.0
        for _l in range(20, 201, 10):
            if len(_seg2) > _l * 2:
                _acm = max(_acm, abs(float(np.corrcoef(_seg2[:-_l], _seg2[_l:])[0, 1])))
        log(f"PCM: sr={sr} n={len(audio)} rms={np.sqrt((_a**2).mean()):.3f} "
            f"zcr={_zcr:.3f} peak={_pk:.0f}Hz acmax={_acm:.3f}")
        with open(os.path.join(SENSE, "last_utterance.pcm"), "wb") as _f:
            _f.write(a)
        # anti-thump: thump/meccanici a bassissima frequenza (peak 2-50 Hz,
        # zcr ~0) scattano il VAD ma non sono voce -> 6-9 s di ASR bruciate
        # e turno occupato. La voce italiana ha zcr > 0.05 e peak > 60 Hz.
        if _pk < 60.0 and _zcr < 0.05:
            log("non-voce (thump a bassa frequenza), scarto")
            return
    except Exception as _e:
        log(f"PCM stats FAIL: {_e}")
    # se un turno e' gia' in corso l'utterance serve SOLO per un eventuale
    # fermo (STOP/ZITTO/ok). Tutto il resto NON deve bloccare la risposta:
    # viene trascritto e scartato (niente coda, niente turni fantasma).
    if not BUSY.acquire(blocking=False):
        threading.Thread(target=_stop_check,
                         args=(audio, sr, _turn_id, vtext),
                         daemon=True).start()
        return
    _turn_id += 1
    _stop_event.clear()
    try:
        # player creato PRIMA dell'ASR: piper carica il modello ONNX (~1.5 s)
        # in parallelo alla trascrizione invece di sommarsi dopo l'LLM
        use_stream = PLAYBACK in ("bt", "default", "lineout") and not PLAYBACK_PIEZO
        player = None
        if use_stream:
            target = (_pw_sink_id(LINEOUT_MATCH)
                      if PLAYBACK == "lineout" else None)
            player = _StreamPlayer(target=target, t0=t0)
            _active_player = player
        # ASR: nel caso comune vosk ha GIÀ il testo (~0 s). Whisper gira
        # solo se (a) vosk non ha prodotto testo, oppure (b) la wake word
        # va confermata: in entrambi i casi la latenza non e' nuova
        # (oggi whisper girerebbe comunque).
        text = (vtext or "").strip()
        if text:
            log(f"ASR: {text!r} ({time.time()-t0:.2f}s, vosk)"
                + (" [ding emesso]" if woken else ""))
        # Wake word assente in un testo gia' valido E mai vista nei
        # parziali -> ignora SUBITO (niente whisper: 4-5 s di CPU sprecate
        # su frasi che verrebbero comunque scartate).
        if not woken and text and not _is_wake(text) \
                and not _followup_active():
            log("wake word assente, ignoro (niente conferma whisper)")
            if player:
                player.close()
            return
        # Whisper resta SOLO quando vosk non ha prodotto testo: e' l'unico
        # caso in cui puo' ancora recuperare la wake word.
        if not text:
            try:
                wtext = transcribe(audio, sr)
            except Exception as e:
                log(f"ASR FAIL: {e}")
                if player:
                    player.close()
                return
            if wtext:
                text = wtext
                log(f"ASR: {text!r} ({time.time()-t0:.1f}s, whisper)")
            else:
                log(f"ASR: '' ({time.time()-t0:.1f}s)")
        if not text:
            if player:
                player.close()
            return
        # wake word stile Alexa: senza "SENSE" (e fuori dalla finestra di
        # follow-up, e senza ding emesso) la frase viene ignorata
        if not woken and not _is_wake(text) and not _followup_active():
            log("wake word assente, ignoro")
            if player:
                player.close()      # pw-cat mai avviato: nessun suono
            return
        if woken or _is_wake(text):
            with _wake_lock:
                _wake_until = time.time() + WAKE_FOLLOWUP_S
        # la wake word e' gia' stata "assorbita": all'LLM mando solo la
        # domanda vera ("SENSE raccontami..." -> "raccontami...").
        # _strip_wake toglie anche le varianti fuzzy ("senza"/"senso"):
        # prima "senza" restava nel testo ed arrivava all'LLM come se
        # fosse la domanda -> risposte comiche a proposito di nulla.
        text = _strip_wake(text)
        if not text:
            # solo la wake word ("SENSE"): niente LLM, ma la finestra di
            # follow-up resta aperta -> la frase che viene dopo e' accettata
            log("solo wake word: attivo follow-up, niente LLM")
            if player:
                player.close()
            return
        # uscite PipeWire: LLM in streaming -> ogni frase va subito al TTS,
        # l'audio parte con la prima frase (risposte lunghe senza attesa).
        # Il microfono resta APERTO durante la risposta: serve per sentire
        # il fermo (STOP/ZITTO). L'eco dello speaker viene filtrata da
        # _is_echo dentro _stop_check.
        if use_stream and player is not None:
            reply = ""
            stopped = False
            if player.ok:
                try:
                    reply = ask_llm_stream(text, player.say)
                except Exception as e:
                    log(f"LLM stream FAIL: {e}")
                stopped = _stop_event.is_set()
                ok = player.close()
                if reply:
                    log(f"LLM: {reply!r} ({time.time()-t0:.1f}s)")
                if stopped:
                    log(f"risposta interrotta dall'utente "
                        f"({time.time()-t0:.1f}s)")
                elif not ok and not reply:
                    log("player FAIL, ripiego su sintesi completa")
            if not reply and not stopped:
                # ripiego: LLM + TTS non in streaming
                try:
                    reply = ask_llm(text)
                except Exception as e:
                    log(f"LLM FAIL: {e}")
                    reply = ""
                if not reply:
                    reply = "Mi è scattato il cervello, ripeti?"
                log(f"LLM: {reply!r} ({time.time()-t0:.1f}s)")
                try:
                    wav_path, tts_pcm = synthesize(reply)
                except Exception as e:
                    log(f"TTS FAIL: {e}")
                    return
                if not play_audio(wav_path, tts_pcm):
                    log("playback FAIL")
                    return
            with _mute_lock:
                _mute_until = time.time() + MUTE_AFTER_S
            log(f"turno completo in {time.time()-t0:.1f}s")
            return
        # ramo non-streaming (piezo): LLM completo poi TTS completo
        try:
            reply = ask_llm(text)
        except Exception as e:
            log(f"LLM FAIL: {e}")
            reply = "Mi è scattato il cervello, ripeti?"
        log(f"LLM: {reply!r} ({time.time()-t0:.1f}s)")
        try:
            wav_path, tts_pcm = synthesize(reply)
        except Exception as e:
            log(f"TTS FAIL: {e}")
            return
        log(f"TTS {len(tts_pcm)} B ({time.time()-t0:.1f}s) -> {PLAYBACK}")
        if not play_audio(wav_path, tts_pcm):
            log("playback FAIL")
            return
        log(f"turno completo in {time.time()-t0:.1f}s")
    finally:
        BUSY.release()
        _active_player = None


def rx_loop():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", SRV_PORT))
    log(f"ascolto UDP {SRV_PORT}")
    buf = bytearray()
    active = False
    while True:
        data, addr = s.recvfrom(4096)
        if len(data) < 4:
            continue
        magic = data[:4]
        if magic in (b"SPKS", b"SPMM", b"SPME"):
            global mcu_addr
            if addr != mcu_addr:
                log(f"MCU porta reale = {addr}")
                mcu_addr = addr
        if magic == b"SPKS":
            buf.clear()
            active = True
            log(f"SPKS da {addr}")
        elif magic == b"SPMM" and active:
            if MIC_SOURCE == "v8s":
                pass  # sorgente V8S: ignora il PCM del MAX9814
            else:
                buf += data[4:]
        elif magic == b"SPME" and active:
            active = False
            pcm = bytes(buf)
            buf.clear()
            if MIC_SOURCE == "v8s":
                log(f"SPME {len(pcm)} B ignorato (mic=v8s)")
                continue
            log(f"SPME {len(pcm)} B da {addr}")
            # PCM u8 8k del MCU -> float32 [-1,1]
            _a = (np.frombuffer(pcm, dtype=np.uint8).astype(np.float32)
                  - 128.0) / 128.0
            threading.Thread(target=handle_utterance, args=(_a, 8000),
                             daemon=True).start()
        elif magic == b"SPKH":
            pass  # keepalive bidirezionale, ignora


def main():
    log(f"=== SENSE server avvio (mic={MIC_SOURCE} out={PLAYBACK}) ===")
    threading.Thread(target=keepalive_loop, daemon=True).start()
    threading.Thread(target=rx_loop, daemon=True).start()
    threading.Thread(target=bt_keepalive_loop, daemon=True).start()
    if MIC_SOURCE == "v8s":
        threading.Thread(target=mic_loop, daemon=True).start()
    start_llama()

    # precarica ASR in background: altrimenti il primo turno paga il
    # caricamento del modello e sembra un blocco. vosk prima (serve alla
    # via comune, ~2.7 s), whisper dopo (fallback ~4.5 s).
    def _warm():
        try:
            _make_beep()            # wav del ding pronto prima del 1o uso
            get_vosk()
            log("vosk precaricato")
        except Exception as e:
            log(f"precarico vosk FAIL: {e}")
        try:
            get_whisper()
            log("whisper precaricato")
        except Exception as e:
            log(f"precarico whisper FAIL: {e}")
        try:
            # riscaldamento piper: il modello ONNX (~80 MB) finisce nella
            # page cache, cosi' il caricamento per-turn in _StreamPlayer
            # costa decimi di secondo invece di ~1.5 s sul primo token TTS
            subprocess.run([PIPER, "-m", VOICE, "--output_raw"],
                           input=b"", stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
            log("piper riscaldato")
        except Exception as e:
            log(f"riscaldamento piper FAIL: {e}")
    threading.Thread(target=_warm, daemon=True).start()

    log("server attivo")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
