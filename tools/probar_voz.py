#!/usr/bin/env python3
"""Prueba de fluidez de la voz: juega rápido con audio de verdad y revisa el log.

El navegador de pruebas normal no reproduce audio (el AudioContext se queda
suspendido), así que el QA no oye solapes ni huecos. Este script arranca un
Chrome con la política de autoplay relajada, contesta rápido encadenando
pasos y luego lee del log del servidor los eventos `[voz]` que manda el
cliente (vozEvento → POST /api/log): comprueba que no hay dos frases sonando a
la vez, que los cortes son los previstos y mide el hueco entre frases y la
latencia de descarga de cada una.

Uso: probar_voz.py [--base http://127.0.0.1:8033] [--clave pruebas-visuales]
                   [--pasos 8] [--contenedor tutor-test]
"""
import argparse
import asyncio
import http.cookiejar
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_navegador as qa  # noqa: E402
import websockets  # noqa: E402

PUERTO = 9456
CHROME = getattr(qa, "CHROME", "/usr/bin/google-chrome")


def arrancar():
    perfil = tempfile.mkdtemp(prefix="voz-perfil-")
    proc = subprocess.Popen(
        [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
         "--autoplay-policy=no-user-gesture-required",
         f"--remote-debugging-port={PUERTO}", f"--user-data-dir={perfil}",
         "--lang=es-ES", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=open("/tmp/chrome_voz.log", "w"), start_new_session=True,
        env={**os.environ, "FONTCONFIG_FILE": os.path.expanduser("~/.config/fontconfig/fonts.conf")})
    for _ in range(80):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PUERTO}/json/version", timeout=1).read()
            return proc
        except Exception:
            time.sleep(0.25)
    raise SystemExit("chrome no arrancó")


def entrar(base, clave):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    datos = urllib.parse.urlencode({"clave": clave}).encode()
    op.open(base + "/entrar", datos, timeout=20).read()
    for c in cj:
        return c.name, c.value
    raise SystemExit("sin cookie")


# Contesta lo que haya en pantalla sin esperar a la voz (respuesta rápida).
RESOLVER = r"""(async () => {
  const espera = ms => new Promise(r => setTimeout(r, ms));
  const idx = () => (document.querySelector('#escena') || {dataset: {}}).dataset.indice;
  const antes = idx();
  const fin = () => location.pathname.indexOf('/fin') === 0 || idx() !== antes;
  const toca = el => el.click();
  const okBtn = () => document.querySelector('#opciones button[data-ok="1"]');
  const okFicha = () => document.querySelector('.ficha[data-ok="1"]');
  if (okBtn()) { for (let k = 0; k < 10 && !fin(); k += 1) { const o = okBtn(); if (!o) break; toca(o); await espera(350); } }
  else if (okFicha()) { while (!fin()) { const f = okFicha(); if (!f) break; toca(f); await espera(300); } }
  else if (document.querySelector('.plato')) {
    const platos = [...document.querySelectorAll('.plato')]; let n = 0;
    while (!fin()) { const f = document.querySelector('.ficha.arrastrable'); if (!f) break;
      toca(f); await espera(100); toca(platos[n % 2]); n += 1; await espera(250); }
  }
  const t0 = Date.now();
  while (!fin() && Date.now() - t0 < 12000) await espera(100);
  return JSON.stringify({antes, fin: fin()});
})()"""


def leer_log(contenedor, desde):
    r = subprocess.run(["sg", "docker", "-c", f"docker logs --since {desde} {contenedor} 2>&1"],
                       capture_output=True, text=True, timeout=60)
    eventos = []
    for linea in r.stdout.splitlines():
        k = linea.find("[voz] ")
        if k >= 0:
            try:
                eventos.append(json.loads(linea[k + 6:]))
            except Exception:
                pass
    return eventos


def analizar(eventos, solo_ultimo=False):
    """Devuelve (solapes, cortes, huecos, bajadas, errores)."""
    solapes, cortes, huecos, bajadas, errores = [], {}, [], [], []
    sonando = None
    for ev in eventos:
        t = ev.get("tipo")
        if t == "suena":
            if sonando:
                solapes.append((sonando.get("texto"), ev.get("texto")))
            sonando = ev
        elif t == "fin":
            if ev.get("r") == "ok" and sonando:
                pass
            sonando = None
        elif t == "corte":
            cortes[ev.get("motivo")] = cortes.get(ev.get("motivo"), 0) + 1
            if sonando:
                huecos.append(("cortada", sonando.get("texto"), ev.get("sonaba")))
            sonando = None
            continue
        elif t == "error":
            errores.append(ev)
        elif t == "baja":
            if isinstance(ev.get("ms"), (int, float)):
                bajadas.append((ev.get("texto"), ev["ms"]))
        # hueco entre el fin de una frase y el arranque de la siguiente
        if t == "suena" and huecos is not None:
            fin_prev = None
            for k in range(len(huecos) - 1, -1, -1):
                pass
    # Segunda pasada para huecos: entre un fin(ok) y el siguiente suena en la misma cola
    ult_fin = None
    ult_turno = None
    for ev in eventos:
        t = ev.get("tipo")
        if t == "fin" and ev.get("r") == "ok":
            ult_fin = ev
        elif t == "corte":
            ult_fin = None
        elif t == "suena":
            if ult_fin is not None:
                huecos.append((ev.get("origen"), round(ev.get("t", 0) - ult_fin.get("t", 0))))
            ult_fin = None
    return solapes, cortes, huecos, bajadas, errores


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8033")
    ap.add_argument("--clave", default="pruebas-visuales")
    ap.add_argument("--pasos", type=int, default=8)
    ap.add_argument("--contenedor", default="tutor-test")
    args = ap.parse_args()
    nombre, valor = entrar(args.base, args.clave)
    proc = arrancar()
    desde = int(time.time()) - 1
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{PUERTO}/json/new?about:blank", method="PUT")
        d = json.loads(urllib.request.urlopen(req, timeout=10).read())
        async with websockets.connect(d["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
            c = qa.CDP(ws)
            await c.cmd("Runtime.enable")
            await c.cmd("Emulation.setDeviceMetricsOverride", width=390, height=844,
                        deviceScaleFactor=1, mobile=True)
            await c.cmd("Network.setCookie", name=nombre, value=valor, domain="127.0.0.1",
                        path="/", httpOnly=True)
            await c.cmd("Page.navigate", url=args.base + "/v2")
            await asyncio.sleep(2.0)
            await c.js("(() => { const o = document.querySelector('.orbe'); if (o) o.click(); })()")
            await asyncio.sleep(2.2)
            estado = await c.js("(() => ({ctx: (window.AudioContext ? 'sí' : 'no')}))()")
            for k in range(args.pasos):
                try:
                    r = json.loads(await c.js(RESOLVER) or "{}")
                except Exception:
                    print(f"paso {k + 1}: se acabó la sesión (/fin)", flush=True)
                    break
                print(f"paso {k + 1}: {r}", flush=True)
                if not r.get("fin"):
                    break
                await asyncio.sleep(0.2)
        await asyncio.sleep(1.5)
        eventos = leer_log(args.contenedor, desde)
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), 15)
        except Exception:
            pass
    print(f"eventos de voz: {len(eventos)}")
    solapes, cortes, huecos, bajadas, errores = analizar(eventos)
    print("solapes:", len(solapes), solapes[:3])
    print("cortes:", cortes)
    print("errores:", len(errores), errores[:2])
    h = [v for v in huecos if isinstance(v[1], int) and (v[0] == "cache" or v[0] == "red")]
    if h:
        print("huecos (fin→suena) ms: cache", [v[1] for v in h if v[0] == "cache"][:10],
              "red", [v[1] for v in h if v[0] == "red"][:10])
    if bajadas:
        ms = [b[1] for b in bajadas]
        print(f"bajadas (TTS): n={len(ms)} mediana={int(statistics.median(ms))} max={max(ms)} ms")
    tipos = {}
    for ev in eventos:
        tipos[ev.get("tipo")] = tipos.get(ev.get("tipo"), 0) + 1
    print("tipos:", tipos)
    mal = (len(solapes) > 0 or len(errores) > 0)
    print("VOZ", "MAL" if mal else "OK")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
