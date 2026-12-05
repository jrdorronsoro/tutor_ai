"""Voz del tutor: Piper con voz de España, sintetizada en el servidor.

Sustituye al TTS del navegador, que en muchas tablets solo trae voz
latinoamericana (ADR-017, voz castellana). Se genera una vez por frase y se
guarda en `/data/voz`, así que la segunda vez es instantánea y funciona sin red.
"""

from __future__ import annotations

import hashlib
import io
import os
import threading
import wave
from pathlib import Path

MODELO = Path(os.environ.get("TUTOR_VOZ", "/app/voces/es_ES-davefx-medium.onnx"))
CACHE = Path(os.environ.get("TUTOR_VOZ_CACHE", "/data/voz"))
LENTO = float(os.environ.get("TUTOR_VOZ_RITMO", "1.12"))   # >1 = más despacio

_voz = None
_candado = threading.Lock()
_config = None


def disponible() -> bool:
    return MODELO.exists()


def _cargar():
    global _voz, _config
    if _voz is not None:
        return _voz
    with _candado:
        if _voz is not None:
            return _voz
        from piper import PiperVoice, SynthesisConfig  # import perezoso: pesa
        _voz = PiperVoice.load(str(MODELO))
        _config = SynthesisConfig(length_scale=LENTO)
        return _voz


def _ruta(texto: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    return CACHE / (hashlib.sha1(f"{texto}|{LENTO}".encode()).hexdigest()[:16] + ".wav")


def hablar(texto: str) -> Path | None:
    """Devuelve el WAV de la frase, generándolo la primera vez."""
    texto = (texto or "").strip()
    if not texto or not disponible():
        return None
    destino = _ruta(texto)
    if destino.exists():
        return destino
    voz = _cargar()
    with _candado:
        if destino.exists():            # otra petición pudo generarlo
            return destino
        temporal = destino.with_suffix(".tmp")
        with wave.open(str(temporal), "wb") as w:
            voz.synthesize_wav(texto, w, syn_config=_config)
        temporal.replace(destino)
    return destino


def precalentar(frases: list[str]) -> None:
    """Genera en segundo plano las frases fijas del banco."""
    if not disponible():
        return

    def tarea():
        for frase in frases:
            try:
                hablar(frase)
            except Exception as exc:      # no romper el arranque por una frase
                print(f"[voz] no pude sintetizar «{frase[:30]}»: {type(exc).__name__}")

    threading.Thread(target=tarea, daemon=True).start()
