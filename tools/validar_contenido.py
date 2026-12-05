#!/usr/bin/env python3
"""Valida el banco de contenido antes de construir nada.

Comprueba lo que se rompe en silencio: instrucciones demasiado largas para una
criatura de cuatro años, refuerzos que corrigen con «no», imágenes que no
existen en el manifiesto, misiones huérfanas.

Uso:  python3 tools/validar_contenido.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CURRICULO = RAIZ / "curriculum"
MANIFIESTO = RAIZ / "assets" / "img" / "manifest.yaml"

TEMAS = {"futbol", "pokemon", "dinosaurios", "superheroes", "casa"}
MECANICAS = {"contar-y-elegir", "contar-y-tocar", "arrastrar-a-la-caja"}
ESTADOS = {"propuesto", "aprobado", "retirado"}
PALABRAS_MAX = 8
# En la ayuda no se corrige con negaciones: se muestra. En los refuerzos se
# tolera una frase larga, pero no un juicio negativo sobre el niño.
NEGACION = re.compile(r"\b(no|mal|error|incorrecto|equivocado)\b", re.I)
DESCALIFICACION = re.compile(r"\b(tonto|torpe|castigo|penalizaci\w+)\b", re.I)


def cargar(ruta: Path) -> dict:
    with ruta.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def palabras(texto: str) -> int:
    return len(re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ]+", texto))


def validar() -> list[str]:
    fallos: list[str] = []

    habilidades = {h["id"]: h for h in cargar(CURRICULO / "habilidades.yaml")["habilidades"]}
    misiones = {m["id"]: m for m in cargar(CURRICULO / "misiones.yaml")["misiones"]}
    imagenes = cargar(MANIFIESTO)["imagenes"]
    actividades = cargar(CURRICULO / "actividades.yaml")["actividades"]

    for act in actividades:
        ident = act.get("id", "(sin id)")
        where = f"[{ident}]"

        for campo in ("id", "habilidad", "tema", "mecanica", "estado", "objetivo", "voz", "parametros", "mision"):
            if not act.get(campo):
                fallos.append(f"{where} falta el campo «{campo}»")
        if not act.get("voz") or not act["voz"].get("instruccion"):
            fallos.append(f"{where} sin instrucción hablada: el niño no lee")
        if act.get("tema") not in TEMAS:
            fallos.append(f"{where} tema desconocido: {act.get('tema')}")
        if act.get("mecanica") not in MECANICAS:
            fallos.append(f"{where} mecánica desconocida: {act.get('mecanica')}")
        if act.get("estado") not in ESTADOS:
            fallos.append(f"{where} estado inválido: {act.get('estado')}")
        if act.get("habilidad") not in habilidades:
            fallos.append(f"{where} habilidad inexistente: {act.get('habilidad')}")
        if act.get("mision") not in misiones:
            fallos.append(f"{where} misión inexistente: {act.get('mision')}")

        voz = act.get("voz") or {}
        inst = voz.get("instruccion", "")
        if inst and palabras(inst) > PALABRAS_MAX:
            fallos.append(f"{where} instrucción de {palabras(inst)} palabras (máx {PALABRAS_MAX}): «{inst}»")
        for campo in ("ayuda", "cierre"):
            texto = voz.get(campo, "")
            if texto and NEGACION.search(texto):
                fallos.append(f"{where} «{campo}» corrige con negación: «{texto}»")
        for refuerzo in voz.get("refuerzo", []) or []:
            if DESCALIFICACION.search(refuerzo):
                fallos.append(f"{where} refuerzo que descalifica: «{refuerzo}»")
            if NEGACION.search(refuerzo):
                fallos.append(f"{where} refuerzo con negación (mejor en positivo): «{refuerzo}»")
        if not voz.get("refuerzo"):
            fallos.append(f"{where} sin refuerzos: el acierto necesita respuesta")

        parametros = act.get("parametros") or {}
        for img in (parametros.get("imagenes") or []):
            if img not in imagenes:
                fallos.append(f"{where} imagen que no está en el manifiesto: {img}")
        # un patrón con nombres cortos («roja») produce /img/roja.svg y un hueco gris
        for img in (parametros.get("patron") or []):
            if img not in imagenes:
                fallos.append(f"{where} patrón con id inexistente: {img}")

        if not act.get("escalones"):
            fallos.append(f"{where} sin escalones: el motor de dominio no puede ajustar dificultad")
        if not act.get("errores"):
            fallos.append(f"{where} sin errores previstos: eso es un juego, no un tutor")

    # Un mismo tema no puede repetirse en dos actividades consecutivas.
    previo = None
    for act in actividades:
        if act.get("tema") == previo:
            fallos.append(f"[{act.get('id')}] repite el tema «{previo}» de la actividad anterior")
        previo = act.get("tema")

    # Los cinco temas deben aparecer al menos una vez.
    usados = {a.get("tema") for a in actividades}
    for tema in sorted(TEMAS - usados):
        fallos.append(f"el tema «{tema}» no se usa en ninguna actividad")

    # Misiones huérfanas: ninguna actividad la referencia.
    referenciadas = {a.get("mision") for a in actividades}
    for m in misiones.values():
        if m["id"] not in referenciadas:
            fallos.append(f"[{m['id']}] misión sin actividad que la use")
        if palabras(m.get("texto_nino", "")) > PALABRAS_MAX:
            fallos.append(f"[{m['id']}] misión hablada demasiado larga: {m.get('texto_nino')}")

    return fallos


def main() -> int:
    fallos = validar()
    if fallos:
        print(f"{len(fallos)} problemas:\n")
        for f in fallos:
            print("  ·", f)
        return 1
    print("Contenido válido: habilidades, actividades, misiones e imágenes cuadran.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
