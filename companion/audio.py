"""WAV in, PCM out. Cicada sends 16 kHz mono 16-bit WAV and plays 24 kHz mono 16-bit PCM."""

from __future__ import annotations

import io
import wave

import numpy as np

HEAR_RATE = 16000  # what Whisper expects and what Cicada records
SPEAK_RATE = 24000  # what Cicada plays from /audio/speech (Speak.cs: sink.Begin(24000))


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    """Return mono float32 samples in [-1, 1] and their sample rate.

    Bytes without a RIFF header are taken as raw 16-bit PCM at 16 kHz.
    """
    if data[:4] != b"RIFF":
        return pcm16_to_float(data), HEAR_RATE
    with wave.open(io.BytesIO(data), "rb") as w:
        channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(w.getnframes())
    if width == 2:
        x = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        x = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        x = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"unsupported WAV sample width: {width} bytes")
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    return x, rate


def pcm16_to_float(data: bytes) -> np.ndarray:
    usable = len(data) - len(data) % 2
    return np.frombuffer(data[:usable], dtype="<i2").astype(np.float32) / 32768.0


def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """Linear resampling. Good enough for speech between 16, 22.05, 24 and 48 kHz."""
    if src == dst or len(x) == 0:
        return x.astype(np.float32, copy=False)
    n = int(round(len(x) * dst / src))
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    t_src = np.arange(len(x), dtype=np.float64) / src
    t_dst = np.arange(n, dtype=np.float64) / dst
    return np.interp(t_dst, t_src, x).astype(np.float32)


def to_pcm16(x: np.ndarray) -> bytes:
    return (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def wav_bytes(pcm16: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm16)
    return buf.getvalue()


def for_whisper(data: bytes) -> np.ndarray:
    x, rate = read_wav(data)
    return resample(x, rate, HEAR_RATE)
