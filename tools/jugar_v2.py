#!/usr/bin/env python3
"""Juega una sesión completa en el front-end v2 (Jardín de luces).

Uso: jugar_v2.py --base http://127.0.0.1:8033 --clave … [--dir /tmp/sesion_v2]
"""
import argparse
import asyncio
import base64
import http.cookiejar
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_navegador as qa  # noqa: E402


def entrar(base, clave):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    datos = urllib.parse.urlencode({"clave": clave}).encode()
    op.open(base + "/entrar", datos, timeout=20).read()
    for c in cj:
        return c.name, c.value
    raise SystemExit("no me dieron cookie")


RESOLVER = r"""(async () => {
    const espera = ms => new Promise(r => setTimeout(r, ms));
    const indice = () => (document.querySelector('.escena') || {dataset: {}}).dataset.indice;
    const antes = indice();
    const vivo = () => location.href.indexOf('/fin') >= 0 || indice() !== antes;
    const toca = el => { el.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerType: 'touch'})); el.click(); };
    let hecho = 'nada';
    const okBtn = () => document.querySelector('#opciones button[data-ok="1"]');
    const okFicha = () => document.querySelector('.ficha[data-ok="1"]');
    if (okBtn()) {
        for (let k = 0; k < 8 && !vivo(); k += 1) {
            const o = okBtn(); if (!o) break;
            toca(o); hecho = 'opcion'; await espera(500);
        }
    } else if (okFicha()) {
        while (!vivo()) {
            const f = okFicha(); if (!f) break;
            toca(f); hecho = 'ficha'; await espera(450);
        }
    } else if (document.querySelector('.plato')) {
        const platos = [...document.querySelectorAll('.plato')];
        let n = 0;
        while (!vivo()) {
            const f = document.querySelector('.ficha.arrastrable');
            if (!f) break;
            toca(f); await espera(150);
            toca(platos[n % 2]); n += 1;
            await espera(350);
        }
        hecho = 'repartir';
    } else {
        const f = document.querySelector('.tablero .ficha');
        if (f) { toca(f); hecho = 'ficha-suelta'; }
    }
    for (let i = 0; i < 60 && !vivo(); i += 1) await espera(300);
    return JSON.stringify({hecho, antes, despues: indice(), fin: location.href.indexOf('/fin') >= 0});
})()"""

INFO = r"""(() => { const e = document.querySelector('.escena');
  if (location.pathname.indexOf('/fin') === 0 || !e) return JSON.stringify({fin: location.href});
  return JSON.stringify({indice: e.dataset.indice, actividad: e.dataset.actividad,
    modo: e.dataset.modo || '', instruccion: e.dataset.instruccion || '',
    doc: document.documentElement.scrollHeight, ventana: innerHeight,
    cw: document.documentElement.clientWidth, sw: document.documentElement.scrollWidth,
    pips: document.querySelectorAll('.pip').length}); })()"""


async def jugar(base, clave, dir_sal):
    nombre, valor = entrar(base, clave)
    os.makedirs(dir_sal, exist_ok=True)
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
            await c.cmd("Network.setCookie", name=nombre, value=valor,
                        domain="127.0.0.1", path="/", httpOnly=True)
            await c.cmd("Page.navigate", url=base + "/v2")
            await asyncio.sleep(2.0)
            await c.cmd("Emulation.setDeviceMetricsOverride", width=390, height=844,
                        deviceScaleFactor=1, mobile=True)
            await c.js("(() => { const o = document.querySelector('.orbe'); if (o) o.click(); return !!o; })()")
            await asyncio.sleep(1.8)
            for n in range(1, 24):
                info = json.loads(await c.js(INFO) or "{}")
                if "fin" in info:
                    break
                print(f"paso {n} [{info.get('actividad')}/{info.get('modo')}] "
                      f"· doc {info.get('doc')}/{info.get('ventana')} · sw {info.get('sw')}/{info.get('cw')}", flush=True)
                if info.get("doc", 0) > info.get("ventana", 0) + 1 or info.get("sw", 0) > info.get("cw", 0) + 1:
                    print("   DESBORDE", flush=True)
                shot = await c.cmd("Page.captureScreenshot", format="png")
                open(os.path.join(dir_sal, f"paso_{n:02d}.png"), "wb").write(base64.b64decode(shot["data"]))
                try:
                    r = json.loads(await c.js(RESOLVER) or "{}")
                except RuntimeError as e:
                    r = {"fin": True, "hecho": "navegó"} if "navigated" in str(e) else {"error": str(e)[:120]}
                print(f"   {r.get('hecho')} {r.get('antes')}->{r.get('despues')} fin={r.get('fin')}", flush=True)
                if not r.get("fin") and r.get("antes") == r.get("despues"):
                    print("   NO AVANZA", flush=True)
                    break
                await asyncio.sleep(0.4)
            else:
                print("demasiados pasos", flush=True)
            print("fin:", await c.js("location.href"))
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8033")
    ap.add_argument("--clave", default="pruebas-visuales")
    ap.add_argument("--dir", default="/tmp/sesion_v2")
    a = ap.parse_args()
    asyncio.run(jugar(a.base, a.clave, a.dir))
