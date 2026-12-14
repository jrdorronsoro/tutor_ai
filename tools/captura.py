#!/usr/bin/env python3
"""Captura una página en un Chrome headless propio, sin el proxy del navegador
compartido (que mapea todos los nombres a NOTFOUND y no deja ver localhost).

Uso: shot.py <url> <salida.png> [--ancho 390] [--alto 844] [--js "…"] [--espera 2]
"""
import asyncio
import base64
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

import websockets

CHROME = os.path.expanduser("~/.hermes/tools/chromium-1248/chrome-linux64/chrome")
PUERTO = 9444


def arrancar():
    perfil = tempfile.mkdtemp(prefix="shot-perfil-")
    proc = subprocess.Popen(
        [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
         f"--remote-debugging-port={PUERTO}", f"--user-data-dir={perfil}",
         "--window-size=390,844", "--lang=es-ES", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        env={**os.environ, "FONTCONFIG_FILE": os.path.expanduser("~/.config/fontconfig/fonts.conf")})
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PUERTO}/json/version", timeout=1).read()
            return proc
        except Exception:
            time.sleep(0.25)
    raise SystemExit("chrome no arrancó")


class CDP:
    def __init__(self, ws):
        self.ws = ws
        self.n = 0

    async def cmd(self, metodo, **params):
        self.n += 1
        ident = self.n
        await self.ws.send(json.dumps({"id": ident, "method": metodo, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == ident:
                if "error" in msg:
                    raise RuntimeError(f"{metodo}: {msg['error']}")
                return msg.get("result", {})


async def capturar(url, salida, ancho, alto, guion, espera, espera_js):
    proc = arrancar()
    try:
        # Chrome nuevo pide PUT para abrir pestaña por CDP.
        peticion = urllib.request.Request(
            f"http://127.0.0.1:{PUERTO}/json/new?about:blank", method="PUT")
        destino = json.loads(urllib.request.urlopen(peticion).read())
        async with websockets.connect(destino["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
            c = CDP(ws)
            await c.cmd("Page.enable")
            await c.cmd("Runtime.enable")
            await c.cmd("Emulation.setDeviceMetricsOverride", width=ancho, height=alto,
                        deviceScaleFactor=2, mobile=True)
            await c.cmd("Page.navigate", url=url)
            await asyncio.sleep(espera)
            if guion:
                r = await c.cmd("Runtime.evaluate", expression=guion, awaitPromise=True,
                                returnByValue=True)
                print("guion:", json.dumps(r.get("result", {}).get("value"), ensure_ascii=False)[:400])
            await asyncio.sleep(espera_js)
            info = await c.cmd("Runtime.evaluate", expression="""(() => JSON.stringify({
                alto: document.documentElement.scrollHeight,
                ventana: window.innerHeight,
                ancho: document.documentElement.scrollWidth,
                imgs: [...document.images].map(i => [i.src.split('/').pop(), i.naturalWidth]),
            }))()""", returnByValue=True)
            print("medidas:", info.get("result", {}).get("value"))
            shot = await c.cmd("Page.captureScreenshot", format="png", captureBeyondViewport=False)
            open(salida, "wb").write(base64.b64decode(shot["data"]))
            print("guardado:", salida)
    finally:
                # Chrome deja hijos (renderers, gpu, zygote) si se mata solo al padre:
        # se mata el grupo entero o quedan decenas de procesos comiendo memoria.
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    url, salida = sys.argv[1], sys.argv[2]
    ancho, alto, guion, espera, espera_js = 390, 844, "", 2.5, 1.5
    args = sys.argv[3:]
    for i, a in enumerate(args):
        if a == "--ancho": ancho = int(args[i+1])
        if a == "--alto": alto = int(args[i+1])
        if a == "--js": guion = args[i+1]
        if a == "--espera": espera = float(args[i+1])
        if a == "--espera-js": espera_js = float(args[i+1])
    asyncio.run(capturar(url, salida, ancho, alto, guion, espera, espera_js))
