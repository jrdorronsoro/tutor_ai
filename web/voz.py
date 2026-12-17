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
LENTO = float(os.environ.get("TUTOR_VOZ_RITMO", "1.35"))   # >1 = más despacio (1.10 -> 1.22 -> 1.35: seguía rápida)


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
    return MODELO.is_file()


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
    if not CACHE.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
    clave = f"{texto}|{LENTO}|{MODELO.name}"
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
        # nombre temporal único por proceso: el precalentado corre en otro
        # proceso y ambos pueden sintetizar la misma frase a la vez
        temporal = destino.with_name(destino.stem + f".{os.getpid()}.tmp")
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


def _precalentar_desde(ruta: str) -> None:
    """Recorre un fichero de frases (una por línea) sintetizándolas."""
    with open(ruta, encoding="utf-8") as f:
        for frase in f.read().splitlines():
            if not frase.strip():
                continue
            try:
                hablar(frase)
            except Exception as exc:      # una frase mala no para el resto
                print(f"[voz] no pude sintetizar «{frase[:30]}»: {type(exc).__name__}", flush=True)


def precalentar(frases: list[str]) -> None:
    """Genera en segundo plano las frases fijas del banco.

    En un PROCESO APARTE, no en un hilo: dentro del servidor el candado del
    TTS es global y el precalentado (minutos de síntesis) hacía esperar las
    frases del niño detrás de las suyas (medido: 9,4 s para una frase nueva).
    El caché es el mismo directorio en disco, así que lo sintetizado aquí lo
    ve el servidor; si el hijo falla, no pasa nada, se sintetiza al pedirlo.
    """
    if not disponible():
        return
    try:
        import subprocess
        import sys
        CACHE.mkdir(parents=True, exist_ok=True)
        listado = CACHE / f".precalentar.{os.getpid()}.txt"
        listado.write_text("\n".join(x.replace("\n", " ") for x in frases), encoding="utf-8")
        entorno = {**os.environ}
        entorno["PYTHONPATH"] = os.path.dirname(os.path.abspath(__file__)) + os.pathsep + entorno.get("PYTHONPATH", "")
        codigo = ("import voz; voz._precalentar_desde(%r); "
                  "import os; os.remove(%r)") % (str(listado), str(listado))
        subprocess.Popen([sys.executable, "-c", codigo], env=entorno,
                         stdout=None, stderr=None, close_fds=True)
    except Exception as exc:
        print(f"[voz] precalentado no arrancado: {type(exc).__name__}: {exc}", flush=True)
