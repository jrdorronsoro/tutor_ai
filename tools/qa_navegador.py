#!/usr/bin/env python3
"""Pasada de QA sobre todas las actividades y sus niveles, en un navegador real.

Para cada (actividad, nivel) abre la vista previa, arranca la escena y comprueba
lo que el niño necesita para poder resolverla:

  - hay piezas interactivas (opciones, fichas, platos, hueco de arrastre);
  - existe la respuesta correcta marcada ([data-ok="1"] o ficha válida);
  - ninguna imagen está rota (naturalWidth 0) ni invisible (caja de 0 px);
  - no hay desbordamiento que deje las opciones fuera de la pantalla;
  - y, al resolverla, el paso avanza (en la vista previa, salta a /adulto).

Uso: qa_tutor.py [--puerto 8033] [--ancho 390] [--alto 844] [--pin 1234]
"""
import asyncio
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

import websockets

CHROME = os.path.expanduser("~/.hermes/tools/chromium-1248/chrome-linux64/chrome")
PUERTO_CDP = 9455

SONDA = r"""(() => {
  const r = e => { const b = e.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; };
  const imgs = [...document.images].map(i => ({src: i.src.split('/').pop(), nat: i.naturalWidth, caja: r(i)}));
  const botones = [...document.querySelectorAll('#opciones button, #numeros button')];
  const fichas = [...document.querySelectorAll('.ficha')];
  const platos = [...document.querySelectorAll('.plato')];
  const hueco = document.querySelector('.serie .hueco, .hueco');
  const ok = document.querySelector('[data-ok="1"]');
  return JSON.stringify({
    imgs,
    botones: botones.length,
    numeros: document.querySelectorAll('#numeros button').length,
    botones_caja: botones.map(r),
    fichas: fichas.length,
    fichas_ok: fichas.filter(f => f.dataset.ok === '1' || f.querySelector('[data-ok="1"]')).length,
    platos: platos.length,
    hueco: hueco ? r(hueco) : null,
    serie: [...document.querySelectorAll('.serie > *')].map(r),
    serie_scroll: (() => { const s = document.querySelector('.serie'); return s ? s.scrollWidth - s.clientWidth : 0; })(),
    hay_ok: !!ok,
    ok_visible: ok ? (r(ok)[2] > 0 && r(ok)[3] > 0) : false,
    vp: innerWidth,
    cw: document.documentElement.clientWidth,
    doc: document.documentElement.scrollHeight,
    ventana: innerHeight,
    ancho_doc: document.documentElement.scrollWidth,
    ventana_ancho: innerWidth,
    modo: ((document.querySelector('.zona') || {}).dataset || {}).modo || '',
    mecanica: ((document.querySelector('.escena') || {}).dataset || {}).mecanica || '',
    modo_escena: ((document.querySelector('.escena') || {}).dataset || {}).modo || '',
    estado: document.body.dataset.estado || '',
  });
})()"""


def arrancar():
    perfil = tempfile.mkdtemp(prefix="qa-perfil-")
    proc = subprocess.Popen(
        [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
         f"--remote-debugging-port={PUERTO_CDP}", f"--user-data-dir={perfil}",
         "--lang=es-ES", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=open("/tmp/chrome_qa.log", "w"), start_new_session=True,
        env={**os.environ, "FONTCONFIG_FILE": os.path.expanduser("~/.config/fontconfig/fonts.conf")})
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PUERTO_CDP}/json/version", timeout=1).read()
            return proc
        except Exception:
            time.sleep(0.25)
    raise SystemExit("chrome no arrancó")


class CDP:
    def __init__(self, ws):
        self.ws, self.n, self.errores = ws, 0, []

    async def cmd(self, metodo, **params):
        self.n += 1
        ident = self.n
        await self.ws.send(json.dumps({"id": ident, "method": metodo, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("method") == "Runtime.exceptionThrown":
                d = msg["params"]["exceptionDetails"]
                self.errores.append((d.get("text") or "") + " " + str((d.get("exception") or {}).get("description", ""))[:160])
            if msg.get("id") == ident:
                if "error" in msg:
                    raise RuntimeError(f"{metodo}: {msg['error']}")
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if r.get("exceptionDetails"):
            det = r["exceptionDetails"]
            texto = (det.get("exception") or {}).get("description") or det.get("text") or "?"
            self.errores.append("JS: " + str(texto)[:200])
        return r.get("result", {}).get("value")


async def caso(c, url, ancho, alto):
    await c.cmd("Emulation.setDeviceMetricsOverride", width=ancho, height=alto,
                deviceScaleFactor=1, mobile=True)
    # La tarjeta de inicio tapa la escena: se pulsa antes de medir nada.
    pulsado = await c.js("""(() => { const b = document.querySelector('#inicio button, .inicio button, #inicio button, #inicio');
        if (b) { b.click(); return true; } return false; })()""")
    await asyncio.sleep(1.6)
    datos = json.loads(await c.js(SONDA) or "{}")
    datos["inicio_pulsado"] = bool(pulsado)

    # Se intenta resolver según la mecánica: un botón, o colocar fichas una a una.
    # Si la página cambia durante la espera, el evaluate muere: eso *es* el avance.
    try:
        intento = await c.js("""(async () => {
        const espera = ms => new Promise(r => setTimeout(r, ms));
        const cuenta = () => ({
          fichas: document.querySelectorAll('.ficha').length,
          dentro: document.querySelectorAll('.caja .dentro img, .plato .dentro img').length,
          puestos: document.querySelectorAll('.hueco-letra .puesta').length,
        });
        const antes = cuenta();
        // Las respuestas numéricas viven en #numeros y las de elegir en #opciones.
        const ok = document.querySelector('#numeros button[data-ok="1"], #opciones button[data-ok="1"]');
        if (ok) {
          ok.click();
          for (let i = 0; i < 25; i += 1) {
            await espera(400);
            if (location.href.indexOf('/adulto') >= 0) return {tipo: 'boton', nav: true, antes, despues: cuenta()};
            if (cuenta().puestos > antes.puestos) return {tipo: 'boton-letra', nav: false, antes, despues: cuenta()};
          }
          return {tipo: 'boton', nav: false, antes, despues: cuenta()};
        }
        const z = document.querySelector('.zona') || {};
        // `.zona` puede no existir: sin esta guarda, `z.dataset.modo` revienta.
        const modo = ((z.dataset || {}).modo || '').toLowerCase();
        const esc = (document.querySelector('.escena') || {dataset: {}}).dataset;
        const mec = esc.mecanica || '';
        const modoEscena = esc.modo || '';
        let puestas = 0;
        // Contar y tocar: no hay destino ni opciones, se tocan TODOS los objetos
        // y al último la actividad se cierra sola.
        if (mec === 'contar-y-tocar') {
          for (const f of [...document.querySelectorAll('.ficha')]) {
            if (!f.isConnected) continue;
            f.click(); puestas += 1;
            await espera(500);
            if (location.href.indexOf('/adulto') >= 0) return {tipo: 'contar', nav: true, puestas, antes, despues: cuenta()};
          }
          return {tipo: 'contar', nav: false, puestas, antes, despues: cuenta()};
        }
        // Repartir: se toca la ficha (queda elegida) y luego el plato. Dos toques.
        if (modo === 'repartir' || modoEscena === 'repartir') {
          const platos = [...document.querySelectorAll('.plato')];
          for (const f of [...document.querySelectorAll('.ficha.arrastrable')]) {
            if (!f.parentNode) continue;
            f.click(); await espera(250);
            const p = platos[puestas % platos.length];
            if (p) { p.click(); puestas += 1; }
            await espera(700);
            if (location.href.indexOf('/adulto') >= 0) return {tipo: 'repartir', nav: true, puestas, antes, despues: cuenta()};
          }
          return {tipo: 'repartir', nav: cuenta().dentro > antes.dentro, puestas, antes, despues: cuenta()};
        }
        // Arrastrar a la caja: vale tocar la ficha válida (el arrastre fino falla
        // a los cuatro años, así que la app ofrece el toque).
        const validas = [...document.querySelectorAll('.ficha[data-ok="1"]')];
        const todas = validas.length ? validas : [...document.querySelectorAll('.ficha')];
        for (const f of todas) {
          f.click();
          puestas += 1;
          await espera(900);
          if (location.href.indexOf('/adulto') >= 0) return {tipo: 'ficha', nav: true, puestas, antes, despues: cuenta()};
          if (cuenta().dentro > antes.dentro) {
            // Una ficha ha entrado: si quedan más válidas se sigue.
            const quedan = [...document.querySelectorAll('.ficha[data-ok="1"]')].filter(x => x.isConnected);
            if (!quedan.length || puestas >= 8) return {tipo: 'ficha', nav: true, puestas, antes, despues: cuenta()};
          }
          if (puestas >= 8) break;
        }
        return {tipo: 'ficha', nav: false, puestas, antes, despues: cuenta()};
    })()""")
    except RuntimeError as e:
        intento = {"tipo": "navego", "nav": "navigated" in str(e)}
    datos["ancho_pedido"] = ancho
    datos["intento"] = intento
    datos["avanzo"] = bool(intento and intento.get("nav"))
    # Al resolver, la vista previa salta a /adulto: preguntar por location.href
    # después revienta con «target navigated». Ese error *es* la prueba.
    # En arrastre la escena avanza sin cambiar de página: no se puede pisar lo
    # que ya dijo el intento.
    try:
        datos["avanzo"] = bool(datos["avanzo"]) or "/adulto" in (await c.js("location.href") or "")
    except RuntimeError as e:
        datos["avanzo"] = bool(datos["avanzo"]) or "navigated" in str(e)
    datos["errores"] = list(c.errores)
    c.errores.clear()
    return datos


MECANICAS_RETIRADAS = {"trazo"}


def veredicto(d):
    """La regla que se comprueba depende de la mecánica: una actividad de arrastre
    no tiene «una respuesta correcta marcada» y darla por fallo sería ruido."""
    fallos = []
    rotas = [i for i in d.get("imgs", []) if i["nat"] == 0]
    invis = [i for i in d.get("imgs", []) if i["caja"][2] < 8 or i["caja"][3] < 8]
    if rotas:
        fallos.append("imagen rota: " + ",".join(i["src"] for i in rotas[:3]))
    if invis:
        fallos.append("imagen invisible: " + ",".join(i["src"] for i in invis[:3]))
    modo = ((d.get("modo") or "") + " " + (d.get("mecanica") or "")).lower()
    if any(m in modo for m in MECANICAS_RETIRADAS):
        return None        # retirada a propósito: no se cuenta como fallo
    if d.get("hay_ok") and not d.get("ok_visible"):
        fallos.append("respuesta correcta con caja de 0 px")
    if d.get("botones", 0) == 0 and d.get("fichas", 0) == 0 and d.get("platos", 0) == 0:
        fallos.append("sin piezas con las que responder")
    fuera = [c for c in d.get("serie", []) if c[0] < -1 or c[0] + c[2] > d.get("ventana_ancho", 99999) + 1]
    if fuera or d.get("serie_scroll", 0) > 1:
        fallos.append(f"serie cortada ({len(fuera)} piezas fuera, scroll {d.get('serie_scroll')} px)")
    # Si la página no encoge, el móvil amplía: innerWidth deja de ser el pedido y
    # todo se ve diminuto. `doc` y `ventana` crecen juntos y no lo delatan.
    # `innerWidth` incluye la barra de desplazamiento (+15): lo que delata que el
    # móvil ha ampliado la página es el ancho del documento, no el de la ventana.
    pedido = d.get("ancho_pedido") or 0
    if pedido and d.get("cw") and d["cw"] > pedido + 2:
        fallos.append(f"la página se ha ido a {d['cw']} px (contenido que no encoge)")
    if d.get("doc", 0) > d.get("ventana", 0) + 1:
        fallos.append(f"desborde vertical {d['doc']} > {d['ventana']}")
    if d.get("ancho_doc", 0) > d.get("ventana_ancho", 0) + 1:
        fallos.append(f"desborde horizontal {d['ancho_doc']} > {d['ventana_ancho']}")
    intento = d.get("intento") or {}
    # Con un solo botón correcto, resolver tiene que llevar al siguiente paso.
    if d.get("hay_ok") and intento.get("tipo") == "boton" and not d.get("avanzo"):
        fallos.append("el acierto no avanza en 10 s")
    if intento.get("tipo") == "ficha" and not d.get("avanzo"):
        fallos.append(f"la ficha no entra en el destino (probadas {intento.get('puestas')})")
    if d.get("errores"):
        fallos.append("error JS: " + d["errores"][0][:90])
    return fallos


async def un_caso(puerto, ancho, alto, ident, nivel, pin):
    """Un objetivo nuevo por caso: reutilizar el mismo target con navegaciones
    encadenadas acaba en «Inspected target navigated or closed» y tumba el socket."""
    url = f"http://127.0.0.1:{puerto}/ver/{ident}?nivel={nivel}&pin={pin}"
    peticion = urllib.request.Request(
        # El destino va codificado del todo: si se dejan `?` y `&`, Chrome corta
        # la URL en el primer `&` y se pierde el pin (la página cae en /adulto).
        f"http://127.0.0.1:{PUERTO_CDP}/json/new?" + urllib.parse.quote(url, safe=""),
        method="PUT")
    destino = json.loads(urllib.request.urlopen(peticion, timeout=10).read())
    try:
        async with websockets.connect(destino["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
            c = CDP(ws)
            await c.cmd("Runtime.enable")
            await asyncio.sleep(1.4)
            return await caso(c, url, ancho, alto)
    finally:
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{PUERTO_CDP}/json/close/{destino['id']}", method="PUT"), timeout=5).read()
        except Exception:
            pass


async def main(puerto, ancho, alto, pin, solo=None):
    ids = [l.split("id:", 1)[1].strip()
           for l in open(os.path.expanduser("~/projects/tutor_ai/curriculum/actividades.yaml"),
                         encoding="utf-8") if l.strip().startswith("- id:")]
    if solo:
        ids = [i for i in ids if i in solo]
    proc = arrancar()
    malos = 0
    total = 0
    saltados = 0
    try:
        for ident in ids:
            for nivel in (1, 2, 3):
                total += 1
                try:
                    d = await un_caso(puerto, ancho, alto, ident, nivel, pin)
                except Exception as e:                          # noqa: BLE001
                    print(f"  {ident} n{nivel}: EXCEPCIÓN {type(e).__name__} {str(e)[:70]}", flush=True)
                    malos += 1
                    continue
                fallos = veredicto(d)
                if fallos is None:
                    saltados += 1
                    print(f"  --    {ident} n{nivel} (retirada del contenido)", flush=True)
                elif fallos:
                    malos += 1
                    print(f"  FALLO {ident} n{nivel}: " + " · ".join(fallos), flush=True)
                else:
                    print(f"  ok    {ident} n{nivel}", flush=True)
    finally:
                # Chrome deja hijos (renderers, gpu, zygote) si se mata solo al padre:
        # se mata el grupo entero o quedan decenas de procesos comiendo memoria.
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
    print(f"\n{total - malos - saltados}/{total - saltados} casos resolubles a {ancho}×{alto}"
          f" · {saltados} retiradas")
    return 1 if malos else 0


if __name__ == "__main__":
    # Dos pasadas a la vez se pelean por el Chrome y dan fallos falsos (me pasó:
    # 24/45 con una segunda corriendo). Candado y a otra cosa.
    import fcntl
    cerrojo = open("/tmp/qa_tutor.lock", "w")
    try:
        fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("otra pasada de QA en marcha: salgo sin tocar nada")
        sys.exit(2)
    args = sys.argv[1:]
    kw = {"puerto": 8033, "ancho": 390, "alto": 844, "pin": "1234"}
    solo = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--puerto": kw["puerto"] = int(args[i+1]); i += 2
        elif a == "--ancho": kw["ancho"] = int(args[i+1]); i += 2
        elif a == "--alto": kw["alto"] = int(args[i+1]); i += 2
        elif a == "--pin": kw["pin"] = args[i+1]; i += 2
        else: solo.append(a); i += 1
    sys.exit(asyncio.run(main(solo=solo, **kw)))
