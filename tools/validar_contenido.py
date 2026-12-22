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
sys.path.insert(0, str(RAIZ / "web"))
import lexico  # noqa: E402
CURRICULO = RAIZ / "curriculum"
MANIFIESTO = RAIZ / "assets" / "img" / "manifest.yaml"

TEMAS = {"futbol", "pokemon", "dinosaurios", "superheroes", "casa"}
MECANICAS = {"contar-y-elegir", "contar-y-tocar", "arrastrar-a-la-caja",
             "elegir", "trazo"}

# Modos de `elegir`: cada uno exige sus campos (sumandos, letra, palabra). Sin
# esta comprobación, una suma sin sumandos pasa el validador y revienta delante
# del niño.
MODOS = {"suma", "descomponer", "letra", "sonido", "palabra", "cifra", "silabas"}
ESTADOS = {"propuesto", "aprobado", "retirado"}
PALABRAS_MAX = 8
# En la ayuda no se corrige con negaciones: se muestra. En los refuerzos se
# tolera una frase larga, pero no un juicio negativo sobre el niño.
NEGACION = re.compile(r"\b(no|mal|error|incorrecto|equivocado)\b", re.I)
DESCALIFICACION = re.compile(r"\b(tonto|torpe|castigo|penalizaci\w+)\b", re.I)
# Cifras escritas: sirven para detectar refuerzos que se quedan clavados en un
# nivel mientras el escalón cambia la cantidad de objetos.
CIFRAS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
          "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10}


# «en los dos», «dos platos», «dos veces» no cuentan objetos: son determinantes.
DETERMINANTES = re.compile(r"(?:\b(?:los|las|en|de|a|con|entre)\s+)?\b(un|una|uno|dos|tres|cuatro|cinco|"
                           r"seis|siete|ocho|nueve|diez)\s+(?:platos?|mitades?|veces|lados?|partes?|grupos?)\b"
                           r"|\b(?:los|las|en|de|a|con|entre)\s+(un|una|uno|dos|tres|cuatro|cinco|seis|"
                           r"siete|ocho|nueve|diez)\b", re.I)


def cifras_en(texto: str) -> set[int]:
    """Cifras que cuentan objetos, no determinantes («en los dos platos»)."""
    limpio = DETERMINANTES.sub(" ", texto)
    return {CIFRAS[p] for p in re.findall(r"[\wáéíóúüñ]+", limpio.lower()) if p in CIFRAS}


def cargar(ruta: Path) -> dict:
    with ruta.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def palabras(texto: str) -> int:
    return len(re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ]+", texto))


def activo(act: dict) -> list[dict]:
    return act.get("escalones") or []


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

        # Las mecánicas nuevas se sirven desde JS con datos del escalón: si falta
        # un campo, la escena se pinta vacía y no hay ningún error visible.
        GLIFOS = {"0", "1", "2", "3", "4", "E", "e"}
        if act.get("mecanica") == "elegir":
            modo = (act.get("parametros") or {}).get("modo")
            if modo not in MODOS:
                fallos.append(f"{where} modo de «elegir» desconocido: {modo}")
            for e in activo(act):
                if modo == "suma":
                    a, b = e.get("a"), e.get("b")
                    if not isinstance(a, int) or not isinstance(b, int):
                        fallos.append(f"{where} nivel {e.get('nivel')}: la suma necesita a y b")
                    elif a + b > 10 or a < 0 or b < 0:
                        fallos.append(f"{where} nivel {e.get('nivel')}: {a}+{b} se sale de «hasta diez»")
                elif modo == "descomponer":
                    vis, tot = e.get("visibles"), e.get("total_nido")
                    if not isinstance(vis, int) or not isinstance(tot, int):
                        fallos.append(f"{where} nivel {e.get('nivel')}: falta visibles o total_nido")
                    elif not 0 < vis < tot <= 5:
                        fallos.append(f"{where} nivel {e.get('nivel')}: {vis} visibles de {tot} "
                                      f"no es una descomposición del cuatro o del cinco")
                elif modo == "letra":
                    if not e.get("letra"):
                        fallos.append(f"{where} nivel {e.get('nivel')}: falta la letra")
                    elif (parametros.get("letras") or []) and \
                            str(e.get("letra")).upper() not in {str(x).upper() for x in parametros["letras"]}:
                        fallos.append(f"{where} nivel {e.get('nivel')}: la letra {e.get('letra')} "
                                      f"no está en «letras»")
                elif modo == "sonido":
                    if not e.get("letra") or not e.get("palabra"):
                        fallos.append(f"{where} nivel {e.get('nivel')}: falta la letra o la palabra")
                    elif str(e["palabra"])[:1].upper() != str(e["letra"]).upper():
                        fallos.append(f"{where} nivel {e.get('nivel')}: «{e['palabra']}» no empieza por "
                                      f"«{e['letra']}»")
                elif modo == "palabra" and not e.get("palabra"):
                    fallos.append(f"{where} nivel {e.get('nivel')}: falta la palabra")
        if act.get("mecanica") == "trazo":
            for e in activo(act):
                glifos = e.get("glifos") or (act.get("parametros") or {}).get("glifos")
                if not glifos:
                    fallos.append(f"{where} nivel {e.get('nivel')}: el trazo necesita glifos")
                    continue
                for g in glifos:
                    if str(g) not in GLIFOS:
                        fallos.append(f"{where} glifo sin dibujo: {g} (hay {sorted(GLIFOS)})")
        if act.get("estado") not in ESTADOS:
            fallos.append(f"{where} estado inválido: {act.get('estado')}")
        if act.get("habilidad") not in habilidades:
            fallos.append(f"{where} habilidad inexistente: {act.get('habilidad')}")
        if act.get("mision") not in misiones:
            fallos.append(f"{where} misión inexistente: {act.get('mision')}")

        voz = act.get("voz") or {}
        parametros = act.get("parametros") or {}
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

        # Un refuerzo con cifra fija miente en cuanto el escalón cambia la cantidad.
        maximos = {e.get("maximo") or e.get("total") for e in activo(act)}
        maximos.discard(None)
        if len(maximos) > 1:
            for refuerzo in voz.get("refuerzo", []) or []:
                cifras = cifras_en(refuerzo)
                if cifras:
                    fallos.append(f"{where} refuerzo con cifra fija {sorted(cifras)} y escalones con "
                                  f"cantidades distintas {sorted(maximos)}: «{refuerzo}»")

        # Repartir es dejar lo mismo: el total tiene que ser par y no se pregunta «¿cuál tiene más?».
        if act.get("parametros", {}).get("destino") == "platos" or "galletas" in ident:
            for e in activo(act):
                total = e.get("total")
                if isinstance(total, int) and total % 2:
                    fallos.append(f"{where} nivel {e.get('nivel')}: {total} objetos no se pueden "
                                  f"repartir en dos platos iguales")
            if re.search(r"cu[aá]l (tiene|hay) m[aá]s", f"{act.get('objetivo','')} {inst}", re.I):
                fallos.append(f"{where} pregunta «cuál tiene más» en un reparto: "
                              f"lo que se aprende es a dejar lo mismo")

        # El criterio de «qué va dentro» sale del contenido, y tiene que casar
        # con lo que dice la instrucción: si pide «rojas», lo válido es rojo.
        validos = parametros.get("validos") or []
        for v in validos:
            if v not in imagenes:
                fallos.append(f"{where} «validos» con id inexistente: {v}")
        if validos and inst:
            colores = ("roja", "rojo", "azul", "verde", "amarilla", "amarillo", "blanca", "blanco")
            pedidos = [c for c in colores if re.search(r"\b" + c + r"s?\b", inst.lower())]
            for color in pedidos:
                if not all(color in v for v in validos):
                    fallos.append(f"{where} la instrucción pide «{color}» pero lo válido es "
                                  f"{validos}: el niño vería otra cosa")
            for v in validos:
                otros = [c for c in pedidos if c not in v]
                if otros:
                    fallos.append(f"{where} «{v}» no es {otros[0]} y está marcado como válido")

        # Lo que se nombra tiene que estar en pantalla.
        for e in activo(act):
            ids = e.get("imagenes") or parametros.get("imagenes") or []
            ok, motivo = lexico.coherencia(inst, ids)
            if not ok:
                fallos.append(f"{where} {motivo}")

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
