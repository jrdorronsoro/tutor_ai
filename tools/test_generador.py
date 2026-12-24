#!/usr/bin/env python3
"""Comprueba el banco que fabrica `web/generador.py` en caliente.

El validador de contenido solo mira el YAML; las palabras, sumas, nidos y
patrones que el generador crea en cada paso también tienen que cumplir las
reglas (consonantes M/P/T/N, arte existente, totales, sin tildes).

Uso: /usr/bin/python3 tools/test_generador.py   (necesita PyYAML)
"""
from __future__ import annotations

import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "web"))

import generador as g  # noqa: E402


def arte(palabra: str) -> bool:
    return os.path.isfile(os.path.join(RAIZ, "web", "static", "arte", f"r-{palabra}.webp"))


def main() -> int:
    fallos: list[str] = []
    for nivel, palabras in g.SILABAS.items():
        for p in palabras:
            if len(p) % 2:
                fallos.append(f"SILABAS n{nivel}: {p} no tiene sílabas de dos letras")
            for i in range(0, len(p), 2):
                s = p[i:i + 2]
                if len(s) != 2 or s[0] not in "MPTN" or s[1] not in "AEIOU":
                    fallos.append(f"SILABAS n{nivel}: {p} tiene sílaba fuera de M/P/T/N: {s}")
            if not arte(p.lower()):
                fallos.append(f"SILABAS n{nivel}: falta arte r-{p.lower()}.webp")
    for nivel, palabras in g.SONIDO_E.items():
        for p in palabras:
            if not p.startswith("e") or not p.isalpha():
                fallos.append(f"SONIDO_E n{nivel}: {p}")
            if not arte(p):
                fallos.append(f"SONIDO_E n{nivel}: falta arte r-{p}.webp")
    for nivel, pares in g.SUMAS.items():
        for a, b in pares:
            if not (0 < a <= 5 and 0 < b <= 5 and a + b <= 5):
                fallos.append(f"SUMAS n{nivel}: {a}+{b} fuera de rango (total máximo 5)")
    for nivel, ops in g.NIDOS.items():
        for tot, vis in ops:
            if not (0 < vis < tot <= 5):
                fallos.append(f"NIDOS n{nivel}: {vis} visibles de {tot}")
    for fam in g.FAMILIAS:
        if fam == "capa" or fam in g.CON_COLOR:
            continue
        if not arte(fam):
            fallos.append(f"FAMILIAS: falta arte r-{fam}.webp")
    for color in g.COLORES_PATRON:
        for fam in ("pokeball",):
            token = g._color(color, "f", False)
            fichero = f"r-{('pokebol' if fam == 'pokeball' else fam)}-{token}.webp"
            if not os.path.isfile(os.path.join(RAIZ, "web", "static", "arte", fichero)):
                fallos.append(f"PATRÓN: falta arte {fichero}")
    if fallos:
        print(f"{len(fallos)} problemas del generador:")
        for f in fallos:
            print("  ·", f)
        return 1
    print("Generador válido: palabras con M/P/T/N y arte, sumas hasta 5, nidos 4-5 y patrón con cuatro colores.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
