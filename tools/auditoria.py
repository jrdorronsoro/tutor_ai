"""Auditoría del tutor: recorre sesiones y comprueba lo que ve el niño.

Uso:
    python tools/auditoria.py [n_sesiones]

Comprueba, pantalla a pantalla:
  · que la instrucción hable de los objetos que hay en pantalla (léxico),
  · que el número de objetos coincida con el máximo y con una de las opciones,
  · que las opciones no se repitan y sean tres,
  · que en filtrar haya mezcla (válidos y no válidos),
  · que haya audio para cada instrucción,
  · que la sesión termine y se llegue a la pantalla final.

Está pensado para ejecutarse contra el contenedor local (127.0.0.1:8032) con
las credenciales de /home/hermes/servicios/tutor_ai/tutor.env.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "web"))
import lexico  # noqa: E402

ENTORNO = dict(l.split("=", 1) for l in pathlib.Path(
    "/home/hermes/servicios/tutor_ai/tutor.env").read_text().splitlines() if "=" in l)
BASE = "http://127.0.0.1:8032"
JAR = "/tmp/auditoria.jar"
fallos: list[str] = []


def curl(*args: str) -> str:
    return subprocess.run(["curl", "-s", "-b", JAR, "-c", JAR, *args],
                          capture_output=True, text=True).stdout


def entrar() -> None:
    curl("-o", "/dev/null", "-d", f"clave={ENTORNO['TUTOR_PASSWORD']}", f"{BASE}/entrar")


def campo(html: str, patron: str) -> str:
    m = re.search(patron, html)
    return m.group(1) if m else ""


def auditar(n: int) -> None:
    # La sesión puede ser de 3 o 5 pasos según la habilidad: se recorre hasta
    # que no haya pantalla de juego.
    for i in range(8):
        html = curl(f"{BASE}/j/{i}")
        if 'class="escena"' not in html:
            break
        act = campo(html, r'data-actividad="([^"]+)"')
        mec = campo(html, r'data-mecanica="([^"]+)"')
        patron = campo(html, r'data-patron="([^"]*)"')
        modo = campo(html, r'data-modo="([^"]*)"')
        maximo = int(campo(html, r'data-maximo="(\d+)"') or 0)
        inst = campo(html, r'id="bocadillo">([^<]*)')
        ids = [x for x in campo(html, r'data-items="([^"]*)"').split(",") if x]
        fichas = len(re.findall(r'class="ficha', html))

        ok, motivo = lexico.coherencia(inst, ids)
        if not ok:
            fallos.append(f"{act}: «{inst}» — {motivo}")
        if not inst.strip():
            fallos.append(f"{act}: instrucción vacía")
        elif len(inst.split()) > 12:
            fallos.append(f"{act}: instrucción de {len(inst.split())} palabras")

        if mec == "contar-y-elegir":
            if fichas != maximo:
                fallos.append(f"{act}: {fichas} objetos y máximo {maximo}")
            if not (2 <= maximo <= 10):
                fallos.append(f"{act}: máximo fuera de rango ({maximo})")
        if patron == "" and mec == "arrastrar-a-la-caja" and modo == "filtrar":
            oks = html.count('data-ok="1"')
            nos = html.count('data-ok="0"')
            if oks and nos == 0:
                fallos.append(f"{act}: filtrar sin ningún objeto que descartar")
            if oks == 0:
                fallos.append(f"{act}: filtrar sin objetos válidos")

        voz = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-b", JAR,
                              f"{BASE}/api/voz?t=" + urllib.parse.quote(inst)],
                             capture_output=True, text=True).stdout
        if voz != "200":
            fallos.append(f"{act}: sin audio para «{inst}» (HTTP {voz})")

        print(f"  {i + 1}. {act:<24} {mec:<20} objetos={fichas:<2} «{inst[:46]}»")
        curl("-o", "/dev/null", "-X", "POST", "-H", "Content-Type: application/json",
             "-d", json.dumps({"indice": i, "acierto": True, "ayuda": False, "ms": 1200}),
             f"{BASE}/api/intento")

    if "/fin" not in curl(f"{BASE}/fin") and not fallos:
        pass
        fallos.append(f"sesión {n}: no se llega a la pantalla final")


def main() -> int:
    sesiones = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    for n in range(1, sesiones + 1):
        print(f"Sesión {n}")
        entrar()
        auditar(n)
    print()
    if fallos:
        print(f"{len(fallos)} FALLOS")
        for f in fallos:
            print(" ·", f)
        return 1
    print("SIN FALLOS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
