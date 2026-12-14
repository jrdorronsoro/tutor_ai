#!/usr/bin/env python3
"""Juega una sesión completa de tutor_ai en un navegador real, paso a paso.

Entra con la contraseña del contenedor de pruebas, arranca la sesión y resuelve
cada paso con clics de verdad (botón, número, ficha, tocando todos los objetos o
repartiendo). Guarda una captura por paso y comprueba que el índice avanza en
cada uno: un paso que no avanza es un fallo de producto.

Uso: jugar_sesion.py --base http://127.0.0.1:8033 --clave … [--pin 1234]
                     [--dir /tmp/sesion] [--paso-a-paso]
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
import qa_navegador as qa                                   # noqa: E402


def entrar(base, clave):
    """POST /entrar y devuelve la cookie de sesión que pone el servidor."""
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    datos = urllib.parse.urlencode({"clave": clave}).encode()
    op.open(base + "/entrar", datos, timeout=20).read()
    for c in cj:
        return c.name, c.value
    raise SystemExit("no me dieron cookie: ¿clave mala?")


RESOLVER = r"""(async () => {
    const espera = ms => new Promise(r => setTimeout(r, ms));
    const indice = () => (document.querySelector('.escena') || {dataset: {}}).dataset.indice;
    const antes = indice();
    const vivo = () => location.href.indexOf('/fin') >= 0 || indice() !== antes;
    const toca = el => { el.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerType: 'touch'}));
                         el.click(); };
    let hecho = 'nada';
    // 1) opción correcta (números o letras) — en 'palabra' hay que tocar varias
    // letras seguidas: cada acierto mueve data-ok a la siguiente.
    if (document.querySelector('#numeros button[data-ok="1"], #opciones button[data-ok="1"]')) {
        for (let k = 0; k < 8 && !vivo(); k += 1) {
            const o = document.querySelector('#numeros button[data-ok="1"], #opciones button[data-ok="1"]');
            if (!o) break;
            toca(o); hecho = 'opcion';
            await espera(600);
        }
    } else {
        const mec = ((document.querySelector('.escena') || {dataset: {}}).dataset || {}).mecanica || '';
        const modo = (((document.querySelector('.zona') || {}).dataset || {}).modo || '') + ' ' +
                     (((document.querySelector('.escena') || {}).dataset || {}).modo || '');
        if (mec === 'contar-y-tocar') {
            for (const f of [...document.querySelectorAll('.ficha')]) { if (!f.isConnected) continue; toca(f); await espera(450); if (vivo()) break; }
            hecho = 'contar';
        } else if (modo.indexOf('repartir') >= 0) {
            const platos = [...document.querySelectorAll('.plato')];
            let n = 0;
            for (const f of [...document.querySelectorAll('.ficha.arrastrable')]) {
                if (!f.parentNode) continue;
                toca(f); await espera(200);
                const p = platos[n % platos.length]; if (p) { toca(p); n += 1; }
                await espera(600);
                if (vivo()) break;
            }
            hecho = 'repartir';
        } else {
            for (const f of [...document.querySelectorAll('.ficha[data-ok="1"], .ficha')]) {
                if (!f.isConnected) continue;
                toca(f); await espera(800);
                if (vivo()) break;
            }
            hecho = 'ficha';
        }
    }
    // El cierre espera a la despedida (tope 7 s) y la salida forzada es a 9 s:
    // 24 s de margen antes de cantar «no avanza».
    for (let i = 0; i < 80 && !vivo(); i += 1) await espera(300);
    return JSON.stringify({hecho, antes, despues: indice(), fin: location.href.indexOf('/fin') >= 0});
})()"""


async def jugar(base, clave, dir_sal, paso_a_paso):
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
            await c.cmd("Page.navigate", url=base + "/j/0")
            await asyncio.sleep(2.0)
            # La emulación se pierde con la primera navegación: se vuelve a poner
            # o se mide a 1022 px creyendo que es un móvil.
            await c.cmd("Emulation.setDeviceMetricsOverride", width=390, height=844,
                        deviceScaleFactor=1, mobile=True)
            # La tarjeta de inicio (▶) tapa la escena y desbloquea el audio.
            await c.js("""(() => { const b = document.querySelector('#inicio button, .inicio button, #inicio button, #inicio');
                if (b) b.click(); return !!b; })()""")
            await asyncio.sleep(1.5)

            vista = None
            for n in range(1, 16):
                info = await c.js("""(() => { const e = document.querySelector('.escena');
                    if (!e) return JSON.stringify({fin: location.href});
                    return JSON.stringify({indice: e.dataset.indice, mecanica: e.dataset.mecanica,
                        actividad: e.dataset.actividad, modo: (document.querySelector('.zona') || {dataset: {}}).dataset.modo || '',
                        instruccion: e.dataset.instruccion, total: document.querySelectorAll('main .punto').length,
                        a: (document.querySelector('.zona') || {dataset: {}}).dataset.a || '',
                        b: (document.querySelector('.zona') || {dataset: {}}).dataset.b || '',
                        items: e.dataset.items || '',
                        palabra: (document.querySelector('.zona') || {dataset: {}}).dataset.palabra || '',
                        nido: (document.querySelector('.zona') || {dataset: {}}).dataset.nido || '',
                        doc: document.documentElement.scrollHeight, ventana: innerHeight}); })()""")
                estado = json.loads(info or "{}")
                if "fin" in estado:
                    break
                # Dos pasos seguidos con la misma pinta son un «bucle» para el niño
                # aunque la mecánica avance: se avisa.
                firma = (estado.get("actividad"), estado.get("modo"), estado.get("instruccion"),
                         estado.get("a"), estado.get("b"), estado.get("items"), estado.get("palabra"),
                         estado.get("nido"))
                if vista is not None and firma == vista:
                    print(f"   ¡ojo! el paso {n} se ve igual que el anterior: {firma}", flush=True)
                vista = firma
                captura = await c.cmd("Page.captureScreenshot", format="png")
                open(os.path.join(dir_sal, f"paso_{n:02d}.png"), "wb").write(base64.b64decode(captura["data"]))
                # Al resolver el último paso la app navega a /fin y el evaluate
                # muere: ese error es la prueba de que el paso avanzó.
                try:
                    r = await c.js(RESOLVER)
                    datos = json.loads(r or "{}")
                except RuntimeError as e:
                    datos = {"hecho": "navegó", "antes": estado.get("indice"), "despues": "fin",
                             "fin": True}
                ok = datos.get("fin") or (datos.get("despues") != datos.get("antes"))
                print(f"paso {n} [{estado.get('mecanica')}/{estado.get('modo') or estado.get('actividad')}] "
                      f"{datos.get('hecho')} · {datos.get('antes')}→{datos.get('despues')} "
                      f"· {'ok' if ok else 'NO AVANZA'} · doc {estado.get('doc')}/{estado.get('ventana')}",
                      flush=True)
                if not ok:
                    print("   instrucción:", estado.get("instruccion"), flush=True)
                    return 1
                if datos.get("fin"):
                    break
                if paso_a_paso:
                    await asyncio.sleep(0.4)
            await asyncio.sleep(2.5)
            url = await c.js("location.href")
            if "/fin" in (url or ""):
                captura = await c.cmd("Page.captureScreenshot", format="png")
                open(os.path.join(dir_sal, "fin.png"), "wb").write(base64.b64decode(captura["data"]))
                print("llegó a /fin", flush=True)
                return 0
            print("no llegó a /fin:", url, flush=True)
            return 1
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8033")
    ap.add_argument("--clave", required=True)
    ap.add_argument("--dir", default="/tmp/sesion")
    ap.add_argument("--paso-a-paso", action="store_true")
    a = ap.parse_args()
    sys.exit(asyncio.run(jugar(a.base, a.clave, a.dir, a.paso_a_paso)))
