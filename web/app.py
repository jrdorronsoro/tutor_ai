"""Tutor adaptativo — fase 1.

Sesión guiada de 6 actividades con voz, dos mecánicas y tarjeta de misión.
Todo el contenido sale de curriculum/*.yaml (ADR-002); las imágenes se generan
por id (ADR-015) y la voz, de momento, la pone el navegador (ADR-017).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import sqlite3
import time
from pathlib import Path

import yaml
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

try:
    from . import voz as tts
    from . import compositor
except ImportError:      # ejecución suelta (python web/app.py)
    import voz as tts
    import compositor

RAIZ = Path(__file__).resolve().parent
# El contenido vive en la raíz del repo en desarrollo y junto a `web` en la
# imagen; se acepta cualquiera de las dos.
CURRICULO = next((p for p in (RAIZ / "curriculum", RAIZ.parent / "curriculum") if p.exists()),
                 RAIZ / "curriculum")
BD = Path(os.environ.get("TUTOR_BD", "/data/tutor.db"))
CLAVE = os.environ.get("TUTOR_PASSWORD", "")
PIN = os.environ.get("TUTOR_PIN", "0000")
COOKIE = "tutor_sesion"
COOKIE_ADULTO = "tutor_adulto"
MINUTOS = int(os.environ.get("TUTOR_MINUTOS", "12"))
ACTIVIDADES_POR_SESION = 6

def _version_estaticos() -> str:
    """Hash de los estáticos: cambia la URL al cambiar el fichero (caché)."""
    h = hashlib.sha256()
    for f in sorted((RAIZ / "static").glob("*")):
        h.update(f.read_bytes())
        h.update(str(f.stat().st_mtime_ns).encode())
    return h.hexdigest()[:8]


VERSION = _version_estaticos()

app = FastAPI(title="Tutor")
app.mount("/static", StaticFiles(directory=RAIZ / "static"), name="static")
plantillas = Jinja2Templates(directory=str(RAIZ / "templates"))
plantillas.env.globals["version"] = VERSION
# se resuelve al pintar la primera plantilla: figura() se define más abajo
plantillas.env.globals["version_img"] = lambda: version_imagenes()


# ------------------------------------------------------------------ datos ----

def bd() -> sqlite3.Connection:
    c = sqlite3.connect(BD)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def crear_bd() -> None:
    BD.parent.mkdir(parents=True, exist_ok=True)
    with bd() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS sesiones(
              id INTEGER PRIMARY KEY AUTOINCREMENT, inicio REAL, fin REAL,
              plan TEXT, pos INTEGER DEFAULT 0, segundos INTEGER DEFAULT 0,
              mision TEXT, mision_ok INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS intentos(
              id INTEGER PRIMARY KEY AUTOINCREMENT, sesion INTEGER, actividad TEXT,
              habilidad TEXT, acierto INTEGER, ayuda INTEGER, ms INTEGER, creado REAL);
            CREATE TABLE IF NOT EXISTS dominio(
              habilidad TEXT PRIMARY KEY, p REAL DEFAULT 0.5, n INTEGER DEFAULT 0,
              actualizado REAL);
            CREATE TABLE IF NOT EXISTS misiones(
              id TEXT PRIMARY KEY, estado TEXT DEFAULT 'pendiente', nota TEXT,
              actualizado REAL);
            CREATE TABLE IF NOT EXISTS ajustes(clave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE IF NOT EXISTS variantes(
              clave TEXT PRIMARY KEY, actividad TEXT, habilidad TEXT, tema TEXT,
              nivel INTEGER, json TEXT, origen TEXT, estado TEXT,
              usos INTEGER DEFAULT 0, aciertos INTEGER DEFAULT 0, creado REAL);
            CREATE TABLE IF NOT EXISTS dichos(
              id INTEGER PRIMARY KEY AUTOINCREMENT, creado REAL,
              actividad TEXT, indice INTEGER, texto TEXT);
            """
        )
        for m in cargar_misiones():
            c.execute("INSERT OR IGNORE INTO misiones(id) VALUES(?)", (m["id"],))


def cargar_yaml(nombre: str) -> dict:
    with (CURRICULO / nombre).open(encoding="utf-8") as f:
        return yaml.safe_load(f)


_cache: dict[str, tuple[float, dict]] = {}


def cargar_actividades() -> list[dict]:
    ruta = CURRICULO / "actividades.yaml"
    mtime = ruta.stat().st_mtime
    if "act" not in _cache or _cache["act"][0] != mtime:
        _cache["act"] = (mtime, cargar_yaml("actividades.yaml"))
    return _cache["act"][1]["actividades"]


def cargar_misiones() -> list[dict]:
    ruta = CURRICULO / "misiones.yaml"
    mtime = ruta.stat().st_mtime
    if "mis" not in _cache or _cache["mis"][0] != mtime:
        _cache["mis"] = (mtime, cargar_yaml("misiones.yaml"))
    return _cache["mis"][1]["misiones"]


def cargar_imagenes() -> dict:
    """Manifiesto de imágenes: ids válidos y su tema."""
    ruta = next((p for p in (RAIZ / "assets" / "img" / "manifest.yaml",
                             RAIZ.parent / "assets" / "img" / "manifest.yaml") if p.exists()), None)
    if ruta is None:
        return {}
    with ruta.open(encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("imagenes", {})


def cargar_pronunciacion() -> list[dict]:
    """Pares de reemplazo para el TTS. Solo afecta al audio, no al texto."""
    try:
        return cargar_yaml("pronunciacion.yaml")["reemplazos"]
    except (FileNotFoundError, KeyError, TypeError):
        return []


def mision_por_id(ident: str) -> dict | None:
    return next((m for m in cargar_misiones() if m["id"] == ident), None)


# --------------------------------------------------------------- dominio ----

def dominio() -> dict[str, dict]:
    with bd() as c:
        return {f["habilidad"]: dict(f) for f in c.execute("SELECT * FROM dominio")}


def actualizar_dominio(habilidad: str, acierto: bool, ayuda: bool) -> None:
    """Elo suave: sube con acierto sin ayuda, baja con fallo (ADR-004)."""
    with bd() as c:
        fila = c.execute("SELECT p, n FROM dominio WHERE habilidad=?", (habilidad,)).fetchone()
        p, n = (fila["p"], fila["n"]) if fila else (0.5, 0)
        if acierto and not ayuda:
            p += 0.14 * (1 - p)
        elif acierto:
            p += 0.06 * (1 - p)
        else:
            p -= 0.10 * p
        c.execute(
            "INSERT INTO dominio(habilidad,p,n,actualizado) VALUES(?,?,?,?) "
            "ON CONFLICT(habilidad) DO UPDATE SET p=excluded.p, n=excluded.n, actualizado=excluded.actualizado",
            (habilidad, round(min(0.97, max(0.03, p)), 3), n + 1, time.time()))


def elegir_plan() -> list[dict]:
    """Seis actividades: prioriza habilidades en banda de aprendizaje y rota tema."""
    acts = [a for a in cargar_actividades() if a.get("estado") in ("propuesto", "aprobado")]
    dom = dominio()
    for a in acts:
        a["_p"] = dom.get(a["habilidad"], {}).get("p", 0.5)

    def valor(a: dict) -> float:
        p = a["_p"]
        en_banda = 1.0 if 0.45 <= p <= 0.85 else 0.35   # 70 % del peso
        return en_banda + random.uniform(0, 0.25) - 0.15 * p

    elegidas: list[dict] = []
    tema_previo = None
    candidatas = sorted(acts, key=valor, reverse=True)
    while len(elegidas) < ACTIVIDADES_POR_SESION and candidatas:
        # primera con tema distinto al anterior…
        elegida = next((a for a in candidatas if a["tema"] != tema_previo), None)
        # …y si no queda, la primera que no se haya usado ya en esta sesión
        if elegida is None:
            elegida = candidatas[0]
        elegidas.append(elegida)
        candidatas.remove(elegida)      # nunca la misma actividad dos veces
        tema_previo = elegida["tema"]
    return elegidas


# ---------------------------------------------------------------- sesión ----

def _firma(valor: str) -> str:
    return hmac.new(CLAVE.encode(), valor.encode(), hashlib.sha256).hexdigest()[:32]


def sesion_valida(ck: str | None) -> int | None:
    if not ck or "." not in ck:
        return None
    sid, firma = ck.split(".", 1)
    if not sid.isdigit() or _firma(sid) != firma:
        return None
    return int(sid)


def sesion(request: Request) -> sqlite3.Row | None:
    sid = sesion_valida(request.cookies.get(COOKIE))
    if sid is None:
        return None
    with bd() as c:
        return c.execute("SELECT * FROM sesiones WHERE id=?", (sid,)).fetchone()


def minutos_de(ajustes: dict) -> int:
    return int(ajustes.get("minutos", MINUTOS))


def ajustes() -> dict:
    with bd() as c:
        return {f["clave"]: f["valor"] for f in c.execute("SELECT * FROM ajustes")}


def _respuesta_juego(request: Request, fila: sqlite3.Row, indice: int, mensaje: str = ""):
    plan = json.loads(fila["plan"])
    if indice >= len(plan):
        return RedirectResponse("/fin", status_code=303)
    act = plan[indice]
    nivel = act.get("_nivel", 1)
    escalon = dict(act["escalones"][min(nivel - 1, len(act["escalones"]) - 1)])

    # Variante generada (ADR-019). Si no hay o no cuadra, se juega la original.
    try:
        with bd() as c:
            var = compositor.elegir(c, act, act["tema"], nivel, escalon, cargar_imagenes())
        if var:
            act = dict(act)
            act["voz"] = {**act["voz"], **{k: var[k] for k in ("instruccion", "refuerzo", "ayuda", "cierre")}}
            if act["mecanica"] == "contar-y-elegir" and var.get("imagenes"):
                escalon["imagenes"] = var["imagenes"]
                escalon["maximo"] = var.get("cantidad") or escalon.get("maximo")
            act["_variante"] = True
    except Exception as exc:
        print(f"[tutor] variante no aplicada: {type(exc).__name__}: {exc}")
    total = int(escalon.get("maximo") or escalon.get("rojas") or escalon.get("total") or 3)
    return plantillas.TemplateResponse(request, "juego.html", {
        "actividad": act, "escalon": escalon, "indice": indice,
        "total_actividades": len(plan), "presupuesto": minutos_de(ajustes()) * 60,
        "inicio": fila["inicio"], "mensaje": mensaje, "total_items": total,
        "pronuncia": cargar_pronunciacion(),
    })


# ------------------------------------------------------------------ rutas ----

def _exige(request: Request):
    fila = sesion(request)
    if fila is None:
        raise HTTPException(303, headers={"Location": "/entrar"})
    return fila


@app.exception_handler(HTTPException)
async def _redirigir(request: Request, exc: HTTPException):
    if exc.status_code == 303 and exc.headers and "Location" in exc.headers:
        return RedirectResponse(exc.headers["Location"], status_code=303)
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.get("/entrar", response_class=HTMLResponse)
def entrar_form(request: Request):
    return plantillas.TemplateResponse(request, "entrar.html", {"error": ""})


@app.post("/entrar")
def entrar(request: Request, clave: str = Form("")):
    if not hmac.compare_digest(clave.strip(), CLAVE):
        return plantillas.TemplateResponse(request, "entrar.html",
                                           {"error": "Esa no es la contraseña."}, status_code=401)
    with bd() as c:
        plan = elegir_plan()
        for a in plan:
            a["_nivel"] = 1
        cur = c.execute("INSERT INTO sesiones(inicio, plan, mision) VALUES(?,?,?)",
                        (time.time(), json.dumps(plan, ensure_ascii=False), plan[-1]["mision"]))
        sid = cur.lastrowid
    try:
        imagenes = cargar_imagenes()
        compositor.prefetch(plan, {}, imagenes, evitar=[a["voz"]["instruccion"] for a in plan])
    except Exception as exc:
        print(f"[tutor] precarga de variantes: {type(exc).__name__}: {exc}")

    resp = RedirectResponse("/j/0", status_code=303)
    resp.set_cookie(COOKIE, f"{sid}.{_firma(str(sid))}", httponly=True, samesite="lax", max_age=3600)
    return resp


@app.get("/", response_class=HTMLResponse)
def portada(request: Request):
    fila = sesion(request)
    if fila is None:
        return RedirectResponse("/entrar", status_code=303)
    if fila["fin"]:
        return RedirectResponse("/fin", status_code=303)
    return RedirectResponse(f"/j/{fila['pos']}", status_code=303)


@app.get("/ver/{ident}", response_class=HTMLResponse)
def ver(request: Request, ident: str):
    """Vista previa de una actividad, para que el adulto la revise sin jugar."""
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        return RedirectResponse("/adulto", status_code=303)
    act = next((a for a in cargar_actividades() if a["id"] == ident), None)
    if act is None:
        raise HTTPException(404)
    act = dict(act)
    act["_nivel"] = 1
    escalon = act["escalones"][0]
    total = int(escalon.get("maximo") or escalon.get("rojas") or escalon.get("total") or 3)
    return plantillas.TemplateResponse(request, "juego.html", {
        "actividad": act, "escalon": escalon, "indice": 0,
        "total_actividades": 1, "presupuesto": 3600,
        "inicio": time.time(), "mensaje": "", "total_items": total, "preview": True,
        "pronuncia": cargar_pronunciacion()})


@app.get("/j/{indice}", response_class=HTMLResponse)
def jugar(request: Request, indice: int):
    fila = _exige(request)
    return _respuesta_juego(request, fila, indice)


@app.post("/api/intento")
async def intento(request: Request):
    fila = _exige(request)
    cuerpo = await request.json()
    indice = int(cuerpo.get("indice", 0))
    acierto = bool(cuerpo.get("acierto"))
    ayuda = bool(cuerpo.get("ayuda"))
    ms = int(cuerpo.get("ms", 0))
    plan = json.loads(fila["plan"])
    if indice >= len(plan):
        return JSONResponse({"fin": True})

    act = plan[indice]
    actualizar_dominio(act["habilidad"], acierto, ayuda)
    with bd() as c:
        c.execute("INSERT INTO intentos(sesion,actividad,habilidad,acierto,ayuda,ms,creado) "
                  "VALUES(?,?,?,?,?,?,?)",
                  (fila["id"], act["id"], act["habilidad"], int(acierto), int(ayuda), ms, time.time()))
        # el escalón sube o baja dentro de la actividad, no por actividad aprobada
        p = dominio().get(act["habilidad"], {}).get("p", 0.5)
        act["_nivel"] = 3 if p > 0.8 else (1 if p < 0.55 else 2)
        c.execute("UPDATE sesiones SET plan=? WHERE id=?", (json.dumps(plan, ensure_ascii=False), fila["id"]))
    siguiente = indice + 1
    return JSONResponse({"siguiente": f"/j/{siguiente}" if siguiente < len(plan) else "/fin",
                         "refuerzo": (act["voz"].get("refuerzo") or [""])[0] if acierto else ""})


@app.get("/fin", response_class=HTMLResponse)
def fin(request: Request):
    fila = _exige(request)
    segundos = int(time.time() - fila["inicio"])
    with bd() as c:
        c.execute("UPDATE sesiones SET fin=?, segundos=? WHERE id=?", (time.time(), segundos, fila["id"]))
        hechas = [dict(r) for r in c.execute(
            "SELECT habilidad, SUM(acierto) a, COUNT(*) n, SUM(ayuda) ay FROM intentos "
            "WHERE sesion=? GROUP BY habilidad", (fila["id"],))]
    mision = mision_por_id(fila["mision"]) if fila["mision"] else None
    return plantillas.TemplateResponse(request, "fin.html", {
        "mision": mision, "segundos": segundos, "habilidades": hechas,
        "mision_ok": bool(fila["mision_ok"]), "pronuncia": cargar_pronunciacion()})


@app.post("/fin/mision")
def mision_hecha(request: Request, nota: str = Form("")):
    fila = _exige(request)
    with bd() as c:
        c.execute("UPDATE sesiones SET mision_ok=1 WHERE id=?", (fila["id"],))
        if fila["mision"]:
            c.execute("INSERT INTO misiones(id,estado,nota,actualizado) VALUES(?,?,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET estado='hecha', nota=excluded.nota, actualizado=excluded.actualizado",
                      (fila["mision"], "hecha", nota[:300], time.time()))
    return RedirectResponse("/fin", status_code=303)


@app.get("/adulto", response_class=HTMLResponse)
def adulto(request: Request, pin: str = "", reset: int = 0):
    if pin and hmac.compare_digest(pin, PIN):
        resp = plantillas.TemplateResponse(request, "adulto.html", _panel())
        resp.set_cookie(COOKIE_ADULTO, _firma("adulto"), httponly=True, max_age=1800)
        return resp
    if request.cookies.get(COOKIE_ADULTO) == _firma("adulto"):
        datos = _panel()
        datos["reset"] = bool(reset)
        return plantillas.TemplateResponse(request, "adulto.html", datos)
    return plantillas.TemplateResponse(request, "adulto.html", {"bloqueado": True})


def _variantes() -> list[dict]:
    with bd() as c:
        filas = [dict(v) for v in c.execute(
            "SELECT clave, actividad, tema, nivel, json, estado, usos FROM variantes "
            "ORDER BY creado DESC LIMIT 40")]
    for f in filas:
        try:
            f["texto"] = json.loads(f["json"]).get("instruccion", "")
        except Exception:
            f["texto"] = ""
    return filas


def _panel() -> dict:
    with bd() as c:
        filas = [dict(r) for r in c.execute(
            "SELECT habilidad, SUM(acierto) a, COUNT(*) n, SUM(ayuda) ay, MAX(creado) t "
            "FROM intentos GROUP BY habilidad ORDER BY t DESC")]
        misiones = [dict(r) for r in c.execute("SELECT * FROM misiones ORDER BY actualizado DESC")]
        sesiones = [dict(r) for r in c.execute(
            "SELECT id, inicio, segundos, mision, mision_ok FROM sesiones ORDER BY id DESC LIMIT 8")]
        total_seg = c.execute("SELECT COALESCE(SUM(segundos),0) FROM sesiones").fetchone()[0]
    for f in filas:
        p = f["a"] / f["n"] if f["n"] else 0
        f["estado"] = "consolidada" if p >= 0.8 and f["n"] >= 4 else ("practicando" if f["n"] >= 2 else "explorando")
        f["pct"] = round(100 * p)
    with bd() as c:
        dichos = [dict(r) for r in c.execute(
            "SELECT creado, actividad, texto FROM dichos ORDER BY id DESC LIMIT 80")]
    for d in dichos:
        d["hora"] = time.strftime("%H:%M:%S", time.localtime(d["creado"] or 0))
    return {"bloqueado": False, "dichos": dichos, "habilidades": filas, "misiones": misiones,
            "sesiones": sesiones, "minutos": round(total_seg / 60), "ajustes": ajustes(),
            "actividades": cargar_actividades(),
            "variantes": _variantes()}


@app.get("/adulto/textos")
def adulto_textos(request: Request):
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        return plantillas.TemplateResponse(request, "adulto.html", {"bloqueado": True})
    misiones = {m["id"]: m for m in cargar_misiones()}
    return plantillas.TemplateResponse(request, "textos.html", {
        "actividades": cargar_actividades(), "variantes": _variantes(), "misiones": misiones})


@app.post("/adulto/reset")
def reset_progreso(request: Request):
    """Borra el progreso del niño para volver a probar el contenido desde cero."""
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        raise HTTPException(401)
    with bd() as c:
        c.execute("DELETE FROM intentos")
        c.execute("DELETE FROM dominio")
        c.execute("DELETE FROM sesiones")
        c.execute("UPDATE misiones SET estado='pendiente', nota=NULL, actualizado=NULL")
    resp = RedirectResponse("/adulto?reset=1", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp


@app.post("/adulto/variante/{clave}/{accion}")
def variante_accion(request: Request, clave: str, accion: str):
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        raise HTTPException(401)
    if accion not in ("aprobar", "descartar"):
        raise HTTPException(400)
    with bd() as c:
        c.execute("UPDATE variantes SET estado=? WHERE clave=?",
                  ("aprobada" if accion == "aprobar" else "descartada", clave))
        if accion == "aprobar":
            fila = c.execute("SELECT * FROM variantes WHERE clave=?", (clave,)).fetchone()
            if fila:
                destino = Path(os.environ.get("TUTOR_APROBADAS", "/data/aprobadas"))
                destino.mkdir(parents=True, exist_ok=True)
                (destino / f"{clave}.yaml").write_text(yaml.safe_dump(
                    {"actividad": fila["actividad"], "tema": fila["tema"],
                     "nivel": fila["nivel"], "json": json.loads(fila["json"])},
                    allow_unicode=True, sort_keys=False), encoding="utf-8")
    return RedirectResponse("/adulto", status_code=303)


@app.post("/adulto/ajustes")
def cambiar_ajustes(request: Request, minutos: int = Form(12)):
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        raise HTTPException(401)
    with bd() as c:
        c.execute("INSERT INTO ajustes(clave,valor) VALUES('minutos',?) "
                  "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (str(max(4, min(20, minutos))),))
    return RedirectResponse("/adulto", status_code=303)


# ---------------------------------------------------------------- imágenes ----

COLORES = {"rojo": "#e23b3b", "roja": "#e23b3b", "azul": "#2f6fd0",
           "verde": "#2fa060", "blanco": "#f4f4f4", "blanca": "#f4f4f4",
           "amarillo": "#f2c53d", "amarilla": "#f2c53d"}


def _color(ident: str, por_defecto: str = "#e8b23a") -> str:
    for nombre, hexa in COLORES.items():
        if nombre in ident:
            return hexa
    return por_defecto


def figura(ident: str) -> str:
    """SVG por familia de id. Sustituible por foto real sin tocar el contenido."""
    c = _color(ident)
    if ident.startswith("balon"):
        return f'''<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="42" fill="{c}" stroke="#222" stroke-width="3"/>
        <path d="M50 22 l14 10 -5 17h-18l-5-17z" fill="#fff" opacity=".9"/>
        <path d="M28 46 l14 4 4 14 -12 10 -10-12z" fill="#fff" opacity=".85"/>
        <path d="M72 46 l-14 4 -4 14 12 10 10-12z" fill="#fff" opacity=".85"/></svg>'''
    if ident.startswith("pokeball"):
        c = "#e23b3b" if "roja" in ident else ("#2f6fd0" if "azul" in ident else "#e23b3b")
        return f'''<svg viewBox="0 0 100 100"><path d="M8 50a42 42 0 0 1 84 0z" fill="{c}"/>
        <path d="M8 50a42 42 0 0 0 84 0z" fill="#f7f7f7"/><circle cx="50" cy="50" r="42" fill="none" stroke="#1b1b1b" stroke-width="5"/>
        <rect x="8" y="46" width="84" height="8" fill="#1b1b1b"/><circle cx="50" cy="50" r="12" fill="#fff" stroke="#1b1b1b" stroke-width="5"/></svg>'''
    if ident.startswith("huella"):
        return '''<svg viewBox="0 0 100 100"><g fill="#b98a55"><ellipse cx="50" cy="66" rx="20" ry="16"/>
        <ellipse cx="30" cy="42" rx="9" ry="13"/><ellipse cx="50" cy="34" rx="9" ry="14"/><ellipse cx="70" cy="42" rx="9" ry="13"/></g></svg>'''
    if ident.startswith("huevo-circulo"):
        return '''<svg viewBox="0 0 100 100"><ellipse cx="50" cy="52" rx="26" ry="34" fill="#f2e6c8" stroke="#a98b52" stroke-width="3"/></svg>'''
    if ident.startswith("huevo-cuadrado"):
        return '''<svg viewBox="0 0 100 100"><rect x="24" y="24" width="52" height="52" rx="8" fill="#f2e6c8" stroke="#a98b52" stroke-width="3"/></svg>'''
    if ident.startswith("huevo-triangulo"):
        return '''<svg viewBox="0 0 100 100"><path d="M50 20 L82 76 H18 Z" fill="#f2e6c8" stroke="#a98b52" stroke-width="3" stroke-linejoin="round"/></svg>'''
    if ident == "nido":
        return '''<svg viewBox="0 0 100 100"><path d="M10 58q40 34 80 0-6 26-40 26T10 58z" fill="#b07a3f"/>
        <path d="M12 58q38-16 76 0" fill="none" stroke="#8a5a26" stroke-width="5"/></svg>'''
    if ident.startswith("capa"):
        return f'''<svg viewBox="0 0 100 100"><path d="M34 18h32l18 66-34-10-34 10z" fill="{c}" stroke="#1b1b1b" stroke-width="2" stroke-linejoin="round"/></svg>'''
    if ident.startswith("escudo"):
        return '''<svg viewBox="0 0 100 100"><path d="M50 12 84 26v28c0 20-16 30-34 36C32 84 16 74 16 54V26Z" fill="#2f6fd0" stroke="#1b1b1b" stroke-width="3"/></svg>'''
    if ident.startswith("guantes"):
        return '''<svg viewBox="0 0 100 100"><g fill="#e8b23a" stroke="#1b1b1b" stroke-width="2">
        <rect x="16" y="30" width="28" height="46" rx="12"/><rect x="56" y="30" width="28" height="46" rx="12"/></g></svg>'''
    if ident.startswith("tenedor"):
        return '''<svg viewBox="0 0 100 100"><g stroke="#9aa3ab" stroke-width="6" stroke-linecap="round">
        <path d="M36 10v22M44 10v22M52 10v22M64 10v22"/><path d="M36 32h28v8H36z" fill="#9aa3ab"/>
        <path d="M50 40v50"/></g></svg>'''
    if ident.startswith("galleta"):
        return '''<svg viewBox="0 0 100 100"><circle cx="50" cy="52" r="34" fill="#d9a45b" stroke="#a8763a" stroke-width="3"/>
        <g fill="#7a4f22"><circle cx="40" cy="44" r="4"/><circle cx="62" cy="50" r="4"/><circle cx="48" cy="64" r="4"/><circle cx="64" cy="68" r="3"/></g></svg>'''
    if ident.startswith("plato"):
        return f'''<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" fill="{c}" opacity=".35"/>
        <circle cx="50" cy="50" r="30" fill="{c}" opacity=".75"/><circle cx="50" cy="50" r="18" fill="#fff" opacity=".8"/></svg>'''
    return '''<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="30" fill="#cfd6dd"/></svg>'''


def _para_voz(texto: str) -> str:
    """Aplica la tabla de pronunciación antes de sintetizar."""
    for r in cargar_pronunciacion():
        texto = texto.replace(r["de"], r["a"])
    return texto


@app.post("/api/dicho")
async def api_dicho(request: Request):
    """Registra lo que el tutor acaba de decir, para poder leerlo después."""
    try:
        datos = await request.json()
    except Exception:
        return {"ok": False}
    texto = (datos.get("texto") or "").strip()[:400]
    if texto:
        with bd() as c:
            c.execute("INSERT INTO dichos(creado, actividad, indice, texto) VALUES(?,?,?,?)",
                      (time.time(), datos.get("actividad"), datos.get("indice"), texto))
    return {"ok": True}


@app.get("/api/voz")
def api_voz(t: str = ""):
    """WAV de la frase. Se genera la primera vez y se cachea en disco."""
    ruta = tts.hablar(_para_voz(t))
    if ruta is None:
        raise HTTPException(503, "voz no disponible")
    return FileResponse(ruta, media_type="audio/wav",
                        headers={"Cache-Control": "public, max-age=604800"})


@app.get("/api/voz/estado")
def api_voz_estado():
    return {"disponible": tts.disponible(), "ritmo": tts.LENTO}


_VERSION_IMG: str | None = None


def version_imagenes() -> str:
    """Hash del generador de figuras: el móvil cachea el SVG y un cambio de
    color sin cambiar la URL se queda un día entero en el teléfono."""
    global _VERSION_IMG
    if _VERSION_IMG is None:
        import inspect
        fuente = inspect.getsource(figura) + inspect.getsource(_color) + str(sorted(COLORES.items()))
        _VERSION_IMG = hashlib.sha256(fuente.encode()).hexdigest()[:8]
    return _VERSION_IMG


@app.get("/img/{ident}.svg")
def imagen(ident: str):
    svg = figura(ident)
    if svg.lstrip().startswith("<svg"):
        # cada figura ya trae su propio <svg>: solo falta el espacio de nombres
        svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    else:
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{svg}</svg>'
    return Response(svg, media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


def _frases_fijas() -> list[str]:
    salida = ["Uno.", "Dos.", "Tres.", "Cuatro.", "Cinco.", "Seis.", "Siete.", "Ocho.",
              "Nueve.", "Diez.", "¡Dentro!", "Ahora toca el plato con más galletas."]
    for a in cargar_actividades():
        v = a.get("voz") or {}
        for campo in ("instruccion", "ejemplo", "ayuda", "cierre"):
            if v.get(campo):
                salida.append(v[campo])
        salida.extend(v.get("refuerzo") or [])
    for m in cargar_misiones():
        if m.get("texto_nino"):
            salida.append(m["texto_nino"])
    return [_para_voz(x) for x in salida]


crear_bd()
tts.precalentar(_frases_fijas())
print(f"[tutor] {len(cargar_actividades())} actividades · base {BD} · voz {'sí' if tts.disponible() else 'NO'}")
