"""Compositor de variantes (ADR-019).

Genera una versión distinta de una actividad ya validada: cambia la redacción y
los objetos, nunca la habilidad ni el escalón. Trabaja siempre contra el banco
fijo: si el modelo falla, tarda o devuelve algo que no cumple las reglas, no hay
variante y se juega la original.

Reglas duras (las mismas que el validador de contenido):
  · instrucción ≤ 8 palabras, sin negaciones ni descalificaciones
  · dos refuerzos que elogian el proceso
  · imágenes que existan en el manifiesto
  · cantidad dentro del escalón
"""

from __future__ import annotations

import json
import os
import random
import re
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

try:
    from .lexico import coherencia, nombres_para
except ImportError:
    from lexico import coherencia, nombres_para

NAN_URL = os.environ.get("TUTOR_LLM_URL", "https://api.nan.builders/v1/chat/completions")
NAN_KEY = os.environ.get("TUTOR_LLM_KEY", "")
MODELO = os.environ.get("TUTOR_MODELO", "qwen4-35b-a3b")
MODELO_RESERVA = os.environ.get("TUTOR_MODELO_RESERVA", "qwen4-max")
INTENTOS = int(os.environ.get("TUTOR_LLM_INTENTOS", "3"))
TIMEOUT = float(os.environ.get("TUTOR_LLM_TIMEOUT", "25"))

NEGACION = re.compile(r"\b(no|mal|error|incorrecto|equivocado)\b", re.I)
DESCALIFICACION = re.compile(r"\b(tonto|torpe|castigo)\b", re.I)

SISTEMA = """Escribes consignas para un niño de 4 años y medio que todavía no lee: lo que escribes se locuta.
Devuelve SOLO un objeto JSON con estas claves exactas:
{"instruccion": "...", "refuerzo": ["...", "..."], "ayuda": "...", "cierre": "..."}
Opcional: "imagenes": ["id", "id"] (solo ids permitidos) y "cantidad": 3.

Reglas:
- instruccion: una pregunta o una orden de 8 palabras como máximo, una sola idea.
- refuerzo: dos frases de 10 palabras como máximo que elogian el esfuerzo («has contado despacio»), nunca al niño.
- ayuda: muestra cómo se hace en voz alta («Mira: uno, dos, tres»), sin decir que se ha equivocado.
- cierre: una frase corta y amable.
- imagenes: solo ids de la lista permitida, entre 2 y 6.
- cantidad: el número de objetos que deben verse (el del escalón).
- Prohibido: «no», «mal», «error», «incorrecto», emojis, exclamaciones dobles.
- Español de España, tuteo, presente. No repitas la instrucción de ejemplo.
- Si la mecánica es arrastrar-a-la-caja y hay patrón, la consigna es una pregunta: «¿Qué … viene ahora?».
- Si la mecánica es contar-y-elegir, la consigna pide el número: «¿Cuántos … hay?» o «Dime el número de …».
- Si la mecánica es arrastrar-a-la-caja sin patrón, empieza por mete, lleva, arrastra, pon, reparte o separa."""


def disponible() -> bool:
    return bool(NAN_KEY)


def _palabras(texto: str) -> int:
    return len(re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ]+", texto or ""))


def _llamar(modelo: str, mensajes: list[dict]) -> str:
    cuerpo = {"model": modelo, "max_tokens": 800, "temperature": 0.85,
              "response_format": {"type": "json_object"}, "messages": mensajes}
    req = urllib.request.Request(
        NAN_URL, data=json.dumps(cuerpo).encode(),
        headers={"Authorization": f"Bearer {NAN_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        datos = json.load(r)
    return (datos["choices"][0]["message"].get("content") or "").strip()


def _json(texto: str) -> dict | None:
    m = re.search(r"\{.*\}", texto, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def validar(candidata: dict, act: dict, escalon: dict, imagenes: dict) -> tuple[bool, str]:
    """Devuelve (válida, motivo). Es la puerta única: si esto se relaja, entra basura."""
    for clave in ("instruccion", "refuerzo", "ayuda", "cierre"):
        if not candidata.get(clave):
            return False, f"falta {clave}"
    inst = str(candidata["instruccion"]).strip()
    if _palabras(inst) > 8:
        return False, f"instrucción de {_palabras(inst)} palabras"
    for campo in ("instruccion", "ayuda", "cierre"):
        if NEGACION.search(str(candidata.get(campo, ""))):
            return False, f"negación en {campo}"
    if DESCALIFICACION.search(json.dumps(candidata, ensure_ascii=False)):
        return False, "descalificación"
    refuerzos = candidata.get("refuerzo") or []
    if not isinstance(refuerzos, list) or len(refuerzos) < 2:
        return False, "faltan refuerzos"
    if any(_palabras(r) > 12 for r in refuerzos):
        return False, "refuerzo demasiado largo"
    if any(NEGACION.search(r) for r in refuerzos):
        return False, "negación en refuerzo"

    # Las imágenes son opcionales: si vienen y son válidas se usan; si no, el
    # sistema pone las de la plantilla. La pedagogía está en el texto.
    if candidata.get("imagenes") is not None:
        ids = candidata["imagenes"]
        if not imagenes:
            candidata.pop("imagenes", None)
        elif not isinstance(ids, list) or any(i not in imagenes for i in ids):
            candidata.pop("imagenes", None)
        elif not (2 <= len(ids) <= 6):
            candidata.pop("imagenes", None)

    tope = int(escalon.get("maximo") or escalon.get("rojas") or escalon.get("total") or 3)
    cantidad = candidata.get("cantidad")
    if not isinstance(cantidad, int) or not (2 <= cantidad <= tope):
        candidata["cantidad"] = tope

    if inst.lower().strip() == str(act["voz"]["instruccion"]).lower().strip():
        return False, "repite la instrucción original"

    # Lo que se nombra tiene que existir en la pantalla: nada de «cucharas» con tenedores.
    ids_pantalla = candidata.get("imagenes") or escalon.get("imagenes") or act["parametros"].get("imagenes") or []
    ok_obj, motivo_obj = coherencia(f"{inst} {candidata.get('ayuda','')}", ids_pantalla)
    if not ok_obj:
        return False, motivo_obj

    # La orden tiene que encajar con lo que se hace con el dedo: si dice
    # «arrastra» pero se toca un número, el niño (y el adulto) se desconciertan.
    bajo = inst.lower()
    # El patrón primero: su mecánica es «arrastrar», pero aquí se elige, no se arrastra.
    if act.get("parametros", {}).get("patron"):
        # En la serie se pregunta, no se arrastra: o lleva interrogante o
        # empieza por una fórmula de pregunta.
        pregunta = "?" in inst or re.match(r"^(qu[eé]|cu[aá]l|dime|señala)", bajo)
        if not pregunta:
            return False, "la serie se pregunta, no se ordena"
    elif act["mecanica"] == "contar-y-elegir":
        # Vale preguntar «cuántos», «qué número» o «el total»: es el mismo juego.
        if not re.search(r"(cu[aá]nt|n[uú]mero|total)", bajo):
            return False, "la orden no pide el número"
    elif act["mecanica"] == "arrastrar-a-la-caja":
        if not re.search(r"\b(mete|lleva|arrastra|pon|coloca|reparte|separa)\b", bajo):
            return False, "la orden no encaja con arrastrar"
    return True, ""


def pedir_variante(act: dict, escalon: dict, imagenes: dict, tema: str,
                   evitar: list[str]) -> dict | None:
    """Intenta hasta N veces; devuelve la variante validada o None."""
    if not disponible():
        return None
    # Las mecánicas nuevas llevan la orden pegada al dato (una suma pide el
    # total, un trazo pide repasar): el modelo no tiene nada que mejorar y sí
    # mucho que romper, así que no se le pide variante.
    if act.get("mecanica") in ("elegir", "trazo"):
        return None
    permitidas = [i for i, meta in imagenes.items()
                  if meta.get("tema") == tema][:14] or list(imagenes)[:14]
    plantilla = {
        "habilidad": act["habilidad"], "objetivo": act["objetivo"], "tema": tema,
        "mecanica": act["mecanica"], "ejemplo": act["voz"]["instruccion"],
        "ids_permitidos": permitidas,
    }
    objetos = nombres_para(permitidas)
    mensajes = [{"role": "system", "content": SISTEMA + f"\nEn esta pantalla solo hay: {objetos}. Nombra únicamente esos objetos; no menciones colores ni formas que no estén en sus ids (los ids dicen el color: pokeball-roja)."},
                {"role": "user", "content": json.dumps(
                    {"plantilla": plantilla, "evitar": evitar[-4:]}, ensure_ascii=False)}]
    modelos = [MODELO] + ([MODELO_RESERVA] if MODELO_RESERVA != MODELO else [])
    for intento in range(INTENTOS):
        modelo = modelos[min(intento, len(modelos) - 1)]
        try:
            crudo = _llamar(modelo, mensajes)
        except Exception as exc:
            print(f"[variante] {act['id']} intento {intento + 1}: {type(exc).__name__}")
            time.sleep(0.4 + random.random() * 0.6)
            continue
        cand = _json(crudo)
        if not cand:
            continue
        ok, motivo = validar(cand, act, escalon, imagenes)
        if ok:
            cand["modelo"] = modelo
            return cand
        print(f"[variante] descartada ({motivo}): {str(cand.get('instruccion'))[:50]}")
        # el siguiente intento sabe qué se rechazó, en lugar de repetir a ciegas
        mensajes = mensajes[:2] + [{"role": "user", "content": json.dumps(
            {"plantilla": plantilla, "evitar": evitar[-4:], "corrige": motivo,
             "propuesta_rechazada": cand.get("instruccion")}, ensure_ascii=False)}]
    return None


# ------------------------------------------------------------------- caché ---

def clave(act_id: str, tema: str, nivel: int, n: int = 0) -> str:
    import hashlib
    return hashlib.sha1(f"{act_id}|{tema}|{nivel}|{n}".encode()).hexdigest()[:16]


def guardar(bd: sqlite3.Connection, act: dict, tema: str, nivel: int,
            candidata: dict, origen: str = "modelo") -> None:
    n = bd.execute("SELECT COUNT(*) FROM variantes WHERE actividad=? AND tema=? AND nivel=?",
                   (act["id"], tema, nivel)).fetchone()[0]
    bd.execute("INSERT OR IGNORE INTO variantes(clave, actividad, habilidad, tema, nivel, json, "
               "origen, estado, usos, aciertos, creado) VALUES(?,?,?,?,?,?,?,?,0,0,?)",
               (clave(act["id"], tema, nivel, n), act["id"], act["habilidad"], tema, nivel,
                json.dumps(candidata, ensure_ascii=False), origen, "propuesta", time.time()))


def elegir(bd: sqlite3.Connection, act: dict, tema: str, nivel: int,
           escalon: dict | None = None, imagenes: dict | None = None) -> dict | None:
    """Devuelve una variante solo si sigue cumpliendo las reglas de hoy.

    Las reglas cambian; lo guardado ayer puede ser hoy incoherente (pasó con
    «¿Cuántas cucharas?» sobre tenedores). Se revalida al leer, no solo al crear.
    """
    escalon = escalon or act["escalones"][min(nivel - 1, len(act["escalones"]) - 1)]
    filas = bd.execute(
        "SELECT * FROM variantes WHERE actividad=? AND tema=? AND nivel=? AND estado!='descartada' "
        "ORDER BY usos ASC, creado ASC LIMIT 5", (act["id"], tema, nivel)).fetchall()
    for fila in filas:
        cand = json.loads(fila["json"])
        ok, motivo = validar(cand, act, escalon, imagenes or {})
        if not ok:
            print(f"[variante] retirada al leer ({motivo}): {str(cand.get('instruccion'))[:50]}")
            bd.execute("UPDATE variantes SET estado='descartada' WHERE clave=?", (fila["clave"],))
            continue
        bd.execute("UPDATE variantes SET usos=usos+1 WHERE clave=?", (fila["clave"],))
        return cand
    return None


def prefetch(actividades: list[dict], escalones: dict, imagenes: dict,
             evitar: list[str], por_actividad: int = 2) -> None:
    """Genera en segundo plano; no bloquea la sesión."""
    if not disponible():
        return

    def tarea():
        from importlib import import_module
        try:
            bd_mod = import_module("web.app")
            conectar = bd_mod.bd
        except Exception:
            return
        from concurrent.futures import ThreadPoolExecutor

        def una(act):
            nivel = act.get("_nivel", 1)
            escalon = act["escalones"][min(nivel - 1, len(act["escalones"]) - 1)]
            tema = act["tema"]
            with conectar() as bd:
                filas = [r[0] for r in bd.execute(
                    "SELECT json FROM variantes WHERE actividad=? AND tema=? AND nivel=? AND estado!='descartada'",
                    (act["id"], tema, nivel))]
            if len(filas) >= por_actividad:
                return
            dichas = list(evitar)
            for crudo in filas:
                try:
                    dichas.append(json.loads(crudo).get("instruccion", ""))
                except Exception:
                    pass
            cand = pedir_variante(act, escalon, imagenes, tema, dichas)
            if cand:
                with conectar() as bd:
                    guardar(bd, act, tema, nivel, cand)
                # el audio se deja listo: la variante no debe esperar a Piper
                try:
                    try:
                        from . import voz as tts
                    except ImportError:
                        import voz as tts
                    for frase in [cand["instruccion"], cand["ayuda"], cand["cierre"], *cand.get("refuerzo", [])]:
                        tts.hablar(frase)
                except Exception:
                    pass

        # tres a la vez: el modelo tarda, pero no bloquea la sesión
        with ThreadPoolExecutor(max_workers=3) as ex:
            list(ex.map(una, actividades))

    threading.Thread(target=tarea, daemon=True).start()
