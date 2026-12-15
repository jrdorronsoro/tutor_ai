#!/usr/bin/env python3
"""Prueba de avance: completar un paso tiene que cargar el siguiente.

Simula la red mala bloqueando /api/voz (promesa que nunca resuelve) y
comprobando que la escena avanza igual. Antes, `exito()` esperaba a la voz
y la pantalla se quedaba en el mismo paso para siempre.

Uso: probar_avance.py [--base http://127.0.0.1:8033] [--clave pruebas-visuales]
"""
import argparse
import asyncio
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import http.cookiejar

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_navegador as qa  # noqa: E402
import websockets  # noqa: E402


def entrar(base, clave):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    datos = urllib.parse.urlencode({"clave": clave}).encode()
    op.open(base + "/entrar", datos, timeout=20).read()
    for c in cj:
        return c.name, c.value
    raise SystemExit("sin cookie")


RESOLVER = r"""(async () => {
  const espera = ms => new Promise(r => setTimeout(r, ms));
  const idx = () => (document.querySelector('#escena') || {dataset: {}}).dataset.indice;
  const antes = idx();
  const fin = () => location.pathname.indexOf('/fin') === 0 || idx() !== antes;
  const toca = el => { el.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerType: 'touch'})); el.click(); };
  const okBtn = () => document.querySelector('#opciones button[data-ok="1"]');
  const okFicha = () => document.querySelector('.ficha[data-ok="1"]');
  if (okBtn()) { for (let k = 0; k < 10 && !fin(); k += 1) { const o = okBtn(); if (!o) break; toca(o); await espera(420); } }
  else if (okFicha()) { while (!fin()) { const f = okFicha(); if (!f) break; toca(f); await espera(380); } }
  else if (document.querySelector('.plato')) {
    const platos = [...document.querySelectorAll('.plato')]; let n = 0;
    while (!fin()) { const f = document.querySelector('.ficha.arrastrable'); if (!f) break;
      toca(f); await espera(120); toca(platos[n % 2]); n += 1; await espera(300); }
  }
  const t0 = Date.now();
  while (!fin() && Date.now() - t0 < 9000) await espera(150);
  return JSON.stringify({antes, despues: idx(), avanzo: fin(), ms: Date.now() - t0});
})()"""


async def main(base, clave):
    nombre, valor = entrar(base, clave)
    proc = qa.arrancar()
    ok = True
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{qa.PUERTO_CDP}/json/new?about:blank", method="PUT")
        d = json.loads(urllib.request.urlopen(req, timeout=10).read())
        async with websockets.connect(d["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
            c = qa.CDP(ws)
            await c.cmd("Runtime.enable")
            await c.cmd("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
            await c.cmd("Network.setCookie", name=nombre, value=valor, domain="127.0.0.1", path="/", httpOnly=True)
            await c.cmd("Page.navigate", url=base + "/v2")
            await asyncio.sleep(2.0)
            await c.js("(() => { const o = document.querySelector('.orbe'); if (o) o.click(); })()")
            await asyncio.sleep(1.5)
            # La voz se cuelga a propósito: fetch que nunca resuelve.
            await c.js("""(() => { const f = window.fetch; window.fetch = (u, o) => String(u).includes('/api/voz') ? new Promise(() => {}) : f(u, o); return true; })()""")
            r = json.loads(await c.js(RESOLVER) or "{}")
            print("voz_colgada:", r)
            ok = ok and bool(r.get("avanzo"))
            # salud del servidor: la fase 1 tiene que figurar completada
            await asyncio.sleep(0.6)
            s = json.loads(await c.js("fetch('/api/salud').then(r => r.text())") or "{}")
            print("salud:", {k: s.get(k) for k in ("sesion", "completados", "colgadas")})
            p1 = (s.get("pasos") or [{}])[0]
            print("paso1:", p1)
            ok = ok and bool(p1.get("completado"))
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except Exception:
            proc.kill()
    print("AVANCE OK" if ok else "AVANCE FALLA")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8033")
    ap.add_argument("--clave", default="pruebas-visuales")
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.base, a.clave)))
