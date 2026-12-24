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
# >1 = más despacio. El modelo está entrenado a 1.0; 1.35 alargaba tanto cada
# sílaba que se oía arrastrada (el owner: «suena robótica»). 1.15 frena lo
# justo para un niño de cuatro años sin romper la prosodia.
LENTO = float(os.environ.get("TUTOR_VOZ_RITMO", "1.15"))
# Hablante del modelo: «M», «F» o un id. Vacío = el que traiga el modelo por
# defecto (sharvard: el primero, M). sharvard es la única voz con dos.
HABLANTE = os.environ.get("TUTOR_VOZ_HABLANTE", "").strip()
# Silencio delante y detrás de cada frase (segundos). sharvard arranca a sonar
# en el primer milisegundo (0–30 ms de silencio inicial): entre que el móvil
# abre el audio y el ataque, el primer fonema se pierde y se oye «la m con la
# suena ma». Davefx y carlfm traen ~250 ms propios; se iguala hacia arriba.
SILENCIO = (0.15, 0.12)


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


def _id_hablante(voz) -> int | None:
    if not HABLANTE:
        return None
    if HABLANTE.lstrip("-").isdigit():
        return int(HABLANTE)
    mapa = getattr(getattr(voz, "config", None), "speaker_id_map", None) or {}
    return mapa.get(HABLANTE) if HABLANTE in mapa else mapa.get(HABLANTE.upper())


def _cargar():
    global _voz, _config
    if _voz is not None:
        return _voz
    with _candado:
        if _voz is not None:
            return _voz
        from piper import PiperVoice, SynthesisConfig  # import perezoso: pesa
        _voz = PiperVoice.load(str(_modelo()))
        # Solo el ritmo y el hablante: `noise_scale` y `noise_w` salen del JSON
        # del modelo (0,5 / 0,333), que es como se entrenó.
        _config = SynthesisConfig(length_scale=LENTO, speaker_id=_id_hablante(_voz))
        return _voz


def huella_voz() -> str:
    """Todo lo que cambia el sonido: modelo, ritmo, hablante y silencios.

    Va en la URL del audio (`?v=`) y en la clave del WAV. Si falta el hablante
    o el ritmo, el móvil sigue siete días con la frase vieja o se oyen dos
    timbres en la misma sesión.
    """
    return f"{MODELO.name}|{LENTO}|{HABLANTE}|{SILENCIO[0]}-{SILENCIO[1]}"


def _acolchar(ruta: Path) -> None:
    """Mete silencio delante y detrás de la frase sintetizada."""
    with wave.open(str(ruta), "rb") as r:
        params = r.getparams()
        datos = r.readframes(r.getnframes())
    ancho = params.sampwidth * params.nchannels
    relleno = (b"\x80" if params.sampwidth == 1 else b"\x00") * ancho
    delante = relleno * int(params.framerate * SILENCIO[0])
    detras = relleno * int(params.framerate * SILENCIO[1])
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(delante + datos + detras)


def _ruta(texto: str) -> Path:
    if not CACHE.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
    clave = f"{texto}|{huella_voz()}"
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
        _acolchar(temporal)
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
