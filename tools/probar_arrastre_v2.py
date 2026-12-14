#!/usr/bin/env python3
"""Prueba el arrastre real de v2 con eventos de ratón por CDP.

Uso: probar_arrastre_v2.py --cookie "tutor_sesion=..." [--base http://127.0.0.1:8033]
     [--actividad act-de3-casa-galletas]   (sesión de un solo paso)
"""
import argparse
import asyncio
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_navegador as qa  # noqa: E402


async def raton(c, tipo, x, y):
    await c.cmd("Input.dispatchMouseEvent", type=tipo, x=x, y=y,
                button="left" if tipo != "mouseMoved" else "none",
                buttons=1 if tipo != "mouseReleased" else 0, clickCount=1)


async def main(base, cookie, actividad):
    if actividad:
        import subprocess
        r = subprocess.run(["sg", "docker", "-c",
                            f"docker exec tutor-test python3 /tmp/forzar_sesion.py {actividad} 1"],
                           capture_output=True, text=True)
        salida = [x for x in r.stdout.strip().splitlines() if x.startswith("{")]
        if not salida:
            raise SystemExit("no pude forzar sesión: " + r.stdout + r.stderr)
        info = json.loads(salida[-1])
        cookie = "tutor_sesion=" + info["cookie"]
        print("sesión forzada", info["sid"], "actividad", actividad)
    nombre, _, valor = cookie.partition("=")
    proc = qa.arrancar()
    try:
        peticion = urllib.request.Request(f"http://127.0.0.1:{qa.PUERTO_CDP}/json/new?about:blank", method="PUT")
        destino = json.loads(urllib.request.urlopen(peticion).read())
        import websockets
        async with websockets.connect(destino["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
            c = qa.CDP(ws)
            await c.cmd("Page.enable")
            await c.cmd("Network.enable")
            await c.cmd("Emulation.setDeviceMetricsOverride", width=390, height=844,
                        deviceScaleFactor=1, mobile=True)
            await c.cmd("Network.setCookie", name=nombre, value=valor, domain="127.0.0.1", path="/", httpOnly=True)
            await c.cmd("Page.navigate", url=base + "/v2")
            await asyncio.sleep(2.0)
            await c.cmd("Emulation.setDeviceMetricsOverride", width=390, height=844,
                        deviceScaleFactor=1, mobile=True)
            await c.js("(() => { document.querySelector('.orbe')?.click(); })()")
            await asyncio.sleep(1.8)

            # cuantos destinos hay y cuantas fichas
            info = json.loads(await c.js("""(() => JSON.stringify({
                destinos: [...document.querySelectorAll('[data-destino]')].map(d => {
                    const r = d.getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; }),
                fichas: [...document.querySelectorAll('.tablero .ficha')].map(f => {
                    const r = f.getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; }),
                titulo: (document.querySelector('.escena') || {dataset: {}}).dataset.actividad || '' }))()"""))
            print("destinos:", len(info["destinos"]), "fichas:", len(info["fichas"]), info["titulo"])
            if not info["fichas"] or not info["destinos"]:
                raise SystemExit("esta pantalla no tiene arrastre")

            await c.js("""(() => { window.__p = []; ['pointerdown','pointermove','pointerup','touchstart','mousedown','mouseup','click'].forEach(t =>
                document.addEventListener(t, e => window.__p.push([t, e.target.className || e.target.tagName, Math.round(e.clientX||0), Math.round(e.clientY||0)]), true)); })()""")
            # arrastrar cada ficha VÁLIDA (las que llevan data-ok) al primer destino
            ok = json.loads(await c.js("""(() => JSON.stringify([...document.querySelectorAll('.tablero .ficha')]
                .filter(f => f.dataset.ok === '1').length))()"""))
            cuantas = ok if ok else len(info["fichas"])
            print("fichas a arrastrar:", cuantas)
            for k in range(cuantas):
                sel_f = ('.tablero .ficha[data-ok="1"]' if ok else '.tablero .ficha')
                pts = json.loads(await c.js(f"""(() => {{ const f = document.querySelector('{sel_f}');
                    if (!f) return 'null'; const r = f.getBoundingClientRect();
                    const ds = [...document.querySelectorAll('[data-destino]')];
                    const d = ds[{k} % ds.length].getBoundingClientRect();
                    return JSON.stringify([r.left + r.width/2, r.top + r.height/2, d.left + d.width/2, d.top + d.height/2]); }})()""") or "null")
                if not pts or pts == "null":
                    break
                x0, y0, x1, y1 = pts
                await raton(c, "mousePressed", x0, y0)
                for i in range(1, 11):
                    await raton(c, "mouseMoved", x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * i / 10)
                    await asyncio.sleep(0.02)
                await raton(c, "mouseReleased", x1, y1)
                await asyncio.sleep(0.5)
                estado = await c.js("""(() => JSON.stringify({en_caja: document.querySelectorAll('[data-destino] .dentro img').length,
                    quedan: document.querySelectorAll('.tablero .ficha[data-ok="1"]').length}))()""")
                print("  soltada", k + 1, estado)
            await asyncio.sleep(9.5)
            final = await c.js("(() => JSON.stringify({href: location.pathname, idx: (document.querySelector('.escena')||{dataset:{}}).dataset.indice || null}))()")
            print("final:", final)
            print("eventos:", (await c.js("JSON.stringify((window.__p||[]).slice(0,14))"))[:900])
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8033")
    ap.add_argument("--cookie", default="")
    ap.add_argument("--actividad", default="act-de10-super-capas")
    a = ap.parse_args()
    asyncio.run(main(a.base, a.cookie, a.actividad))
