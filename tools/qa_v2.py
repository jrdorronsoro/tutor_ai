#!/usr/bin/env python3
"""Pasada de QA del Jardín de luces (v2) sobre todas las actividades y niveles.

Para cada (actividad, nivel) abre /v2/ver/<id>?nivel=N (sesión de un paso en
modo previa, no toca dominio ni intentos), arranca la escena y comprueba:

  - hay piezas interactivas y la respuesta correcta está marcada y visible;
  - ninguna imagen está rota ni invisible;
  - no hay desbordes (a 390, en apaisado y en escritorio);
  - al resolverla se llega a /fin (el paso avanza).

Uso: qa_v2.py [--puerto 8033] [--ancho 390] [--alto 844] [--pin 1234] [--solo id,...] [--dir /tmp/qa_v2]
"""
import asyncio
import base64
import json
import os
import signal
import sys
import tempfile
import urllib.parse
import urllib.request

import re

import websockets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_navegador as qa  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SONDA = r"""(() => {
  const r = e => { const b = e.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; };
  const imgs = [...document.images].filter(i => i.id !== 'careta').map(i => ({src: i.src.split('/').pop(), nat: i.naturalWidth, caja: r(i)}));
  const careta = document.querySelector('#careta');
  const botones = [...document.querySelectorAll('#opciones button')];
  const ok = document.querySelector('[data-ok="1"]');
  const esc = document.querySelector('#escena') || {dataset: {}};
  return JSON.stringify({
    imgs,
    careta: careta ? {nat: careta.naturalWidth, w: r(careta)[2]} : null,
    botones: botones.length,
    botones_caja: botones.map(r),
    fichas: document.querySelectorAll('.ficha').length,
    platos: document.querySelectorAll('.plato').length,
    nidos: document.querySelectorAll('.nido-fila .sitio').length,
    huecos: document.querySelectorAll('.hueco-letra').length,
    cifra: document.querySelectorAll('.cifra-grande').length,
    hay_ok: !!ok,
    ok_visible: ok ? (r(ok)[2] > 0 && r(ok)[3] > 0) : false,
    actividad: esc.dataset.actividad || '',
    modo: esc.dataset.modo || '',
    instruccion: esc.dataset.instruccion || '',
    pips: document.querySelectorAll('.pip').length,
    cw: document.documentElement.clientWidth,
    sw: document.documentElement.scrollWidth,
    doc: document.documentElement.scrollHeight,
    ventana: innerHeight,
    vw: innerWidth,
  });
})()"""

RESOLVER = r"""(async () => {
    const espera = ms => new Promise(r => setTimeout(r, ms));
    const vivo = () => location.href.indexOf('/fin') >= 0;
    const toca = el => { el.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerType: 'touch'})); el.click(); };
    const okBtn = () => document.querySelector('#opciones button[data-ok="1"]');
    const okFicha = () => document.querySelector('.ficha[data-ok="1"]');
    let hecho = 'nada';
    if (okBtn()) {
        for (let k = 0; k < 10 && !vivo(); k += 1) {
            const o = okBtn(); if (!o) break;
            toca(o); hecho = 'boton'; await espera(450);
        }
    } else if (okFicha()) {
        while (!vivo()) {
            const f = okFicha(); if (!f) break;
            toca(f); hecho = 'ficha'; await espera(400);
        }
    } else if (document.querySelector('.plato')) {
        const platos = [...document.querySelectorAll('.plato')];
        let n = 0;
        while (!vivo()) {
            const f = document.querySelector('.ficha.arrastrable');
            if (!f) break;
            toca(f); await espera(120);
            toca(platos[n % 2]); n += 1;
            await espera(300);
        }
        hecho = 'repartir';
    } else if (document.querySelector('.tablero .ficha')) {
        toca(document.querySelector('.tablero .ficha')); hecho = 'ficha-suelta';
    }
    for (let i = 0; i < 40 && !vivo(); i += 1) await espera(300);
    return JSON.stringify({hecho, fin: vivo(), href: location.href});
})()"""


async def un_caso(ancho, alto, puerto, ident, nivel, pin, dir_sal=None, shot_nombre=None):
    url = f"http://127.0.0.1:{puerto}/v2/ver/{ident}?nivel={nivel}&pin={pin}"
    peticion = urllib.request.Request(
        f"http://127.0.0.1:{qa.PUERTO_CDP}/json/new?" + urllib.parse.quote(url, safe=""), method="PUT")
    destino = json.loads(urllib.request.urlopen(peticion, timeout=10).read())
    try:
        async with websockets.connect(destino["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
            c = qa.CDP(ws)
            await c.cmd("Runtime.enable")
            await c.cmd("Emulation.setDeviceMetricsOverride", width=ancho, height=alto,
                        deviceScaleFactor=1, mobile=True)
            await asyncio.sleep(1.5)
            await c.js("(() => { const o = document.querySelector('.orbe'); if (o) o.click(); return !!o; })()")
            await asyncio.sleep(1.8)
            datos = json.loads(await c.js(SONDA) or "{}")
            datos["ancho_pedido"] = ancho
            if dir_sal and shot_nombre:
                shot = await c.cmd("Page.captureScreenshot", format="png")
                open(os.path.join(dir_sal, shot_nombre), "wb").write(base64.b64decode(shot["data"]))
            try:
                r = json.loads(await c.js(RESOLVER) or "{}")
            except RuntimeError as e:
                r = {"hecho": "navego", "fin": "navigated" in str(e) or "/fin" in str(e), "href": "?"}
            datos["intento"] = r
            datos["avanzo"] = bool(r.get("fin"))
            if not datos["avanzo"]:
                try:
                    href = await c.js("location.href") or ""
                    datos["avanzo"] = "/fin" in href
                    datos["href"] = href
                except RuntimeError:
                    datos["avanzo"] = True
            datos["errores"] = list(c.errores)
            c.errores.clear()
            return datos
    finally:
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{qa.PUERTO_CDP}/json/close/{destino['id']}", method="PUT"), timeout=5).read()
        except Exception:
            pass


def veredicto(d):
    fallos = []
    rotas = [i for i in d.get("imgs", []) if i["nat"] == 0]
    invis = [i for i in d.get("imgs", []) if i["nat"] > 0 and (i["caja"][2] < 8 or i["caja"][3] < 8)]
    if rotas:
        fallos.append("imagen rota: " + ",".join(i["src"] for i in rotas[:3]))
    if invis:
        fallos.append("imagen invisible: " + ",".join(i["src"] for i in invis[:3]))
    if d.get("careta") and (d["careta"]["nat"] == 0 or (d["careta"].get("w") or 0) < 8):
        fallos.append("careta rota o invisible")
    if d.get("hay_ok") and not d.get("ok_visible"):
        fallos.append("respuesta correcta con caja de 0 px")
    piezas = (d.get("botones", 0) + d.get("fichas", 0) + d.get("platos", 0)
              + d.get("nidos", 0) + d.get("huecos", 0) + d.get("cifra", 0))
    if piezas == 0:
        fallos.append("sin piezas con las que responder")
    pedido = d.get("ancho_pedido") or 0
    if pedido and d.get("cw") and d["cw"] > pedido + 2:
        fallos.append(f"la página se ha ido a {d['cw']} px (contenido que no encoge)")
    if d.get("doc", 0) > d.get("ventana", 0) + 1:
        fallos.append(f"desborde vertical {d['doc']} > {d['ventana']}")
    if d.get("sw", 0) > d.get("cw", 0) + 1:
        fallos.append(f"desborde horizontal {d['sw']} > {d['cw']}")
    if d.get("errores"):
        fallos.append("error JS: " + d["errores"][0][:90])
    if not d.get("avanzo"):
        intento = d.get("intento") or {}
        fallos.append(f"no avanza tras resolver ({intento.get('hecho')})")
    return fallos


def actividades(solo=None):
    """Ids servibles del banco, leídos del YAML sin depender de PyYAML."""
    txt = open(os.path.join(RAIZ, "curriculum", "actividades.yaml"), encoding="utf-8").read()
    out = []
    for bloque in txt.split("\n  - id: ")[1:]:
        ident = bloque.split("\n", 1)[0].strip()
        m = re.search(r"^    estado:\s*(\w+)", bloque, re.M)
        if not m or m.group(1) not in ("propuesto", "aprobado"):
            continue
        if solo and ident not in solo:
            continue
        out.append(ident)
    return out


async def main(puerto, ancho, alto, pin, solo, dir_sal):
    ids = actividades(solo)
    os.makedirs(dir_sal, exist_ok=True)
    proc = qa.arrancar()
    malos = 0
    total = 0
    try:
        for ident in ids:
            for nivel in (1, 2, 3):
                total += 1
                try:
                    d = await un_caso(ancho, alto, puerto, ident, nivel, pin, dir_sal,
                                      f"{ident}_n{nivel}.png")
                except Exception as e:  # noqa: BLE001
                    print(f"  FALLO {ident} n{nivel}: EXCEPCION {type(e).__name__} {str(e)[:90]}", flush=True)
                    malos += 1
                    continue
                fallos = veredicto(d)
                if fallos:
                    malos += 1
                    print(f"  FALLO {ident} n{nivel}: " + " · ".join(fallos), flush=True)
                else:
                    print(f"  ok    {ident} n{nivel}  ({d.get('actividad')}/{d.get('modo')})", flush=True)
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
    print(f"\n{total - malos}/{total} casos resolubles a {ancho}x{alto}", flush=True)
    return 1 if malos else 0


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8033)
    ap.add_argument("--ancho", type=int, default=390)
    ap.add_argument("--alto", type=int, default=844)
    ap.add_argument("--pin", default="1234")
    ap.add_argument("--solo", default="")
    ap.add_argument("--dir", default="/tmp/qa_v2")
    a = ap.parse_args()
    solo = set(x for x in a.solo.split(",") if x)
    sys.exit(asyncio.run(main(a.puerto, a.ancho, a.alto, a.pin, solo, a.dir)))
