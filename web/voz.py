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
import time
import wave
from pathlib import Path

VOCES = Path("/app/voces")
# La voz se elige por lo que hay en el volumen: sharvard (más natural) y, si no
# está, davefx. `TUTOR_VOZ` manda si alguien quiere fijar otra.
PREFERIDAS = ("es_ES-sharvard-medium", "es_ES-davefx-medium")
CACHE = Path(os.environ.get("TUTOR_VOZ_CACHE", "/data/voz"))
LENTO = float(os.environ.get("TUTOR_VOZ_RITMO", "1.10"))   # >1 = más despacio


def _modelo() -> Path:
    puesto = os.environ.get("TUTOR_VOZ")
    if puesto:
        return Path(puesto)
    for nombre in PREFERIDAS:
        ruta = VOCES / f"{nombre}.onnx"
        if ruta.exists():
            return ruta
    return VOCES / f"{PREFERIDAS[0]}.onnx"


MODELO = _modelo()

_voz = None
_candado = threading.Lock()
_config = None


def disponible() -> bool:
    return _modelo().exists()


def _cargar():
    global _voz, _config
    if _voz is not None:
        return _voz
    with _candado:
        if _voz is not None:
            return _voz
        from piper import PiperVoice, SynthesisConfig  # import perezoso: pesa
        _voz = PiperVoice.load(str(_modelo()))
        _config = SynthesisConfig(length_scale=LENTO)
        return _voz


def _ruta(texto: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    clave = f"{texto}|{LENTO}|{_modelo().name}"
    return CACHE / (hashlib.sha1(clave.encode()).hexdigest()[:16] + ".wav")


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
        t0 = time.time()
        with wave.open(str(temporal), "wb") as w:
            voz.synthesize_wav(texto, w, syn_config=_config)
        temporal.replace(destino)
        dt = time.time() - t0
        if dt > 1.2:
            # En el log se ve cuánto cuesta una frase nueva (las que se oyen a
            # trompicones son síntesis en frío que tuvieron que esperar)
            print(f"[voz] sintetiza {dt:.1f}s «{texto[:48]}»", flush=True)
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
