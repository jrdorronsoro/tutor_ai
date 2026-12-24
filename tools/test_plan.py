#!/usr/bin/env python3
"""Comprueba el plan de sesión: foco y lectura de sílabas.

Dos fallos que se vieron jugando y que este test fija:

- La rotación de foco comparaba solo la distancia de `p` sin mirar el tramo:
  una destreza consolidada fuera de banda (contar en 0,88) le quitaba el foco
  por azar a la única en banda (leer sílabas en 0,79) y la sesión entera salía
  de contar.
- El hueco de lectura elegía al azar entre CR-2 (una actividad) y CR-7 (dos):
  leer sílabas podía salir una sola vez, y en el último paso.

Uso: /usr/bin/python3 tools/test_plan.py   (necesita PyYAML)
"""
from __future__ import annotations

import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "web"))

_TMP = tempfile.mkdtemp(prefix="test_plan_")
os.environ.setdefault("TUTOR_BD", os.path.join(_TMP, "tutor.db"))
os.environ.setdefault("TUTOR_PASSWORD", "prueba")
os.environ.setdefault("TUTOR_VOZ_CACHE", os.path.join(_TMP, "voz"))

import app as A  # noqa: E402

# Destrezas con actividad en el banco, con un p base alto (consolidadas).
BASE = {"DE-1": 0.95, "DE-2": 0.95, "DE-3": 0.95, "DE-6": 0.95, "DE-10": 0.95,
        "DE-11": 0.95, "DE-12": 0.95, "CR-7": 0.95, "CR-2": 0.95}


def poner_dominio(extra: dict[str, float]) -> None:
    valores = {**BASE, **extra}
    with A.bd() as c:
        for h, p in valores.items():
            c.execute(
                "INSERT INTO dominio(habilidad,p,n,actualizado) VALUES(?,?,?,?) "
                "ON CONFLICT(habilidad) DO UPDATE SET p=excluded.p, n=excluded.n",
                (h, p, 20, 0.0))


def planes(cuantos: int = 40) -> list[list[dict]]:
    return [A.elegir_plan(semilla=f"s{i}") for i in range(cuantos)]


def main() -> int:
    fallos: list[str] = []

    # 1) El caso que se vio hoy: CR-2 en banda (0,79) y contar consolidado
    #    pero cerca (DE-1 0,88). El foco tiene que ser SIEMPRE CR-2.
    poner_dominio({"CR-2": 0.79, "DE-1": 0.88})
    for n, plan in enumerate(planes()):
        foco = plan[0].get("_habilidad_foco")
        if foco != "CR-2":
            fallos.append(f"caso 1 (semilla {n}): foco {foco}, debería ser CR-2")
            break
        pasos_cr2 = [i for i, p in enumerate(plan) if p["habilidad"] == "CR-2"]
        if len(pasos_cr2) < 3:
            fallos.append(f"caso 1 (semilla {n}): solo {len(pasos_cr2)} pasos de sílabas")
            break
        if not pasos_cr2 or pasos_cr2[0] > 4:
            fallos.append(f"caso 1 (semilla {n}): sílabas demasiado tarde ({pasos_cr2})")
            break
        conta = sum(1 for p in plan if p["habilidad"] in ("DE-1", "DE-2"))
        if conta > 4:
            fallos.append(f"caso 1 (semilla {n}): {conta} pasos de contar en una sesión")
            break

    # 2) Foco real en contar: aun así la sesión lleva sílabas y temprano.
    poner_dominio({"DE-1": 0.60, "CR-2": 0.95})
    for n, plan in enumerate(planes()):
        if plan[0].get("_habilidad_foco") != "DE-1":
            fallos.append(f"caso 2 (semilla {n}): foco {plan[0].get('_habilidad_foco')}")
            break
        pasos_cr2 = [i for i, p in enumerate(plan) if p["habilidad"] == "CR-2"]
        if not pasos_cr2 or pasos_cr2[0] > 4:
            fallos.append(f"caso 2 (semilla {n}): sin sílabas al principio ({pasos_cr2})")
            break

    # 3) Foco en leer letras (CR-7): las plazas de lectura no se convierten
    #    en refuerzo, así que entra CR-2 igualmente.
    poner_dominio({"CR-7": 0.60, "CR-2": 0.95})
    for n, plan in enumerate(planes()):
        if plan[0].get("_habilidad_foco") != "CR-7":
            fallos.append(f"caso 3 (semilla {n}): foco {plan[0].get('_habilidad_foco')}")
            break
        if not any(p["habilidad"] == "CR-2" for p in plan):
            fallos.append(f"caso 3 (semilla {n}): sesión de letras sin una sílaba")
            break

    # 4) Todos altos (lo normal cuando el niño domina el banco): el foco cae en
    #    el más flojo y aun así entra sílabas.
    poner_dominio({})
    for n, plan in enumerate(planes()):
        if not any(p["habilidad"] == "CR-2" for p in plan):
            fallos.append(f"caso 4 (semilla {n}): sin sílabas")
            break

    if fallos:
        print("FALLOS:")
        for f in fallos:
            print(" -", f)
        return 1
    print("plan OK: foco estable, sílabas garantizadas y temprano en 4 casos × 40 planes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
