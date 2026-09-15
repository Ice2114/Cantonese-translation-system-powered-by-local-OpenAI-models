# -*- coding: utf-8 -*-
"""
server.py — Local Whisper (faster-whisper / CTranslate2) Speech Translation Server

Uses faster-whisper with CTranslate2 int8 on GPU for fast inference.
The built-in Silero VAD is DISABLED (segfaults on CTranslate2 4.5.0);
a lightweight energy-based VAD replaces it to skip silent chunks.
Serves index.html directly on HTTP to avoid browser file:// security errors.
"""

import os
import sys
import time
import platform
import tempfile
import traceback

# Prevent OpenMP runtime conflict crashes on Windows
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import numpy as np
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from faster_whisper import WhisperModel
import uvicorn

app = FastAPI(title="Whisper Translation Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Configuration ----------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATHS = [
    os.path.join(BASE_DIR, "model"),                     # local model folder
    r"I:\WhisperTranslator\model",                       # user-specified fallback
]

# Common Whisper hallucination patterns (from silence/noise)
_HALLUCINATIONS = [
    "subtitles brought to you by",
    "thank you for watching",
    "please subscribe",
    "like and subscribe",
    "thanks for watching",
    "i hope you enjoyed",
    "thank you. thank you.",
    "you.",
    "bye.",
    "[music]",
    "[applause]",
    "aming",
    "figaro cuisine",
]


def find_model() -> str:
    for p in MODEL_PATHS:
        if os.path.isfile(os.path.join(p, "model.bin")):
            return p
    print("ERROR: model.bin not found in:")
    for p in MODEL_PATHS:
        print(f"  {p}")
    sys.exit(1)


# --- GPU detection & model loading -----------------------------------------
def load_model():
    model_path = find_model()
    gpu_name = "CPU"
    have_gpu = False

    try:
        import torch
        if torch.cuda.is_available():
            have_gpu = True
            gpu_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    if have_gpu:
        print(f"  GPU detected: {gpu_name}")
        for ct in ("int8", "float16", "int8_float16"):
            try:
                model = WhisperModel(model_path, device="cuda", compute_type=ct)
                print(f"  Loaded on GPU ({gpu_name}) — {ct}")
                return model, gpu_name
            except Exception as e:
                print(f"  GPU load with {ct} failed ({e}), trying next...")

    # CPU fallback
    import multiprocessing
    cpu_threads = min(multiprocessing.cpu_count(), 8)
    print(f"  Using CPU (int8, {cpu_threads} threads)")
    model = WhisperModel(
        model_path, device="cpu", compute_type="int8", cpu_threads=cpu_threads,
    )
    return model, f"CPU ({cpu_threads} threads)"


# --- Audio decoding (PyAV) --------------------------------------------------
def decode_audio(file_path: str) -> np.ndarray:
    import av
    container = av.open(file_path)
    audio_stream = next(s for s in container.streams if s.type == "audio")

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    frames = []
    for frame in container.decode(audio_stream):
        try:
            resampled = resampler.resample(frame)
            if isinstance(resampled, list):
                frames.extend(resampled)
            else:
                frames.append(resampled)
        except Exception:
            frames.append(frame)

    try:
        resampled = resampler.flush()
        if resampled:
            if isinstance(resampled, list):
                frames.extend(resampled)
            else:
                frames.append(resampled)
    except AttributeError:
        pass

    container.close()

    if not frames:
        return np.zeros(16000, dtype=np.float32)

    audio = np.concatenate([f.to_ndarray().reshape(-1) for f in frames])
    audio = audio.astype(np.float32) / 32768.0
    return audio


# --- Energy-based VAD -------------------------------------------------------
def has_speech(audio: np.ndarray, threshold: float = 0.005) -> bool:
    if len(audio) == 0:
        return False
    rms = float(np.sqrt(np.mean(audio ** 2)))
    return rms > threshold


def filter_hallucination(text: str) -> str:
    low = text.lower().strip()
    if not low:
        return ""
    for pattern in _HALLUCINATIONS:
        if pattern in low:
            return ""
    if len(low) < 5 and low.count(low[:2]) >= 2:
        return ""
    return text.strip()


# --- Startup ----------------------------------------------------------------
print("=" * 60)
print("  Local Whisper Speech Translation Server")
print(f"  Python {platform.python_version()}")
print(f"  faster-whisper + CTranslate2 (VAD disabled, energy-based)")
print("=" * 60)

try:
    model, device_name = load_model()
    print(f"  Device: {device_name}")
    print(f"  Ready: http://127.0.0.1:5000")
    print("=" * 60)
except Exception as e:
    print(f"  FATAL: {e}")
    traceback.print_exc()
    sys.exit(1)


# --- Routes -----------------------------------------------------------------

@app.get("/")
async def get_index():
    """Serve index.html directly to eliminate file:// CORS security errors."""
    index_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"error": "index.html not found in server directory"}


@app.get("/health")
async def health():
    return {"status": "ok", "device": device_name}


@app.post("/translate")
async def translate_audio(
    file: UploadFile = File(...),
    prompt: str = Form(
        "Hong Kong Cantonese speech with English terms like "
        "project, meeting, schedule, CEO, app."
    ),
):
    t_start = time.time()
    suffix = os.path.splitext(file.filename or "speech.webm")[1] or ".webm"
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(tmp_fd, "wb") as f:
            f.write(await file.read())

        try:
            audio = decode_audio(tmp_path)
        except Exception as e:
            traceback.print_exc()
            return {"text": "", "error": f"Audio decode failed: {e}"}

        if not has_speech(audio):
            return {"text": "", "language": "silence", "time": f"{time.time()-t_start:.2f}s"}

        segments, info = model.transcribe(
            audio,
            task="translate",
            language="zh",
            initial_prompt=prompt,
            beam_size=5,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        translated_text = " ".join(
            seg.text.strip() for seg in segments
        ).strip()

        translated_text = filter_hallucination(translated_text)

        elapsed = time.time() - t_start
        print(f"  HTTP:200 TIME:{elapsed:.3f}s  "
              f"lang={info.language}  text='{translated_text[:80]}'")
        return {"text": translated_text, "language": info.language, "time": f"{elapsed:.2f}s"}

    except Exception as e:
        traceback.print_exc()
        return {"text": "", "error": str(e)}
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except PermissionError:
                pass


# --- Entrypoint -------------------------------------------------------------
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=5000)