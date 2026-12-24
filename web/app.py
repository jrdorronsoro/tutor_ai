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
import threading
import time
from pathlib import Path

import yaml
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

try:
    from . import voz as tts
    from . import compositor, generador
except ImportError:      # ejecución suelta (python web/app.py)
    import voz as tts
    import compositor
    import generador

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
PASOS_POR_SESION = 5

# Compañeros: uno por sesión, siempre el mismo durante la sesión. La voz y el
# nombre son estables para que el niño sepa con quién habla (Synthesis insiste
# en un tutor predecible; cambia el tono, no la cara).
COMPANEROS = [
    {"id": "rex", "nombre": "Rex", "emoji": "🦖",
     "saludo": "¡Hola! Soy Rex. ¿Jugamos un poco?",
     "animo": "Casi. Mira otra vez, despacio.",
     "despedida": "Lo has intentado hasta el final. Hasta mañana."},
    {"id": "piko", "nombre": "Piko", "emoji": "🔴",
     "saludo": "Soy Piko. Vamos a mirar bien.",
     "animo": "Uy, casi. Prueba otra vez.",
     "despedida": "Buen trabajo. Nos vemos pronto."},
    {"id": "zum", "nombre": "Zum", "emoji": "🚀",
     "saludo": "¡Soy Zum! Despegamos cuando quieras.",
     "animo": "Todavía no. Inténtalo otra vez.",
     "despedida": "Aterrizaje perfecto. ¡Hasta la próxima!"},
]

def _version_estaticos() -> str:
    """Hash de los estáticos: cambia la URL al cambiar el fichero (caché)."""
    h = hashlib.sha256()
    # rglob + is_file: las fuentes viven en static/fonts y un directorio no se lee.
    for f in sorted((RAIZ / "static").rglob("*")):
        if not f.is_file():
            continue
        h.update(f.read_bytes())
        h.update(str(f.stat().st_mtime_ns).encode())
    return h.hexdigest()[:8]


VERSION = _version_estaticos()

app = FastAPI(title="Tutor")
# .webp no siempre viene en la tabla de mimetypes: sin esto StaticFiles lo
# servia como text/plain y el navegador no pintaba la imagen.
import mimetypes  # noqa: E402
mimetypes.add_type("image/webp", ".webp")
app.mount("/static", StaticFiles(directory=RAIZ / "static"), name="static")
# Compresión para HTML/JSON y cache larga de estáticos que llevan ?v= (huella
# de versión: si el archivo cambia, cambia la URL).
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402
from fastapi import Body  # noqa: E402

@app.middleware("http")
async def sin_gzip_binario(request: Request, call_next):
    """Los binarios no se recomprimen: GZipMiddleware de Starlette 0.41 solo
    respeta Content-Encoding: identity (recomprimir PNG/fuentes a nivel 9 era
    tirar CPU en cada imagen)."""
    respuesta = await call_next(request)
    ctype = respuesta.headers.get("content-type", "")
    if ctype.startswith(("image/", "font/", "audio/")):
        respuesta.headers["Content-Encoding"] = "identity"
    return respuesta


app.add_middleware(GZipMiddleware, minimum_size=700, compresslevel=6)


@app.middleware("http")
async def cache_estaticos(request: Request, call_next):
    respuesta = await call_next(request)
    if "v=" in request.url.query:
        ruta = request.url.path
        if ruta.startswith("/static/") or ruta.startswith("/img/") or ruta == "/api/voz":
            respuesta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return respuesta
plantillas = Jinja2Templates(directory=str(RAIZ / "templates"))
plantillas.env.globals["version"] = VERSION
# se resuelve al pintar la primera plantilla: figura() se define más abajo
plantillas.env.globals["version_img"] = lambda: version_imagenes()
plantillas.env.globals["version_voz"] = lambda: version_voz()


# ------------------------------------------------------------------ datos ----

_bd_local = threading.local()


def bd() -> sqlite3.Connection:
    """Conexión a la base, reutilizada por hilo.

    Antes cada consulta abría una conexión y ejecutaba dos PRAGMA: una escena
    pagaba 5 conexiones (≈3 ms solo en PRAGMA) y el intento 7. La conexión del
    hilo se queda abierta; `with bd()` sigue haciendo commit/rollback al salir.
    `busy_timeout`: dos escrituras a la vez se esperan en lugar de fallar con
    «database is locked» (que el cliente leía como fin).
    """
    c = getattr(_bd_local, "con", None)
    if c is None or getattr(_bd_local, "ruta", None) != str(BD):
        c = sqlite3.connect(BD, timeout=10)
        c.row_factory = sqlite3.Row
        # WAL se fija una vez en crear_bd (es persistente en el fichero); aquí
        # solo lo barato: esperas en vez de error y commits sin fsync completo.
        c.execute("PRAGMA busy_timeout=10000")
        c.execute("PRAGMA synchronous=NORMAL")
        _bd_local.con = c
        _bd_local.ruta = str(BD)
    return c


def _fase(c, sesion_id: int, indice: int, act_id: str, **campos) -> None:
    """Apunta vista/completado de una fase (una fila por sesión e índice).

    Es la métrica de avance: si una fila tiene `vista` y no tiene
    `completado`, esa pantalla se quedó colgada.
    """
    # INSERT OR IGNORE + UPDATE: dos peticiones a la vez (vista e intento)
    # no pueden chocar con la llave primaria.
    c.execute("INSERT OR IGNORE INTO fases(sesion, indice, actividad) VALUES(?,?,?)",
              (sesion_id, indice, act_id))
    if campos:
        sets = ", ".join(f"{k}=?" for k in campos)
        c.execute(f"UPDATE fases SET {sets} WHERE sesion=? AND indice=?",
                  (*campos.values(), sesion_id, indice))


def crear_bd() -> None:
    BD.parent.mkdir(parents=True, exist_ok=True)
    with bd() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS sesiones(
              id INTEGER PRIMARY KEY AUTOINCREMENT, inicio REAL, fin REAL,
              plan TEXT, pos INTEGER DEFAULT 0, segundos INTEGER DEFAULT 0,
              mision TEXT, mision_ok INTEGER DEFAULT 0, companero TEXT);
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
            CREATE TABLE IF NOT EXISTS estado_habilidad(
              habilidad TEXT PRIMARY KEY, tasa REAL DEFAULT 0, n INTEGER DEFAULT 0,
              sin_ayuda_seguidos INTEGER DEFAULT 0, ayuda_media REAL DEFAULT 0,
              ultima REAL, recalculado REAL);
            CREATE TABLE IF NOT EXISTS interes(
              tema TEXT PRIMARY KEY, confirmado INTEGER DEFAULT 0,
              peso REAL DEFAULT 1, visto REAL);
            CREATE TABLE IF NOT EXISTS dichos(
              id INTEGER PRIMARY KEY AUTOINCREMENT, creado REAL,
              actividad TEXT, indice INTEGER, texto TEXT);
            CREATE TABLE IF NOT EXISTS fases(
              sesion INTEGER, indice INTEGER, actividad TEXT,
              vista REAL, completado INTEGER DEFAULT 0, acierto INTEGER,
              ayuda INTEGER, ms INTEGER, fin REAL,
              PRIMARY KEY (sesion, indice));
            CREATE TABLE IF NOT EXISTS eventos(
              id INTEGER PRIMARY KEY AUTOINCREMENT, creado REAL,
              sesion INTEGER, tipo TEXT, datos TEXT);
            """
        )
        # Índices que faltaban: el historial crece y se consulta por sesión y
        # por destreza en cada intento.
        for _sql in ("CREATE INDEX IF NOT EXISTS ix_int_ses ON intentos(sesion)",
                     "CREATE INDEX IF NOT EXISTS ix_int_hab ON intentos(habilidad, creado)",
                     "CREATE INDEX IF NOT EXISTS ix_fas_ses ON fases(sesion)",
                     "CREATE INDEX IF NOT EXISTS ix_var_atn ON variantes(actividad, tema, nivel)",
                     "CREATE INDEX IF NOT EXISTS ix_ev_creado ON eventos(creado)"):
            c.execute(_sql)
        # bases creadas antes de tener compañero: se añade la columna
        cols = {f[1] for f in c.execute("PRAGMA table_info(sesiones)")}
        if "companero" not in cols:
            c.execute("ALTER TABLE sesiones ADD COLUMN companero TEXT")
        if "prorroga" not in cols:
            c.execute("ALTER TABLE sesiones ADD COLUMN prorroga REAL DEFAULT 0")
        # Los cinco temas del currículo entran como intereses sin confirmar: el
        # adulto marca los que le gustan al niño y solo esos cuentan.
        for tema in ("futbol", "pokemon", "casa", "dinosaurios", "superheroes"):
            c.execute("INSERT OR IGNORE INTO interes(tema) VALUES(?)", (tema,))
        for m in cargar_misiones():
            c.execute("INSERT OR IGNORE INTO misiones(id) VALUES(?)", (m["id"],))


def cargar_yaml(nombre: str) -> dict:
    with (CURRICULO / nombre).open(encoding="utf-8") as f:
        return yaml.safe_load(f)


_cache: dict[str, tuple[float, dict]] = {}


def _normaliza_voz(act: dict) -> dict:
    voz = act.get("voz") or {}
    r = voz.get("refuerzo")
    if isinstance(r, str):
        voz["refuerzo"] = [r]
    elif r is None:
        voz["refuerzo"] = []
    act["voz"] = voz
    return act


def cargar_actividades() -> list[dict]:
    ruta = CURRICULO / "actividades.yaml"
    mtime = ruta.stat().st_mtime
    if "act" not in _cache or _cache["act"][0] != mtime:
        datos = cargar_yaml("actividades.yaml")
        for act in datos["actividades"]:
            _normaliza_voz(act)
        _cache["act"] = (mtime, datos)
    return _cache["act"][1]["actividades"]


def cargar_misiones() -> list[dict]:
    ruta = CURRICULO / "misiones.yaml"
    mtime = ruta.stat().st_mtime
    if "mis" not in _cache or _cache["mis"][0] != mtime:
        _cache["mis"] = (mtime, cargar_yaml("misiones.yaml"))
    return _cache["mis"][1]["misiones"]


def cargar_habilidades() -> list[dict]:
    """Habilidades del curriculum (cacheado por mtime: se parseaba en cada
    peticion y solo fin/album/panel ya gastaban 25-80 ms por YAML)."""
    ruta = CURRICULO / "habilidades.yaml"
    m = ruta.stat().st_mtime if ruta.exists() else 0
    guardado = _cache.get("habilidades")
    if guardado and guardado[0] == m:
        return guardado[1]
    datos = cargar_yaml("habilidades.yaml")["habilidades"]
    _cache["habilidades"] = (m, datos)
    return datos


def cargar_imagenes() -> dict:
    """Manifiesto de imágenes: ids válidos y su tema (cacheado por mtime)."""
    ruta = next((p for p in (RAIZ / "assets" / "img" / "manifest.yaml",
                             RAIZ.parent / "assets" / "img" / "manifest.yaml") if p.exists()), None)
    if ruta is None:
        return {}
    m = ruta.stat().st_mtime
    guardado = _cache.get("imagenes")
    if guardado and guardado[0] == m:
        return guardado[1]
    with ruta.open(encoding="utf-8") as f:
        datos = (yaml.safe_load(f) or {}).get("imagenes", {})
    _cache["imagenes"] = (m, datos)
    return datos


def cargar_pronunciacion() -> list[dict]:
    """Pares de reemplazo para el TTS (cacheado por mtime). Solo afecta al audio."""
    ruta = CURRICULO / "pronunciacion.yaml"
    m = ruta.stat().st_mtime if ruta.exists() else 0
    guardado = _cache.get("pronuncia")
    if guardado and guardado[0] == m:
        return guardado[1]
    try:
        datos = cargar_yaml("pronunciacion.yaml")["reemplazos"]
    except (FileNotFoundError, KeyError, TypeError):
        datos = []
    _cache["pronuncia"] = (m, datos)
    return datos


def mision_por_id(ident: str) -> dict | None:
    return next((m for m in cargar_misiones() if m["id"] == ident), None)


# --------------------------------------------------------------- dominio ----

def dominio() -> dict[str, dict]:
    with bd() as c:
        return {f["habilidad"]: dict(f) for f in c.execute("SELECT * FROM dominio")}


def actualizar_dominio(habilidad: str, acierto: bool, ayuda: bool, conexion=None) -> None:
    """Elo suave: sube con acierto sin ayuda, baja con fallo (ADR-004)."""
    contexto = bd() if conexion is None else conexion
    with contexto as c:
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


def _nivel_para(p: float) -> int:
    return 3 if p > 0.8 else (1 if p < 0.55 else 2)


def actualizar_estado(habilidad: str, conexion=None) -> None:
    """Recalcula el agregado desde los intentos en crudo.

    Se recalcula, no se acumula: así el número del panel y la decisión del
    planificador salen siempre de la misma evidencia, aunque se borre progreso
    o se importe una base antigua.
    """
    contexto = bd() if conexion is None else conexion
    with contexto as c:
        # Agregado en SQL y seguidos sobre los ultimos 200: antes se traia TODO
        # el historial de la habilidad en cada intento (39 ms con 20.000 filas).
        f = c.execute(
            "SELECT COUNT(*) AS n, "
            "SUM(CASE WHEN acierto=1 AND COALESCE(ayuda,0)=0 THEN 1 ELSE 0 END) AS ok, "
            "AVG(COALESCE(ayuda,0)) AS ay, MAX(creado) AS ult "
            "FROM intentos WHERE habilidad=?", (habilidad,)).fetchone()
        n = f["n"] if f else 0
        if not n:
            return
        seguidos = 0
        for r in c.execute("SELECT acierto, ayuda FROM intentos WHERE habilidad=? "
                           "ORDER BY creado DESC LIMIT 200", (habilidad,)):
            if r["acierto"] and not r["ayuda"]:
                seguidos += 1
            else:
                break
        c.execute(
            "INSERT INTO estado_habilidad(habilidad,tasa,n,sin_ayuda_seguidos,ayuda_media,ultima,recalculado) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(habilidad) DO UPDATE SET "
            "tasa=excluded.tasa, n=excluded.n, sin_ayuda_seguidos=excluded.sin_ayuda_seguidos, "
            "ayuda_media=excluded.ayuda_media, ultima=excluded.ultima, recalculado=excluded.recalculado",
            (habilidad, round(f["ok"] / n, 3), n, seguidos, round(f["ay"] or 0, 2),
             f["ult"], time.time()))


def estado_habilidades() -> dict[str, dict]:
    with bd() as c:
        return {f["habilidad"]: dict(f) for f in c.execute("SELECT * FROM estado_habilidad")}


DIAS_DORMIDO = 7


def album() -> list[dict]:
    """Un cromo por destreza: encendido, dormido o por estrenar.

    No se borra nada. Lo que hace días que no se practica se apaga —la memoria
    se enfría— y se vuelve a encender con la primera vez que se practica. Así el
    álbum tira de volver sin castigar la ausencia (ADR-026).
    """
    destrezas = [h["id"] for h in cargar_habilidades()]
    nombres = {h["id"]: h.get("nombre", h["id"]) for h in cargar_habilidades()}
    est = estado_habilidades()
    ahora = time.time()
    cromos = []
    for d in destrezas:
        e = est.get(d, {})
        n = e.get("n") or 0
        ultima = e.get("ultima") or 0
        if n == 0:
            estado = "por-estrenar"
        elif ahora - ultima > DIAS_DORMIDO * 86400:
            estado = "dormido"
        else:
            estado = "encendido"
        cromos.append({"id": d, "nombre": nombres.get(d, d), "estado": estado,
                       "dias": int((ahora - ultima) / 86400) if ultima else None})
    return cromos


def comido_hoy() -> bool:
    """¿Ya se le ha dado de comer hoy? El día es el del niño, no el del servidor."""
    hoy = time.strftime("%Y-%m-%d")
    return ajustes().get("comida") == hoy


def marcar_comida() -> None:
    with bd() as c:
        c.execute("INSERT INTO ajustes(clave, valor) VALUES('comida', ?) "
                  "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                  (time.strftime("%Y-%m-%d"),))


def intereses() -> list[dict]:
    with bd() as c:
        return [dict(r) for r in c.execute("SELECT * FROM interes ORDER BY tema")]


def _tema_de_interes(rnd: random.Random, ya_usados: set[str]) -> str | None:
    """Tema confirmado por el adulto, ponderado por su peso y sin repetir."""
    libres = [i for i in intereses() if i["confirmado"] and i["tema"] not in ya_usados
              and (i["peso"] or 0) > 0.01]
    if not libres:
        return None
    total = sum(i["peso"] for i in libres)
    punto = rnd.uniform(0, total)
    for i in libres:
        punto -= i["peso"]
        if punto <= 0:
            return i["tema"]
    return libres[-1]["tema"]


def _marcar_tema(tema: str) -> None:
    """El interés decae al usarse: un tema no puede secuestrar todas las sesiones."""
    with bd() as c:
        c.execute("UPDATE interes SET peso=MAX(0.2, peso*0.9), visto=? WHERE tema=?",
                  (time.time(), tema))


def _inicio_penultima_sesion() -> float:
    with bd() as c:
        filas = [f[0] for f in c.execute("SELECT inicio FROM sesiones ORDER BY id DESC LIMIT 2")]
    return filas[-1] if len(filas) == 2 else time.time()


# Sube cuando cambia la forma del plan (orden de escalones, número de pasos).
# Las sesiones guardan su plan en la base: sin esto, un plan viejo se arrastra
# para siempre y el niño ve la misma pantalla tres veces.
PLAN_VERSION = 6
# Destrezas de leer (sílabas y letras): cada sesión lleva tres pasos de estas.
LECTURA = {"CR-2", "CR-7"}
SILABAS = "CR-2"


def _escalones(disponibles: list[dict], base: int) -> list[int]:
    """Cuatro escalones que suben sin repetir la misma pantalla cuatro veces."""
    try:
        varia = any(generador.variar(a, 2, "prueba") for a in disponibles)
    except Exception:
        varia = False
    if len(disponibles) > 1 or varia:
        return [base, base, min(3, base + 1), min(3, base + 1)]
    # Una sola actividad y sin cambio de objetos: el escalón es lo único que
    # cambia la pantalla, así que no puede repetirse.
    escalera = sorted({base, max(base, 2), 3})
    return escalera if len(escalera) > 1 else [escalera[0], escalera[0]]


def elegir_plan(semilla: str | None = None) -> list[dict]:
    """Doce pasos con la regla 70/20/10 y memoria entre sesiones.

    - 10 de refuerzo: la habilidad floja, con el nivel subiendo paso a paso.
    - 1 de mantenimiento: una consolidada que hace dos sesiones que no se toca.
    - 1 de exploración: un tema que le gusta al niño, con la misma destreza.

    Doce y no seis porque seis pasos se acaban en minuto y medio: el arco tiene
    que durar la sesión entera (ADR-025).

    El plan se genera una vez y se guarda en la sesión: recargar no lo cambia y
    la semilla lo hace reproducible. Sin memoria (tablas `estado_habilidad` e
    `interes`) el reparto no tiene de dónde elegir.
    """
    rnd = random.Random(semilla) if semilla else random.Random()
    acts = [a for a in cargar_actividades() if a.get("estado") in ("propuesto", "aprobado")]
    if not acts:
        return []

    por_habilidad: dict[str, list[dict]] = {}
    for a in acts:
        por_habilidad.setdefault(a["habilidad"], []).append(a)

    dom = dominio()
    est = estado_habilidades()

    def puntua(h: str) -> float:
        p = dom.get(h, {}).get("p", 0.5)
        en_banda = 0.45 <= p <= 0.85          # lo que está a punto de aprenderse
        return (0 if en_banda else 1, p)       # primero la banda, luego lo más flojo

    orden = sorted(por_habilidad, key=lambda h: puntua(h))
    foco = orden[0]
    # Si la segunda más floja está a menos de una décima, el foco rota entre
    # las dos: con el foco fijo, todas las sesiones seguidas caen en la misma
    # destreza y la app parece que solo sabe hacer una cosa. Solo dentro del
    # mismo tramo: una destreza consolidada fuera de banda (contar en 0,88) no
    # puede quitarle el foco por azar a la que de verdad necesita práctica
    # (leer sílabas en 0,79), o la sesión entera sale de contar.
    if len(orden) > 1:
        t0, p0 = puntua(orden[0])
        t1, p1 = puntua(orden[1])
        if t0 == t1 and abs(p1 - p0) <= 0.1 and rnd.random() < 0.5:
            foco = orden[1]
    base = _nivel_para(dom.get(foco, {}).get("p", 0.5))
    escalones = _escalones(por_habilidad[foco], base)

    # Mantenimiento: consolidada (≥80 % sin ayuda, ≥4 intentos) y sin practicar
    # desde antes de la penúltima sesión.
    limite = _inicio_penultima_sesion()
    candidatas = [
        h for h in por_habilidad
        if h != foco
        and est.get(h, {}).get("tasa", 0) >= 0.8
        and est.get(h, {}).get("n", 0) >= 4
        and (est.get(h, {}).get("ultima") or 0) < limite
    ]
    candidatas.sort(key=lambda h: est.get(h, {}).get("ultima") or 0)
    mantenimiento = candidatas[0] if candidatas else None

    # Exploración: tema confirmado por el adulto; si la destreza del día tiene
    # una actividad con ese tema, manda esa (el tema cambia el objeto, no lo que
    # se aprende).
    tema = _tema_de_interes(rnd, set())
    exploracion = None
    if tema:
        mismo_tema = [a for a in por_habilidad[foco] if a.get("tema") == tema]
        otros = [a for a in acts if a.get("tema") == tema]
        if mismo_tema:
            exploracion = rnd.choice(mismo_tema)
        elif otros:
            exploracion = rnd.choice(otros)
        if exploracion:
            _marcar_tema(tema)

    # Doce pasos, como el arco de Synthesis: dos de calentamiento, seis que suben
    # de nivel, mantenimiento a mitad, y dos finales con el reto. El arco visible
    # crece y la sesión llega a los doce minutos sin estirar un paso seis veces.
    # Tres pasos fijos de lectura (sílabas/letras) aunque el foco sea la suma:
    # sin esto un plan entero podía salir de sumas y ni una pantalla de leer.
    bloques = ["refuerzo", "lectura", "calculo", "refuerzo", "lectura", "refuerzo",
               "mantenimiento", "refuerzo", "exploracion", "calculo", "lectura", "refuerzo"]
    # Huecos fijos de lectura (3) y de cálculo (2). Si el foco YA es leer
    # sílabas, las plazas de lectura sobran (el refuerzo las cubre) y vuelven a
    # refuerzo; si no hay lectura en el banco, lo mismo. Pero si el foco es leer
    # letras, las plazas se quedan: son el único sitio donde entra sílabas.
    if not any(a["habilidad"] in LECTURA for a in acts) or foco == SILABAS:
        bloques = [b if b != "lectura" else "refuerzo" for b in bloques]
    if not any(a["habilidad"] == "DE-12" for a in acts):
        bloques = [b if b != "calculo" else "refuerzo" for b in bloques]
    # El nivel de cada paso de refuerzo: empieza por debajo de su banda, sube y
    # termina por encima. Lo que el niño ve es una escalera, no seis pantallas
    # iguales.
    rampa = [max(1, base - 1), base, base, base, min(3, base + 1), min(3, base + 1),
             min(3, base + 1), None, min(3, base + 1), None, min(3, base + 2), min(3, base + 2)]
    # Con doce bloques el mantenimiento va en el octavo y la exploración en el
    # décimo: si no hay candidata, ese hueco vuelve al refuerzo.
    if mantenimiento is None:
        bloques[6] = "refuerzo"
    if exploracion is None:
        bloques[8] = "refuerzo"

    pasos: list[dict] = []
    anterior = None
    i_escalon = 0
    i_lectura = 0
    usos: dict[str, int] = {}
    for i, bloque in enumerate(bloques):
        if bloque == "mantenimiento":
            act = rnd.choice(por_habilidad[mantenimiento])
            nivel = _nivel_para(dom.get(mantenimiento, {}).get("p", 0.6))
        elif bloque == "exploracion":
            act = exploracion
            nivel = max(1, base - 1) if exploracion["habilidad"] == foco else _nivel_para(
                dom.get(exploracion["habilidad"], {}).get("p", 0.6))
        elif bloque == "calculo":
            sumas = [a for a in acts if a["habilidad"] == "DE-12" and a["id"] != anterior]
            if sumas:
                act = rnd.choice(sumas)
                nivel = _nivel_para(dom.get("DE-12", {}).get("p", 0.5))
            else:
                act = rnd.choice([a for a in por_habilidad[foco] if a["id"] != anterior] or por_habilidad[foco])
                nivel = base
        elif bloque == "lectura":
            # Sílabas primero y alternando con letras en los tres huecos: antes
            # elegía al azar entre CR-2 (una actividad) y CR-7 (dos), así que
            # sílabas podía salir una sola vez y en el último hueco, sin que
            # el niño llegara a verla.
            lec = [a for a in acts if a["habilidad"] in LECTURA and a["id"] != anterior]
            silabas = [a for a in lec if a["habilidad"] == SILABAS]
            letras = [a for a in lec if a["habilidad"] != SILABAS]
            if silabas and (i_lectura % 2 == 0 or not letras):
                act = rnd.choice(silabas)
            elif letras:
                act = rnd.choice(letras)
            else:
                act = rnd.choice([a for a in por_habilidad[foco] if a["id"] != anterior] or por_habilidad[foco])
            i_lectura += 1
            nivel = _nivel_para(dom.get(act["habilidad"], {}).get("p", 0.4))
        else:
            nivel = rampa[i] if rampa[i] else escalones[i_escalon % len(escalones)]
            i_escalon += 1
            candidatas_paso = [a for a in por_habilidad[foco] if a["id"] != anterior]
            # Cada tercer paso de refuerzo lo pone otra destreza: si no, con el
            # foco en suma (o en reparto) la sesión entera es la misma familia
            # de pantalla doce veces. Y si el foco solo tiene una actividad,
            # los impares también salen a otra destreza.
            otra = None
            if i % 3 == 2 or not candidatas_paso:
                otras = [a for a in acts if a["habilidad"] != foco and a["id"] != anterior]
                # Contar consolidado (lo que el adulto ya ve dominado, igual
                # que en /practica) no rellena huecos: si no, el reparto se
                # los lleva contar y la sesión sale con cinco pasos de contar.
                sin_conta = [a for a in otras
                             if not (a["habilidad"] in ("DE-1", "DE-2")
                                     and dom.get(a["habilidad"], {}).get("p", 0) >= 0.9
                                     and dom.get(a["habilidad"], {}).get("n", 0) >= 6)]
                if sin_conta:
                    otras = sin_conta
                # Reparte entre destrezas, no entre actividades: ordenar por
                # puntua dejaba siempre las primeras del banco (las de contar)
                # y las que ya han salido esta sesión no vuelven a tocar.
                habs = sorted({a["habilidad"] for a in otras},
                              key=lambda h: (usos.get(h, 0), puntua(h)))
                if habs and (i % 3 == 2 or i % 2 == 1):
                    h = rnd.choice(habs[:3])
                    otra = rnd.choice([a for a in otras if a["habilidad"] == h])
            if otra is not None:
                act = otra
                nivel = _nivel_para(dom.get(act["habilidad"], {}).get("p", 0.6))
            elif candidatas_paso:
                act = rnd.choice(candidatas_paso)
            else:
                act = por_habilidad[foco][0]

        # Ninguna destreza más de 5 veces: si el foco es lectura (o suma), la
        # sesión no puede ser doce pantallas de lo mismo.
        if usos.get(act["habilidad"], 0) >= 5:
            otras = [a for a in acts if a["habilidad"] != act["habilidad"] and a["id"] != anterior]
            if otras:
                otras.sort(key=lambda a: (usos.get(a["habilidad"], 0), puntua(a["habilidad"])))
                act = rnd.choice(otras[:4])
                nivel = _nivel_para(dom.get(act["habilidad"], {}).get("p", 0.6))
        if act["habilidad"] == "DE-12" and usos.get("DE-12", 0) >= 4:
            otras = [a for a in acts if a["habilidad"] != "DE-12" and a["id"] != anterior]
            if otras:
                otras.sort(key=lambda a: (usos.get(a["habilidad"], 0), puntua(a["habilidad"])))
                act = rnd.choice(otras[:4])
                nivel = _nivel_para(dom.get(act["habilidad"], {}).get("p", 0.6))
        usos[act["habilidad"]] = usos.get(act["habilidad"], 0) + 1
        anterior = act["id"]
        paso = dict(act)
        paso["_nivel"] = nivel
        paso["_paso"] = i + 1
        paso["_final"] = i == len(bloques) - 1
        paso["_habilidad_foco"] = foco
        paso["_bloque"] = bloque
        paso["_plan"] = PLAN_VERSION
        pasos.append(paso)
    return pasos

def companero_de(fila) -> dict:
    try:
        return json.loads(fila["companero"])
    except Exception:
        return COMPANEROS[0]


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


def presupuesto_de(fila) -> int:
    """Minutos del ajuste más la prórroga que el adulto haya autorizado con PIN."""
    try:
        extra = float(fila["prorroga"] or 0)
    except (KeyError, IndexError, TypeError, ValueError):
        extra = 0.0
    return int(minutos_de(ajustes()) * 60 + extra)


def queda_tiempo(fila) -> bool:
    return not fila["inicio"] or (time.time() - fila["inicio"]) < presupuesto_de(fila)


def minutos_de(ajustes: dict) -> int:
    return int(ajustes.get("minutos", MINUTOS))


def ajustes() -> dict:
    with bd() as c:
        return {f["clave"]: f["valor"] for f in c.execute("SELECT * FROM ajustes")}


def _total_items(act: dict, escalon: dict) -> int:
    """Cuántas piezas manda la escena.

    Las mecánicas viejas ya traían `maximo`/`total`; las nuevas (suma,
    descomposición, trazo) lo dicen con sus propios campos y sin esto el
    contador de la escena se quedaba en tres.
    """
    for clave in ("maximo", "rojas", "total", "total_nido"):
        if escalon.get(clave):
            return int(escalon[clave])
    if act.get("mecanica") == "elegir":
        a, b = escalon.get("a"), escalon.get("b")
        if isinstance(a, int) and isinstance(b, int):
            return a + b
        if isinstance(escalon.get("visibles"), int):
            return int(escalon["visibles"])
        return 1
    if act.get("mecanica") == "trazo":
        return len(escalon.get("glifos") or (act.get("parametros") or {}).get("glifos") or []) or 1
    return 3


def aplicar_variedad(act: dict, escalon: dict, cambios: dict) -> tuple[dict, dict]:
    """Mete los cambios del generador en la actividad y el escalón.

    La voz solo cambia si el generador la trae: la suma deja la frase del YAML.
    """
    act = dict(act)
    voz = {k: cambios[k] for k in ("instruccion", "refuerzo", "ayuda", "cierre") if k in cambios}
    if voz:
        act["voz"] = {**act["voz"], **voz}
    escalon = dict(escalon)
    if cambios.get("imagenes"):
        escalon["imagenes"] = cambios["imagenes"]
    for clave in ("maximo", "total", "validos", "a", "b", "cifra", "grupos",
                  "palabra", "silabas", "letra", "opciones", "patron",
                  "visibles", "total_nido"):
        if clave in cambios:
            escalon[clave] = cambios[clave]
    return act, escalon


def _clave_repeticion(act: dict):
    """La misma destreza/modo no debe repetir su valor en pasos seguidos."""
    p = act.get("parametros") or {}
    if act.get("mecanica") == "contar-y-elegir":
        return ("contar", act.get("habilidad"))
    if act.get("mecanica") == "elegir":
        return ("elegir", p.get("modo"))
    if act.get("mecanica") == "arrastrar-a-la-caja" and p.get("patron"):
        return ("patron",)
    return None


def _valor_de_cambios(act: dict, cambios: dict | None):
    if not cambios:
        return None
    p = act.get("parametros") or {}
    if act.get("mecanica") == "contar-y-elegir":
        imgs = cambios.get("imagenes") or []
        return (imgs[0].split("-")[0] if imgs else None, cambios.get("maximo"))
    if act.get("mecanica") == "elegir":
        modo = p.get("modo")
        if modo == "suma":
            return (cambios.get("a"), cambios.get("b"))
        if modo == "cifra":
            imgs = cambios.get("imagenes") or []
            return (cambios.get("cifra"), imgs[0].split("-")[0] if imgs else None)
        if modo == "descomponer":
            return (cambios.get("total_nido"), cambios.get("visibles"))
        if modo == "letra":
            return cambios.get("letra")
        return cambios.get("palabra")
    if act.get("mecanica") == "arrastrar-a-la-caja" and p.get("patron"):
        return tuple(cambios.get("patron") or []) or None
    return None


def _par_anterior(plan: list, sesion_id, indice: int, act: dict):
    """Valor que se mostró en el último paso de la misma destreza/modo.

    El generador es determinista por (sesión, índice): se reconstruye la cadena
    de pasos anteriores con su propio `evitar` (antes se recalculaba el paso
    anterior sin él y solo si era la misma actividad, así que el paso 0 se
    trataba como YAML fijo y contar/cifra/letra/patrón/nido no evitaban nada).
    """
    clave = _clave_repeticion(act)
    if clave is None or indice <= 0:
        return None
    memo: dict[int, object] = {}

    def valor(idx: int):
        if idx in memo:
            return memo[idx]
        a = plan[idx]
        nivel = a.get("_nivel", 1)
        cl = _clave_repeticion(a)
        prev = None
        if cl is not None:
            for j in range(idx - 1, -1, -1):
                if _clave_repeticion(plan[j]) == cl:
                    prev = valor(j)
                    break
        try:
            cambios = generador.variar(a, nivel, f"{sesion_id}:{idx}", prev)
        except Exception:
            cambios = None
        memo[idx] = _valor_de_cambios(a, cambios)
        return memo[idx]

    for j in range(indice - 1, -1, -1):
        if _clave_repeticion(plan[j]) == clave:
            return valor(j)
    return None


def _contexto_juego(fila: sqlite3.Row, indice: int) -> dict | None:
    plan = json.loads(fila["plan"])
    if plan and plan[0].get("_plan") != PLAN_VERSION:
        # Plan de una versión anterior: se rehace y se guarda. El niño pierde
        # el punto en el que estaba, pero deja de ver la misma pantalla
        # repetida y de quedarse sin salida.
        plan = elegir_plan(semilla=str(time.time_ns()))
        try:
            with bd() as c:
                c.execute("UPDATE sesiones SET plan=? WHERE id=?",
                          (json.dumps(plan, ensure_ascii=False), fila["id"]))
        except Exception as exc:
            print(f"[tutor] plan no guardado: {type(exc).__name__}: {exc}")
        indice = max(0, min(indice, len(plan) - 1)) if plan else 0
    if not plan or indice >= len(plan):
        return None
    act = plan[indice]
    nivel = act.get("_nivel", 1)
    escalon = dict(act["escalones"][min(nivel - 1, len(act["escalones"]) - 1)])

    # Los escalones de formas traen «cuántos círculos» y «qué formas», pero no
    # la lista de dibujos: el YAML de la actividad tiene una fija de cuatro y
    # por eso los tres niveles salían idénticos. Aquí se compone la lista del
    # escalón, que es lo que hace que subir de nivel se note en pantalla.
    if escalon.get("formas") and not escalon.get("imagenes"):
        circulos = int(escalon.get("circulos") or 1)
        otras = [f for f in escalon["formas"] if f != "circulo"]
        imgs = [f"huevo-circulo-{i + 1}" for i in range(circulos)]
        imgs += [f"huevo-{f}-1" for f in otras]
        escalon["imagenes"] = imgs
        escalon["validos"] = [i for i in imgs if i.startswith("huevo-circulo")]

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
    # Variedad: la misma idea con otros objetos, para que cinco pasos no sean
    # cinco veces la misma pantalla. Determinista por sesión y paso: recargar
    # enseña lo mismo, pero mañana cambia. También el paso 0: si no, la primera
    # pantalla de la sesión salía con los datos fijos del YAML y la cifra 8
    # podía venir con la voz «Toca el grupo de seis» (instrucción del nivel 1).
    try:
        evitar = _par_anterior(plan, fila["id"], indice, act) if indice > 0 else None
        cambios = generador.variar(act, nivel, f"{fila['id']}:{indice}", evitar)
        if cambios:
            act, escalon = aplicar_variedad(act, escalon, cambios)
            act["_generada"] = True
    except Exception as exc:
        print(f"[tutor] variedad no aplicada: {type(exc).__name__}: {exc}")

    total = _total_items(act, escalon)
    return {
        "actividad": act, "escalon": escalon, "indice": indice,
        # La previa pinta doce puntos como una sesión de verdad; si no, el
        # encabezado no se parece al que verá el niño y no prueba nada.
        "total_actividades": 12 if act.get("_previa") else len(plan), "presupuesto": presupuesto_de(fila),
        "companero": companero_de(fila), "paso": act.get("_paso", indice + 1),
        "final": bool(act.get("_final")), "habilidad_foco": act.get("_habilidad_foco", ""),
        "inicio": fila["inicio"], "total_items": total,
        "pronuncia": cargar_pronunciacion(), "preview": False,
    }


def _respuesta_juego(request: Request, fila: sqlite3.Row, indice: int, mensaje: str = ""):
    # Recargar la página no reabre una sesión agotada.
    if fila["inicio"] and not queda_tiempo(fila):
        return RedirectResponse("/fin?motivo=tiempo", status_code=303)
    contexto = _contexto_juego(fila, indice)
    if contexto is None:
        return RedirectResponse("/fin", status_code=303)
    return plantillas.TemplateResponse(request, "juego.html", contexto)


@app.get("/api/paso")
def api_paso(request: Request, i: int = 0):
    """Fragmento de la escena: la sesión se juega sin recargar la página, para
    que el audio no pida un toque de permiso en cada paso."""
    fila = _exige(request)
    # El presupuesto manda sobre el plan. Sin esto, recargar o encadenar pasos
    # alargaba la sesión hasta agotar el banco: los 12 minutos dependían de la
    # suerte del plan.
    if fila["inicio"] and not queda_tiempo(fila):
        return JSONResponse({"fin": True, "motivo": "tiempo"})
    contexto = _contexto_juego(fila, i)
    if contexto is None:
        return JSONResponse({"fin": True})
    html = plantillas.get_template("_escena.html").render(contexto)
    return JSONResponse({
        "html": html,
        "indice": i,
        "paso": contexto["paso"],
        "total": contexto["total_actividades"],
        "final": contexto["final"],
        "companero": contexto["companero"]["nombre"],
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


@app.get("/practica")
def practica(request: Request):
    """Batería completa, sin el corte de doce minutos.

    Veinticuatro pasos encadenados del mismo plan (70/20/10) y casi una hora de
    presupuesto: para repasar de verdad o para probar contenido sin esperar al
    corte. No toca los ajustes del día a día.
    """
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        return RedirectResponse("/adulto", status_code=303)
    # La batería recorre TODAS las actividades, no seis veces el foco del día:
    # repetir la misma pantalla hace pensar que la app no avanza.
    acts = [a for a in cargar_actividades() if a.get("estado") in ("propuesto", "aprobado")]
    dom = dominio()
    rnd = random.Random(time.time_ns())
    orden = list(acts)
    rnd.shuffle(orden)
    plan = []
    while len(plan) < 24 and orden:
        for a in orden:
            if len(plan) >= 24:
                break
            paso = dict(a)
            paso["_nivel"] = _nivel_para(dom.get(a["habilidad"], {}).get("p", 0.6))
            paso["_paso"] = len(plan) + 1
            paso["_final"] = False
            paso["_habilidad_foco"] = a["habilidad"]
            paso["_bloque"] = "practica"
            paso["_plan"] = PLAN_VERSION
            plan.append(paso)
        rnd.shuffle(orden)
    # El conteo hasta 5 va sobrado (el adulto: «un niño de esa edad lo tiene
    # dominado»). Si DE-1/DE-2 están consolidadas, en la batería salen una vez
    # cada una y esos huecos los ocupa la suma corta, que es lo que toca ahora.
    consolidada = {h for h, d in dom.items() if d.get("p", 0) >= 0.9 and d.get("n", 0) >= 6}
    sumas = [a for a in acts if a.get("habilidad") == "DE-12"]
    vistas: set[str] = set()
    puestos = 0
    if sumas:
        for i, a in enumerate(plan):
            hab = a.get("habilidad")
            if hab in ("DE-1", "DE-2") and hab in consolidada:
                # Solo cuatro huecos y nunca dos sumas seguidas: con un solo
                # ejercicio de suma, ocho seguidos sería otro «siempre lo mismo».
                if (hab in vistas and puestos < 4
                        and (i == 0 or plan[i - 1].get("habilidad") != "DE-12")):
                    plan[i] = {**sumas[puestos % len(sumas)], "_nivel": 1,
                               "_paso": i + 1, "_final": False, "_habilidad_foco": "DE-12",
                               "_bloque": "practica", "_plan": PLAN_VERSION}
                    puestos += 1
                    continue
                vistas.add(hab)
    for i, a in enumerate(plan):
        a["_paso"] = i + 1
        a["_final"] = i == len(plan) - 1
    comp = random.choice(COMPANEROS)
    with bd() as c:
        cur = c.execute("INSERT INTO sesiones(inicio, plan, mision, companero, prorroga) VALUES(?,?,?,?,?)",
                        (time.time(), json.dumps(plan, ensure_ascii=False), plan[-1]["mision"],
                         json.dumps(comp, ensure_ascii=False), 45 * 60))
        sid = cur.lastrowid
    resp = RedirectResponse("/j/0", status_code=303)
    resp.set_cookie(COOKIE, f"{sid}.{_firma(str(sid))}", httponly=True, samesite="lax", max_age=7200)
    return resp


@app.get("/entrar", response_class=HTMLResponse)
def entrar_form(request: Request):
    return plantillas.TemplateResponse(request, "entrar.html", {"error": ""})


@app.post("/entrar")
def entrar(request: Request, clave: str = Form("")):
    if not hmac.compare_digest(clave.strip(), CLAVE):
        return plantillas.TemplateResponse(request, "entrar.html",
                                           {"error": "Esa no es la contraseña."}, status_code=401)
    with bd() as c:
        plan = elegir_plan(semilla=str(time.time_ns()))
        comp = random.choice(COMPANEROS)
        cur = c.execute("INSERT INTO sesiones(inicio, plan, mision, companero) VALUES(?,?,?,?)",
                        (time.time(), json.dumps(plan, ensure_ascii=False), plan[-1]["mision"],
                         json.dumps(comp, ensure_ascii=False)))
        sid = cur.lastrowid
    try:
        imagenes = cargar_imagenes()
        compositor.prefetch(plan[:6], {}, imagenes, evitar=[a["voz"]["instruccion"] for a in plan])
    except Exception as exc:
        print(f"[tutor] precarga de variantes: {type(exc).__name__}: {exc}")

    resp = RedirectResponse("/v2", status_code=303)
    resp.set_cookie(COOKIE, f"{sid}.{_firma(str(sid))}", httponly=True, samesite="lax", max_age=3600)
    return resp


@app.get("/", response_class=HTMLResponse)
def portada(request: Request):
    fila = sesion(request)
    if fila is None:
        return RedirectResponse("/entrar", status_code=303)
    if fila["fin"]:
        return RedirectResponse("/fin", status_code=303)
    return RedirectResponse("/v2", status_code=303)


@app.get("/ver/{ident}", response_class=HTMLResponse)
def ver(request: Request, ident: str, nivel: int = 1, pin: str = ""):
    """La previa de v1 se retiró: ahora abre la del Jardín de luces."""
    return RedirectResponse(f"/v2/ver/{ident}?nivel={nivel}&pin={pin}", status_code=303)


def _ver_v1(request: Request, ident: str, nivel: int = 1, pin: str = ""):
    """Vista previa antigua (v1), sin ruta. Se guarda por si hay que mirarla.

    `?nivel=2` abre ese escalón: los fallos de contenido viven en un nivel
    concreto (el nido con dos escondidas no se parece al de una), y revisar
    siempre el primero deja media actividad sin mirar.
    """
    # El PIN sirve para abrir una vista previa suelta (enlace del panel o una
    # captura desde otro sitio): misma clave que el panel, ni un atajo nuevo.
    if not (hmac.compare_digest(pin or "", PIN) or
            request.cookies.get(COOKIE_ADULTO) == _firma("adulto")):
        return RedirectResponse("/adulto", status_code=303)
    act = next((a for a in cargar_actividades() if a["id"] == ident), None)
    if act is None:
        raise HTTPException(404)
    act = dict(act)
    escalones = act.get("escalones") or [{}]
    nivel = max(1, min(int(nivel or 1), len(escalones)))
    act["_nivel"] = nivel
    escalon = escalones[nivel - 1]
    # La previa enseña una variante como la que tocaría en sesión: si no, la suma
    # salía siempre con el par fijo del YAML (2+1 en el nivel 2) y parecía que la
    # variedad no estaba arreglada. Cambia al recargar.
    try:
        cambios = generador.variar(act, nivel, f"ver:{ident}:{nivel}:{time.time_ns() % 997}")
        if cambios:
            act, escalon = aplicar_variedad(act, escalon, cambios)
    except Exception as exc:
        print(f"[tutor] previa sin variedad: {type(exc).__name__}: {exc}")
    total = _total_items(act, escalon)
    return plantillas.TemplateResponse(request, "juego.html", {
        "actividad": act, "escalon": escalon, "indice": 0,
        # 12 como en una sesión de verdad: si no, la previa esconde lo que el
        # encabezado hace a 390 px con doce pasos (estiraba la página a 473).
        "total_actividades": 12, "presupuesto": 3600,
        "inicio": time.time(), "mensaje": "", "total_items": total, "preview": True,
        "companero": COMPANEROS[2], "paso": 1, "final": False, "habilidad_foco": act["habilidad"],
        "pronuncia": cargar_pronunciacion()})


@app.get("/j/{indice}")
def jugar(request: Request, indice: int):
    _exige(request)
    # El juego de v1 se retiró: todos los pasos se juegan en el Jardín de luces.
    return RedirectResponse(f"/v2?i={indice}", status_code=303)


_ARTE_COMPANERO = {"rex": "r-dino", "piko": "r-pelota", "zum": "r-cohete"}


def _ctx_companero(fila) -> dict:
    comp = companero_de(fila)
    return {"companero": comp,
            "companero_arte": _ARTE_COMPANERO.get(comp.get("id"), "r-cohete")}


@app.get("/v2", response_class=HTMLResponse)
def juego_v2(request: Request):
    """Jardín de luces: front-end nuevo (v2), lee /api/escena en JSON."""
    fila = _exige(request)
    return plantillas.TemplateResponse(request, "v2.html", _ctx_companero(fila))


@app.get("/v2/ver/{ident}", response_class=HTMLResponse)
def ver_v2(request: Request, ident: str, nivel: int = 1, pin: str = ""):
    """Vista previa de una actividad en el Jardín de luces (v2).

    Misma llave que /ver: abre una sesión de un solo paso marcada como previa
    (no suma intentos ni mueve el dominio) y pinta el front nuevo.
    """
    if not (hmac.compare_digest(pin or "", PIN) or
            request.cookies.get(COOKIE_ADULTO) == _firma("adulto")):
        return RedirectResponse("/adulto", status_code=303)
    act = next((a for a in cargar_actividades() if a["id"] == ident), None)
    if act is None:
        raise HTTPException(404)
    act = dict(act)
    escalones = act.get("escalones") or [{}]
    nivel = max(1, min(int(nivel or 1), len(escalones)))
    paso = dict(act)
    paso["_nivel"] = nivel
    paso["_paso"] = 1
    paso["_final"] = True
    paso["_habilidad_foco"] = act["habilidad"]
    paso["_bloque"] = "previa"
    paso["_plan"] = PLAN_VERSION
    paso["_previa"] = True
    comp = COMPANEROS[2]
    with bd() as c:
        cur = c.execute(
            "INSERT INTO sesiones(inicio, plan, mision, companero, prorroga) VALUES(?,?,?,?,?)",
            (time.time(), json.dumps([paso], ensure_ascii=False), act.get("mision", ""),
             json.dumps(comp, ensure_ascii=False), 3600))
        sid = cur.lastrowid
    resp = plantillas.TemplateResponse(request, "v2.html",
                                      {"companero": comp,
                                       "companero_arte": _ARTE_COMPANERO.get(comp["id"], "r-cohete")})
    resp.set_cookie(COOKIE, f"{sid}.{_firma(str(sid))}", httponly=True, samesite="lax", max_age=600)
    return resp


def _escena_payload(fila, i: int, anotar: bool = True):
    """JSON de la escena `i` (lo comparten /api/escena y /api/intento).

    De paso apunta la fase como vista: así un solo viaje de red por paso basta
    (el intento devuelve la escena siguiente) y /api/salud sigue sabiendo qué
    pantalla se quedó colgada.
    """
    ctx = _contexto_juego(fila, i)
    if ctx is None:
        return None
    act = ctx["actividad"]
    comp = ctx["companero"]
    if anotar and not act.get("_previa"):
        try:
            with bd() as c:
                _fase(c, fila["id"], i, act["id"], vista=time.time())
        except Exception as exc:
            print(f"[v2] vista no anotada: {type(exc).__name__}: {exc}")
    return {
        "indice": i, "paso": ctx["paso"], "total": ctx["total_actividades"],
        "final": bool(ctx["final"]), "total_items": ctx["total_items"],
        "escalon": ctx["escalon"],
        "actividad": {"id": act["id"], "mecanica": act["mecanica"],
                      "modo": (act.get("parametros") or {}).get("modo", ""),
                      "parametros": act.get("parametros") or {},
                      "voz": act.get("voz") or {}, "objetivo": act.get("objetivo", ""),
                      "habilidad": act.get("habilidad", "")},
        "companero": {k: comp.get(k) for k in ("id", "nombre", "emoji", "saludo", "animo", "despedida")},
        "versionImg": version_imagenes(), "versionVoz": version_voz(),
        "presupuesto": ctx["presupuesto"], "inicio": ctx["inicio"],
    }


@app.get("/api/escena")
def api_escena(request: Request, i: int = 0):
    fila = sesion(request)
    if fila is None:
        # 401 en JSON: un 303 aquí, seguido por fetch, acababa en el HTML de
        # /entrar y el cliente se quedaba intentando leer JSON hasta rendirse.
        return JSONResponse({"error": "sesion"}, status_code=401)
    if fila["inicio"] and not queda_tiempo(fila):
        return JSONResponse({"fin": True, "motivo": "tiempo"})
    # `_contexto_juego` ya valida el índice contra el plan (y rehace un plan
    # de versión vieja): no hace falta parsear el JSON dos veces por paso.
    if i < 0:
        return JSONResponse({"fin": True})
    datos = _escena_payload(fila, i)
    if datos is None:
        return JSONResponse({"fin": True})
    return JSONResponse(datos)


@app.post("/api/intento")
def intento(request: Request, cuerpo: dict = Body(...)):
    # def (no async): SQLite es síncrono y en async bloqueaba el event loop.
    fila = sesion(request)
    if fila is None:
        return JSONResponse({"error": "sesion"}, status_code=401)
    if fila["inicio"] and not queda_tiempo(fila):
        return JSONResponse({"fin": True, "motivo": "tiempo"})
    try:
        indice = int(cuerpo.get("indice", 0))
        ms = int(cuerpo.get("ms", 0) or 0)
    except (TypeError, ValueError):
        return JSONResponse({"error": "cuerpo"}, status_code=400)
    acierto = bool(cuerpo.get("acierto"))
    ayuda = cuerpo.get("ayuda", False)
    plan = json.loads(fila["plan"] or "[]")
    if not (0 <= indice < len(plan)):
        return JSONResponse({"fin": True})

    act = plan[indice]
    # ayuda: 0 = solo; 1 = con pista; 2 = guiado (el niño toca lo que le señalamos)
    # 0 = solo, 1 = con pista, 2 = guiado. `bool` es `int` en Python: antes
    # bool(2) lo dejaba en 1 y la bajada de nivel por guiado no existía.
    nivel_ayuda = int(ayuda) if isinstance(ayuda, int) and not isinstance(ayuda, bool) else int(bool(ayuda))
    nivel_ayuda = max(0, min(2, nivel_ayuda))
    repetido = False
    if not act.get("_previa"):
        # Todo en UNA transaccion y la fase se reclama con UPDATE condicional:
        # dos POST simultaneos del mismo indice ya no registran dos intentos
        # ni mueven el nivel dos veces.
        with bd() as c:
            _fase(c, fila["id"], indice, act["id"])
            cur = c.execute(
                "UPDATE fases SET completado=1, acierto=?, ayuda=?, ms=?, fin=? "
                "WHERE sesion=? AND indice=? AND COALESCE(completado,0)=0",
                (int(acierto), nivel_ayuda, ms, time.time(), fila["id"], indice))
            repetido = cur.rowcount == 0
            if not repetido:
                c.execute("INSERT INTO intentos(sesion,actividad,habilidad,acierto,ayuda,ms,creado) "
                          "VALUES(?,?,?,?,?,?,?)",
                          (fila["id"], act["id"], act["habilidad"], int(acierto), nivel_ayuda, ms, time.time()))
                # La previa no es un intento: no suma ni mueve el dominio.
                actualizar_dominio(act["habilidad"], acierto and nivel_ayuda == 0, nivel_ayuda > 0, conexion=c)
                    # Adaptación dentro de la sesión, no al día siguiente: si resuelve
                # sin ayuda, el siguiente paso sube; si le señalamos, baja.
                if indice + 1 < len(plan):
                    delta = 1 if (acierto and nivel_ayuda == 0) else (-1 if nivel_ayuda >= 2 else 0)
                    siguiente = plan[indice + 1]
                    siguiente["_nivel"] = max(1, min(3, int(siguiente.get("_nivel", 1)) + delta))
                c.execute("UPDATE sesiones SET plan=? WHERE id=?",
                          (json.dumps(plan, ensure_ascii=False), fila["id"]))
    if not act.get("_previa") and not repetido:
        print(f"[v2] fase sesion={fila['id']} paso={indice + 1} completada {act['id']} "
              f"acierto={int(acierto)} ayuda={nivel_ayuda} ms={ms}", flush=True)
    siguiente = indice + 1
    escena: dict = {"fin": True}
    if siguiente < len(plan):
        try:
            # El plan pudo cambiar (nivel adaptado arriba): se relee la fila.
            with bd() as c:
                fila = c.execute("SELECT * FROM sesiones WHERE id=?", (fila["id"],)).fetchone()
            escena = _escena_payload(fila, siguiente) or {"fin": True}
        except Exception as exc:
            print(f"[v2] escena siguiente no adelantada: {type(exc).__name__}: {exc}", flush=True)
    return JSONResponse({"siguiente": f"/j/{siguiente}" if siguiente < len(plan) else "/fin",
                         "refuerzo": (act["voz"].get("refuerzo") or [""])[0] if acierto else "",
                         "escena": escena})


@app.post("/api/vista")
def api_vista(request: Request, cuerpo: dict = Body(...)):
    """Latido de fase: la escena `indice` se acaba de pintar en la pantalla.

    /api/intento dice que se completó; esto, que se llegó a ver. Una fase con
    vista y sin completado es una pantalla colgada (y así se detecta sin
    mirar la consola del niño).
    """
    fila = sesion(request)
    if fila is None:
        return JSONResponse({"error": "sesion"}, status_code=401)
    indice = int(cuerpo.get("indice", 0))
    plan = json.loads(fila["plan"] or "[]")
    if not 0 <= indice < len(plan):
        return JSONResponse({"error": "indice"}, status_code=400)
    act = plan[indice]
    with bd() as c:
        _fase(c, fila["id"], indice, act["id"], vista=time.time())
    print(f"[v2] fase sesion={fila['id']} paso={indice + 1} vista {act['id']}", flush=True)
    return JSONResponse({"ok": True})


@app.get("/api/salud")
def api_salud(request: Request, sesion_id: int = 0, pin: str = ""):
    """Métricas de avance: paso, vista, completado, acierto, ms y colgadas."""
    fila = sesion(request)
    if fila is None:
        if not (hmac.compare_digest(pin or "", PIN) or
                request.cookies.get(COOKIE_ADULTO) == _firma("adulto")):
            raise HTTPException(303, headers={"Location": "/entrar"})
        with bd() as c:
            r = c.execute("SELECT id FROM sesiones ORDER BY id DESC LIMIT 1").fetchone() \
                if not sesion_id else {"id": sesion_id}
            if r is None:
                return JSONResponse({"error": "sin sesión"}, status_code=404)
            ses = c.execute("SELECT * FROM sesiones WHERE id=?", (int(r["id"]),)).fetchone()
    else:
        ses = fila
    if ses is None:
        return JSONResponse({"error": "sin sesión"}, status_code=404)
    sid = int(ses["id"])
    with bd() as c:
        fases = [dict(x) for x in c.execute("SELECT * FROM fases WHERE sesion=? ORDER BY indice", (sid,))]
    plan = json.loads(ses["plan"] or "[]")
    por_indice = {f["indice"]: f for f in fases}
    pasos = []
    for i, p in enumerate(plan):
        f = por_indice.get(i, {})
        pasos.append({"paso": i + 1, "actividad": p["id"], "vista": bool(f.get("vista")),
                      "completado": bool(f.get("completado")), "acierto": f.get("acierto"),
                      "ayuda": f.get("ayuda"), "ms": f.get("ms"),
                      "colgada": (bool(f.get("vista")) and not f.get("completado")
                                  and (time.time() - (f.get("vista") or 0)) > 120)})
    return JSONResponse({"sesion": sid, "total": len(plan),
                         "completados": sum(1 for x in pasos if x["completado"]),
                         "colgadas": [x["paso"] for x in pasos if x["colgada"]],
                         "pasos": pasos})


MISION_ARTE = {
    "mision-de1-futbol": "r-balon-azul",
    "mision-de1-pokeballs": "r-pokebol-roja",
    "mision-de1-mesa": "r-tenedor",
    "mision-de2-huellas": "r-huella",
    "mision-de10-capas": "r-capa-roja",
    "mision-de3-galletas": "r-galleta",
    "mision-de5-circulos": "r-huevo-circulo",
    "mision-de6-collar": "r-caja",
    "mision-de11-huevos": "r-huevo-cuadrado",
    "mision-de12-suma": "r-balon-rojo",
    "mision-cr7-letras": "r-casa",
    "mision-cr8-trazo": "r-mano",
}


@app.post("/comer")
def comer(request: Request, motivo: str = Form("")):
    """El último gesto de la sesión: dar de comer al compañero."""
    _exige(request)
    marcar_comida()
    return RedirectResponse("/fin?motivo=tiempo" if motivo == "tiempo" else "/fin",
                            status_code=303)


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
    comido = comido_hoy()
    # Anticipación honesta: mañana se dice lo que toca, no un premio sorpresa.
    # Se anuncia la destreza que está por estrenar; si ya están todas, la que
    # lleva más tiempo dormida.
    cromos = album()
    por_estrenar = [c for c in cromos if c["estado"] == "por-estrenar"]
    dormidos = sorted([c for c in cromos if c["estado"] == "dormido"],
                      key=lambda c: c["dias"] or 0, reverse=True)
    manana = (por_estrenar or dormidos or [{"nombre": ""}])[0]["nombre"]
    # El cierre lo lee el adulto: «DE-2 · 5 de 5» no dice nada. Se usa el
    # nombre de la habilidad del currículo.
    nombres = {h["id"]: h.get("nombre", h["id"]) for h in cargar_habilidades()}
    for h in hechas:
        h["nombre"] = nombres.get(h["habilidad"], h["habilidad"])
    comp = companero_de(fila)
    por_tiempo = (request.query_params.get("motivo") == "tiempo"
                  or (bool(fila["inicio"]) and not queda_tiempo(fila)))
    return plantillas.TemplateResponse(request, "fin.html", {
        "mision": mision, "segundos": segundos, "habilidades": hechas, "comido": comido,
        "manana": manana,
        "companero": comp,
        "companero_arte": _ARTE_COMPANERO.get(comp.get("id"), "r-cohete"),
        "mision_arte": MISION_ARTE.get(fila["mision"], "r-casa") if mision else "r-casa",
        "mision_ok": bool(fila["mision_ok"]), "pronuncia": cargar_pronunciacion(),
        # Solo se ofrece prórroga si el corte fue por tiempo y no se ha usado ya.
        "por_tiempo": por_tiempo,
        "pin_fallido": request.query_params.get("pin") == "no",
        "prorroga": float(fila["prorroga"] or 0)})


@app.post("/prorroga")
def prorroga(request: Request, pin: str = Form(""), minutos: int = Form(5)):
    """Prórroga del adulto: cinco minutos más, con el PIN. Deja rastro."""
    fila = _exige(request)
    if not hmac.compare_digest((pin or "").strip(), PIN):
        return RedirectResponse("/fin?motivo=tiempo&pin=no", status_code=303)
    extra = max(1, min(15, int(minutos or 5))) * 60
    with bd() as c:
        c.execute("UPDATE sesiones SET prorroga=? WHERE id=?", (extra, fila["id"]))
    # Se vuelve al paso donde se cerró, no al principio.
    plan = json.loads(fila["plan"] or "[]")
    with bd() as c:
        hecho = c.execute("SELECT COUNT(*) FROM intentos WHERE sesion=?", (fila["id"],)).fetchone()[0]
    indice = max(0, min(len(plan) - 1, hecho))
    return RedirectResponse(f"/j/{indice}", status_code=303)


@app.post("/fin/mision")
def mision_hecha(request: Request, nota: str = Form(""), motivo: str = Form("")):
    fila = _exige(request)
    with bd() as c:
        c.execute("UPDATE sesiones SET mision_ok=1 WHERE id=?", (fila["id"],))
        if fila["mision"]:
            c.execute("INSERT INTO misiones(id,estado,nota,actualizado) VALUES(?,?,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET estado='hecha', nota=excluded.nota, actualizado=excluded.actualizado",
                      (fila["mision"], "hecha", nota[:300], time.time()))
    return RedirectResponse("/fin?motivo=tiempo" if motivo == "tiempo" else "/fin",
                            status_code=303)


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
    nombres = {h["id"]: h.get("nombre", h["id"]) for h in cargar_habilidades()}
    for f in filas:
        # El adulto lee «DE-3» y no sabe qué es; el nombre del currículo sí.
        f["nombre"] = nombres.get(f["habilidad"], f["habilidad"])
        p = f["a"] / f["n"] if f["n"] else 0
        f["estado"] = "consolidada" if p >= 0.8 and f["n"] >= 4 else ("practicando" if f["n"] >= 2 else "explorando")
        f["pct"] = round(100 * p)
    with bd() as c:
        dichos = [dict(r) for r in c.execute(
            "SELECT creado, actividad, texto FROM dichos ORDER BY id DESC LIMIT 80")]
        avisos = [dict(r) for r in c.execute(
            "SELECT creado, sesion, tipo, datos FROM eventos "
            "WHERE tipo IN ('error','corte','js_error','sin_red') "
            "   OR (tipo='pulso' AND datos LIKE '%\"ok\": false%') "
            "ORDER BY id DESC LIMIT 15")]
    for d in dichos:
        d["hora"] = time.strftime("%H:%M:%S", time.localtime(d["creado"] or 0))
    for a in avisos:
        a["hora"] = time.strftime("%H:%M:%S", time.localtime(a["creado"] or 0))
    return {"bloqueado": False, "dichos": dichos, "habilidades": filas, "misiones": misiones,
            "intereses": intereses(), "estado": estado_habilidades(),
            "sesiones": sesiones, "minutos": round(total_seg / 60), "ajustes": ajustes(),
            "actividades": cargar_actividades(), "avisos": avisos,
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


@app.post("/adulto/interes")
def cambiar_interes(request: Request, tema: str = Form(""), confirmado: int = Form(0)):
    """El adulto marca qué temas le gustan al niño. Solo esos entran al plan."""
    if request.cookies.get(COOKIE_ADULTO) != _firma("adulto"):
        return RedirectResponse("/adulto", status_code=303)
    with bd() as c:
        c.execute("UPDATE interes SET confirmado=? WHERE tema=?", (1 if confirmado else 0, tema))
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
    """SVG por familia de id. Sustituible por foto real sin tocar el contenido.

    Una sola voz visual: vector plano, tinta #161233 de 4 unidades, dos tonos
    del color base (base y sombra al 80 % de luminosidad) y un brillo blanco
    arriba a la izquierda. Sin degradados, filtros ni ids: varias figuras
    conviven en la misma página.
    """
    TINTA = "#161233"

    def tono(hexa: str, f: float = 0.8) -> str:
        h = hexa.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        # la sombra tira a violeta noche, no a gris: es el mismo mundo de color
        return "#%02x%02x%02x" % tuple(
            min(255, int(int(h[i:i + 2], 16) * f + v * (1 - f)))
            for i, v in zip((0, 2, 4), (43, 35, 88)))

    def luz(cx, cy, rx, ry, giro=-30):
        """Brillo: blanco plano, sin contorno, arriba a la izquierda."""
        return (f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#fff" '
                f'fill-opacity=".6" stroke="none" transform="rotate({giro} {cx} {cy})"/>')

    def hoja(cuerpo: str) -> str:
        # misma sombra de apoyo en todas: apoya la figura en el suelo
        return (f'<svg viewBox="0 0 100 100" fill="none" stroke="{TINTA}" '
                f'stroke-width="4" stroke-linejoin="round" stroke-linecap="round">'
                '<ellipse cx="50" cy="95" rx="26" ry="4" fill="#050a1a" fill-opacity=".28" stroke="none"/>'
                f'{cuerpo}</svg>')

    c = _color(ident)

    if ident.startswith("balon"):
        s = tono(c)
        return hoja(f'''
<circle cx="50" cy="50" r="39" fill="{s}" stroke="none"/>
<circle cx="47" cy="46" r="32" fill="{c}" stroke="none"/>
<circle cx="50" cy="50" r="39"/>
<path d="M47 32 L59.4 41 L54.6 55.5 L39.4 55.5 L34.6 41 Z" fill="#fff"/>
<path d="M47 32 V17 M59.4 41 L75 35.8 M54.6 55.5 L64 68.5 M39.4 55.5 L30 68.5 M34.6 41 L19 35.8"/>
{luz(31, 30, 10, 5.5)}''')

    if ident.startswith("pokeball"):
        # el color sale del id: antes era azul o rojo a fuego y «verde» se pintaba roja
        c = _color(ident, "#e23b3b")
        s = tono(c)
        return hoja(f'''
<circle cx="50" cy="50" r="39" fill="{c}" stroke="none"/>
<path d="M72.9 18.4 A39 39 0 0 1 88.6 44.6 Q75 39 70.4 25 Z" fill="{s}" stroke="none"/>
<path d="M11 50 A39 39 0 0 0 89 50 Z" fill="#f2f4fa" stroke="none"/>
<rect x="11" y="46" width="78" height="8" fill="{TINTA}" stroke="none"/>
<circle cx="50" cy="50" r="39"/>
<circle cx="50" cy="50" r="13.5" fill="#fbfcff"/>
<circle cx="50" cy="50" r="6" fill="#dfe5f0" stroke="none"/>
{luz(32, 27, 10, 5.5)}''')

    if ident.startswith("huella"):
        base = "#b98a55"
        s = tono(base)
        dedo = "M44 78 C42 60 42 44 46 32 Q50 27 54 32 C58 44 58 60 56 78 Z"
        garra = "M46 30 L54 30 L50 16 Z"
        return hoja(f'''
<g fill="{base}">
  <path d="{dedo}" transform="rotate(-30 50 82)"/>
  <path d="{dedo}"/>
  <path d="{dedo}" transform="rotate(30 50 82)"/>
</g>
<g fill="{TINTA}" stroke="none">
  <path d="{garra}" transform="rotate(-30 50 82)"/>
  <path d="{garra}"/>
  <path d="{garra}" transform="rotate(30 50 82)"/>
</g>
<ellipse cx="50" cy="82" rx="15" ry="10" fill="{s}" stroke="none"/>
<ellipse cx="48" cy="80" rx="12" ry="7" fill="{base}" stroke="none"/>
<ellipse cx="50" cy="82" rx="15" ry="10"/>
{luz(45, 79, 5, 2.5, -20)}''')

    if ident.startswith("huevo"):
        base, s = "#fdf3d6", tono("#fdf3d6")
        formas = {
            "circulo": '<circle cx="50" cy="50" r="33"{t}/>',
            "cuadrado": '<rect x="17" y="19" width="66" height="66" rx="16"{t}/>',
            "triangulo": ('<path d="M50 14 Q57 14 60 20 L86 71 Q90 81 79 82 H21 '
                          'Q10 81 14 71 L40 20 Q43 14 50 14 Z"{t}/>'),
            "rectangulo": '<rect x="12" y="26" width="76" height="48" rx="14"{t}/>',
        }
        clave = next((k for k in formas if f"huevo-{k}" in ident), "circulo")
        forma = formas[clave]
        dentro = ' transform="translate(50 48) scale(.85) translate(-50 -50)"'
        grieta = "M23 50 L30 45 L36 53 L44 47 L52 55 L58 49 L66 57 L74 51"
        return hoja(f'''
{forma.replace("{t}", f' fill="{s}" stroke="none"')}
{forma.replace("{t}", f' fill="{base}" stroke="none"{dentro}')}
{forma.replace("{t}", "")}
<path d="{grieta}" fill="none"/>
{luz(37, 33, 10, 6)}''')

    if ident == "nido":
        base, s = "#c98a3f", tono("#c98a3f")
        borde = ("M12 48 C13 39 21 33 32 31 C41 29.5 48 30.5 55 32 "
                 "C67 34 82 38 88 48 C82 57 68 61 50 61 C32 61 18 57 12 48 Z")
        return hoja(f'''
<path d="M12 48 A38 38 0 0 0 88 48 Z" fill="{s}" stroke="none"/>
<path d="M12 48 A38 38 0 0 0 88 48"/>
<path d="{borde}" fill="{base}"/>
<path d="M19 46 L27 42 M27 36 L35 34 M41 32 L48 31 M56 31 L63 33 M69 35 L77 39
         M79 44 L86 47 M73 53 L81 55 M25 55 L33 57"
      stroke="{TINTA}" stroke-width="3"/>
<ellipse cx="33" cy="41" rx="9" ry="12" fill="#fdf3d6"/>
<ellipse cx="50" cy="39" rx="10" ry="13" fill="#fdf3d6"/>
<ellipse cx="67" cy="42" rx="8.5" ry="11" fill="#fdf3d6"/>
<path d="M20 62 Q50 74 80 62"/>
<path d="M28 72 Q50 81 72 72"/>
{luz(28, 38, 9, 3, -18)}''')

    if ident.startswith("capa"):
        base = _color(ident, "#e23b3b")
        s = tono(base)
        d = ("M36 14 H64 C66 36 78 54 85 74 C71 68 65 84 50 79 "
             "C35 84 29 68 15 74 C22 54 34 36 36 14 Z")
        return hoja(f'''
<path d="{d}" fill="{s}" stroke="none"/>
<path d="{d}" fill="{base}" stroke="none"
      transform="translate(50 48) scale(.85) translate(-50 -50)"/>
<path d="{d}"/>
<path d="M34 12 H66 L60 27 Q50 33 40 27 Z" fill="{base}"/>
<circle cx="50" cy="21" r="5.5" fill="#f5c542"/>
{luz(39, 38, 6, 13, -6)}''')

    if ident.startswith("escudo"):
        base = _color(ident, "#2f6fd0")
        s = tono(base)
        d = "M50 11 L85 23 V49 C85 70 69 82 50 89 C31 82 15 70 15 49 V23 Z"
        estrella = ("M50 32 L53.6 42 L64.3 42.4 L55.9 48.9 L58.8 59.1 L50 53.2 "
                    "L41.2 59.1 L44.1 48.9 L35.7 42.4 L46.4 42 Z")
        return hoja(f'''
<path d="{d}" fill="{s}" stroke="none"/>
<path d="{d}" fill="{base}" stroke="none"
      transform="translate(50 50) scale(.85) translate(-50 -50)"/>
<path d="{d}"/>
<path d="{estrella}" fill="#fff"/>
{luz(33, 30, 8, 5)}''')

    if ident.startswith("guantes"):
        base = "#e8b23a"
        s = tono(base)
        guante = f'''
<ellipse cx="17" cy="42" rx="6.5" ry="10" fill="{base}" transform="rotate(-25 17 42)"/>
<path d="M20 22 Q20 14 28 14 H38 Q46 14 46 22 V48 Q46 60 33 64 Q20 60 20 48 Z" fill="{base}"/>
<path d="M27 17 V29 M35 17 V27" stroke="{TINTA}" stroke-width="3"/>
<path d="M20 22 Q20 14 28 14 H38 Q46 14 46 22 V48 Q46 60 33 64 Q20 60 20 48 Z"/>
<rect x="20" y="54" width="26" height="18" rx="6" fill="{s}"/>
{luz(27, 26, 5, 8, -10)}'''
        return hoja(guante + f'<g transform="translate(100 0) scale(-1 1)">{guante}</g>')

    if ident.startswith("tenedor"):
        base = "#c9d3de"
        s = tono(base)
        completo = ("M24 40 Q24 56 40 58 L44 60 V84 Q44 90 50 90 Q56 90 56 84 V60 "
                    "L60 58 Q76 56 76 40 V22 A6 6 0 0 0 64 22 V36 Q60 44 56 38 "
                    "V22 A6 6 0 0 0 44 22 V36 Q40 44 36 38 V22 A6 6 0 0 0 24 22 Z")
        mitad = ("M50 16 A6 6 0 0 1 44 22 V36 Q40 44 36 38 V22 A6 6 0 0 0 24 22 "
                 "V40 Q24 56 40 58 L44 60 V84 Q44 90 50 90 Z")
        return hoja(f'''
<path d="{mitad}" fill="{base}" stroke="none"/>
<path d="{mitad}" fill="{s}" stroke="none" transform="translate(100 0) scale(-1 1)"/>
<path d="{completo}"/>
{luz(47, 72, 3, 9, 0)}''')

    if ident.startswith("galleta"):
        base, s = "#d9a45b", tono("#d9a45b")
        return hoja(f'''
<circle cx="50" cy="50" r="35" fill="{s}" stroke="none"/>
<circle cx="47" cy="47" r="29" fill="{base}" stroke="none"/>
<circle cx="50" cy="50" r="35"/>
<g fill="#6b4a22" stroke="none">
  <circle cx="39" cy="38" r="4.6"/><circle cx="57" cy="42" r="4.2"/>
  <circle cx="42" cy="56" r="4.2"/><circle cx="58" cy="58" r="3.6"/>
  <circle cx="50" cy="48" r="3"/>
</g>
{luz(32, 30, 8, 5)}''')

    if ident.startswith("plato"):
        base = _color(ident, "#e8b23a")
        s = tono(base)
        return hoja(f'''
<ellipse cx="50" cy="52" rx="40" ry="26" fill="{base}" stroke="none"/>
<ellipse cx="50" cy="52" rx="31" ry="19.5" fill="{s}" stroke="none"/>
<ellipse cx="50" cy="52" rx="28" ry="17" fill="{base}" stroke="none"/>
<ellipse cx="50" cy="52" rx="40" ry="26"/>
<ellipse cx="50" cy="52" rx="31" ry="19.5"/>
{luz(28, 33, 9, 3.6, -22)}''')

    estrella = ("M50 18 L58.5 40.3 L82.3 41.5 L63.8 56.5 L70 79.5 L50 66.5 "
                "L30 79.5 L36.2 56.5 L17.7 41.5 L41.5 40.3 Z")
    base = "#e8b23a"
    return hoja(f'''
<path d="{estrella}" fill="{tono(base)}" stroke="none"/>
<path d="{estrella}" fill="{base}" stroke="none"
      transform="translate(50 52) scale(.84) translate(-50 -50)"/>
<path d="{estrella}"/>
{luz(40, 40, 7, 9, -30)}''')


def _para_voz(texto: str) -> str:
    """Aplica la tabla de pronunciación antes de sintetizar."""
    for r in cargar_pronunciacion():
        texto = texto.replace(r["de"], r["a"])
    return texto


def _guardar_eventos(cuerpo: bytes, ses: int) -> None:
    """Parte síncrona de /api/log: imprimir y guardar avisos en SQLite."""
    datos = json.loads(cuerpo.decode("utf-8", "replace"))
    eventos = datos if isinstance(datos, list) else [datos]
    guardar = []
    for ev in eventos[:60]:
        if not isinstance(ev, dict):
            continue
        cat = "ui" if ev.get("cat") == "ui" else "voz"
        print(("[" + cat + "] ") + json.dumps(ev, ensure_ascii=False)[:400], flush=True)
        tipo = str(ev.get("tipo") or "")
        if cat == "ui" or tipo in ("error", "corte"):
            guardar.append((time.time(), ses, tipo[:30],
                            json.dumps(ev, ensure_ascii=False)[:500]))
    if guardar:
        with bd() as c:
            c.executemany(
                "INSERT INTO eventos(creado, sesion, tipo, datos) VALUES(?,?,?,?)", guardar)
            # Solo interesan los últimos; la tabla no crece sin fin.
            c.execute("DELETE FROM eventos WHERE id < (SELECT MAX(id) - 3000 FROM eventos)")


@app.post("/api/log")
async def api_log(request: Request):
    """Registro del cliente: voz (fluidez) e interfaz (pulsos, audio, errores).

    Todo se imprime con su etiqueta ([voz] / [ui]) en la salida estándar, que
    acaba en `docker logs`. Además los avisos de interfaz y los errores se
    guardan en la tabla `eventos` para verlos desde el panel sin bucear en
    los logs. Un cuerpo enorme se ignora. El trabajo de SQLite/print va a un
    hilo para no bloquear el event loop.
    """
    try:
        cuerpo = await request.body()
        if len(cuerpo) > 16000:
            return {"ok": False}
        ses = sesion_valida(request.cookies.get(COOKIE)) or 0
        await run_in_threadpool(_guardar_eventos, cuerpo, int(ses))
    except Exception:
        return {"ok": False}
    return {"ok": True}


@app.post("/api/dicho")
def api_dicho(cuerpo: dict = Body(default={})):
    """Registra lo que el tutor acaba de decir, para poder leerlo después."""
    datos = cuerpo if isinstance(cuerpo, dict) else {}
    texto = (datos.get("texto") or "").strip()[:400]
    if texto:
        with bd() as c:
            c.execute("INSERT INTO dichos(creado, actividad, indice, texto) VALUES(?,?,?,?)",
                      (time.time(), datos.get("actividad"), datos.get("indice"), texto))
    return {"ok": True}


@app.get("/api/voz")
def api_voz(request: Request, t: str = ""):
    """WAV de la frase. Se genera la primera vez y se cachea en disco."""
    # Sin sesion cualquiera podia llenar /data/voz de WAVs (y bloquear el TTS).
    if sesion(request) is None:
        raise HTTPException(401, "sesion")
    if not 0 < len(t) <= 240:
        raise HTTPException(400, "frase")
    ruta = tts.hablar(_para_voz(t))
    if ruta is None:
        raise HTTPException(503, "voz no disponible")
    return FileResponse(ruta, media_type="audio/wav",
                        headers={"Cache-Control": "public, max-age=604800",
                                 "Content-Encoding": "identity"})


_VERSION_VOZ: str | None = None


def version_voz() -> str:
    """Huella de la voz (modelo + ritmo) para la URL del audio.

    El WAV se sirve con `max-age` de una semana: si el móvil cacheó una frase
    con la voz vieja (davefx), la sigue sirviendo aunque el servidor ya use
    sharvard, y en mitad de una sesión el niño oye dos voces. La URL lleva la
    huella, así que al cambiar de voz cambia la URL y el móvil pide la nueva.
    """
    global _VERSION_VOZ
    if _VERSION_VOZ is None:
        _VERSION_VOZ = hashlib.sha256(tts.huella_voz().encode()).hexdigest()[:8]
    return _VERSION_VOZ


@app.get("/api/voz/estado")
def api_voz_estado():
    return {"disponible": tts.disponible(), "ritmo": tts.LENTO,
            "hablante": tts.HABLANTE, "version": version_voz()}


_VERSION_IMG: str | None = None


def _ruta_arte(fichero: str) -> Path | None:
    """Fichero de arte para un nombre de ARTE: primero .webp, si no el original."""
    base = RAIZ / "static" / "arte"
    for cand in (base / (fichero[:-4] + ".webp"), base / fichero):
        if cand.is_file():
            return cand
    return None


def version_imagenes() -> str:
    """Hash del generador de figuras: el móvil cachea el SVG y un cambio de
    color sin cambiar la URL se queda un día entero en el teléfono."""
    global _VERSION_IMG
    if _VERSION_IMG is None:
        import inspect
        # el arte también versiona: si cambia una pieza, la URL cambia y el
        # navegador no sigue enseñando el SVG viejo durante 24 h de caché
        fuente = (inspect.getsource(figura) + inspect.getsource(_color)
                  + str(sorted(COLORES.items())) + repr(ARTE)).encode()
        # Y los bytes de cada pieza: regenerar un PNG no cambia el código, así
        # que sin esto el móvil seguía un día entero con el dibujo anterior.
        huella = hashlib.sha256(fuente)
        for _fam, _col, fichero in ARTE:
            ruta = _ruta_arte(fichero)
            if ruta is not None:
                huella.update(ruta.read_bytes())
        _VERSION_IMG = huella.hexdigest()[:8]
    return _VERSION_IMG


# Ilustración de verdad para las piezas que ya la tienen. La familia de id
# manda: huevo-circulo-1 y -2 comparten dibujo. Si no hay arte, se sigue
# dibujando con figura() como siempre.
# (familia, color que tiene el dibujo o None si da igual, fichero)
# El color importa: si la actividad pide pokébols amarillas y el arte es roja,
# mezclar PNG rojo con SVG amarillo deja la pantalla con dos estilos y, peor,
# pregunta por un color que no está. Sin arte del color pedido se usa figura().
ARTE = (
    # Las tres formas son tres dibujos distintos: con el mismo PNG para cuadrado
    # y triángulo la actividad de reconocer formas no tenía nada que mirar.
    ("huevo-circulo", None, "r-huevo-circulo.png"),
    ("huevo-cuadrado", None, "r-huevo-cuadrado.png"),
    ("huevo-triangulo", None, "r-huevo-triangulo.png"),
    ("pokeball", "roja", "r-pokebol-roja.png"),
    ("pokeball", "azul", "r-pokebol-azul.png"),
    ("pokeball", "verde", "r-pokebol-verde.png"),
    ("pokeball", "amarilla", "r-pokebol-amarilla.png"),
    ("pokebol", "roja", "r-pokebol-roja.png"),
    ("pokebol", "azul", "r-pokebol-azul.png"),
    ("pokebol", "verde", "r-pokebol-verde.png"),
    ("pokebol", "amarilla", "r-pokebol-amarilla.png"),
    ("balon", "rojo", "r-balon-rojo.png"),
    ("balon", "azul", "r-balon-azul.png"),
    ("balon", "blanco", "r-balon-blanco.png"),
    ("balon", "verde", "r-balon-verde.png"),
    ("capa", "roja", "r-capa-roja.png"),
    ("capa", "azul", "r-capa-azul.png"),
    ("capa", "verde", "r-capa-verde.png"),
    ("capa", "amarilla", "r-capa-amarilla.png"),
    ("plato", "azul", "r-plato-azul.png"),
    ("plato", "rojo", "r-plato-rojo.png"),
    ("escudo", "rojo", "r-escudo-rojo.png"),
    ("escudo", "azul", "r-escudo-azul.png"),
    ("escudo", "amarillo", "r-escudo-amarillo.png"),
    ("escudo", "verde", "r-escudo-verde.png"),
    ("caja", None, "r-caja.png"),
    ("huella", None, "r-huella.png"),
    ("galleta", None, "r-galleta.png"),
    ("tenedor", None, "r-tenedor.png"),
    ("hoja", None, "r-hoja.png"),
    # Palabras de leer por sílabas (M, P, T, N): cada palabra tiene su dibujo.
    ("mapa", None, "r-mapa.png"),
    ("mano", None, "r-mano.png"),
    ("moto", None, "r-moto.png"),
    ("mono", None, "r-mono.png"),
    ("pato", None, "r-pato.png"),
    ("pino", None, "r-pino.png"),
    ("topo", None, "r-topo.png"),
    ("nena", None, "r-nena.png"),
    ("nota", None, "r-nota.png"),
    ("tomate", None, "r-tomate.png"),
    ("pepino", None, "r-pepino.png"),
    ("patata", None, "r-patata.png"),
    # PATA va después de PATATA: `patata-1` empieza por "pata" y si va antes
    # todas las patatas saldrían con el dibujo de una pata.
    ("pito", None, "r-pito.png"),
    ("puma", None, "r-puma.png"),
    ("pata", None, "r-pata.png"),
    ("nata", None, "r-nata.png"),
    ("meta", None, "r-meta.png"),
    ("elefante", None, "r-elefante.png"),
    ("estrella", None, "r-estrella.png"),
    ("escalera", None, "r-escalera.png"),
    ("espejo", None, "r-espejo.png"),
    ("espada", None, "r-espada.png"),
    ("escuela", None, "r-escuela.png"),
    ("escoba", None, "r-escoba.png"),
    ("erizo", None, "r-erizo.png"),
    ("enano", None, "r-enano.png"),
    ("espuma", None, "r-espuma.png"),
    ("casa", None, "r-casa.png"),
    ("baya", None, "r-baya.png"),
)

COLOR_ARTE = {"rojo": ("rojo", "roja"), "roja": ("roja", "rojo"), "azul": ("azul",),
              "amarillo": ("amarillo", "amarilla"), "amarilla": ("amarilla", "amarillo"),
              "verde": ("verde",), "blanco": ("blanco", "blanca"), "blanca": ("blanca", "blanco"),
              "morada": ("morada", "morado")}


@app.get("/img/{ident}.svg")
def imagen(ident: str):
    for familia, color, fichero in ARTE:
        if ident.startswith(familia):
            if color is not None:
                # el id trae su color: solo vale si coincide con el del dibujo
                pedido = [c for c in ("azul", "amarilla", "amarillo", "roja", "rojo",
                                      "blanca", "blanco", "verde", "morada", "morado") if c in ident]
                if pedido and not set(pedido) <= set(COLOR_ARTE[color]):
                    # Ojo: `continue` y no `break`. Con una entrada por familia el
                    # break caía al SVG; ahora hay una por color y el break se
                    # llevaba por delante la entrada buena (pokébola azul → SVG).
                    continue
            ruta = _ruta_arte(fichero)
            if ruta is not None:
                tipo = "image/webp" if ruta.suffix == ".webp" else "image/png"
                return FileResponse(ruta, media_type=tipo,
                                    headers={"Cache-Control": "public, max-age=86400"})
    svg = figura(ident)
    if svg.lstrip().startswith("<svg"):
        # cada figura ya trae su propio <svg>: solo falta el espacio de nombres
        svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    else:
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{svg}</svg>'
    return Response(svg, media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


def _frases_dinamicas() -> list[str]:
    """Frases que el cliente compone en caliente (sílabas, cuentas, números).

    Van primero en el precalentado: si ya están sintetizadas, la primera vez
    que el niño las oye no hay espera ni se pierden por tope de tiempo (con el
    tope viejo, la voz funcionaba «a ratos» en las actividades de leer).
    """
    nombre = {"M": "eme", "P": "pe", "T": "te", "N": "ene"}
    salida: list[str] = ["Casi. Mira otra vez.",
                         "Hay más en un plato. Pasa una al otro.", "¡Dentro!"]
    for cons, nom in nombre.items():
        for v in "aeiou":
            sil = (cons + v).lower()
            salida.append(f"La {nom}, con la, {v}, suena {sil}.")
            salida.append(sil)
    for grupo in generador.SILABAS.values():
        for palabra in grupo:
            partes = [palabra[k:k + 2].lower() for k in range(0, len(palabra), 2)]
            salida.append(", ".join(partes) + "... " + palabra.lower())
            salida.append(f"¡{palabra}! Lo has leído tú. Muy bien.")
    for grupo in generador.SONIDO_E.values():
        for palabra in grupo:
            salida.append(palabra)
            salida.append(f"{palabra.capitalize()}. ¿Con qué letra empieza?")
            salida.append(f"Alarga el primer sonido: {palabra[0].lower() * 4}... {palabra}.")
    for color in ("Roja", "Azul", "Verde", "Amarilla"):
        salida.append(f"¡{color}! Has visto el patrón.")
    salida.append("Sigues la serie sin ayuda. ¡Muy bien.")
    for n in (6, 7, 8, 9, 10):
        pal = generador.NUM_PALABRA[n]
        salida += [f"Toca el grupo de {pal}.", f"¡{pal.capitalize()}! Ese es.",
                   f"Ese grupo tiene {pal}. ¡Muy bien!"]
    # Frases de contar (familias con y sin color) y de cifra: cambian cada paso
    # y con la síntesis en frío de una frase nueva el niño esperaba sin razón.
    for familia, (plural, _singular, genero) in generador.FAMILIAS.items():
        if familia == "capa":
            continue
        colores = generador._colores(familia) if familia in generador.CON_COLOR else [None]
        for col in colores:
            dicho = (f"{plural} {generador._color(col, genero, plural=True)}"
                     if col else plural)
            for n in range(2, 11):
                salida.append(f"¿Cuánt{'as' if genero == 'f' else 'os'} {dicho} hay?")
    for genero in ("m", "f"):
        for n in range(2, 11):
            salida.append(f"¡{n}! Justo {'esas' if genero == 'f' else 'esos'}.")
            salida.append(f"Cuéntal{'as' if genero == 'f' else 'os'} con el dedo: uno, dos… hasta {n}.")
    for n in ("uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho",
              "nueve", "diez"):
        salida += [n, f"más {n}", f"son {n}"]
    # Conteo continuo (una sola frase natural; el cliente sincroniza los números
    # con los cortes de silencio del WAV), opciones habladas con frase corta y
    # frases finales ya montadas para que no se sinteticen en frío.
    for n in range(1, 11):
        salida.append(", ".join(generador.NUM_PALABRA[i] for i in range(1, n + 1)) + ".")
    for sil in (f"{c.lower()}{v}" for c in "MPTN" for v in "aeiou"):
        salida.append(f"Otra vez {sil}.")
        salida.append(sil)
    for n in range(1, 11):
        pal = generador.NUM_PALABRA[n]
        salida.append(f"Es {pal}.")
        salida.append(f"Hay {pal}.")
        frase = "Es uno." if n == 1 else f"Son {pal}."
        for ref in ("Justo esos. ¡Muy bien!", "Justo esas. ¡Muy bien!",
                    "Lo has contado muy bien. ¡Genial!"):
            salida.append(f"{frase} {ref}")
    for pares in generador.SUMAS.values():
        for a, b in pares:
            salida.append(f"{generador.NUM_PALABRA[a]} más {generador.NUM_PALABRA[b]} "
                          f"es igual a {generador.NUM_PALABRA[a + b]}.")
    for letra in ("E", "A", "I", "O"):
        salida.append(f"¡Con la {letra}! La has oído.")
    for n in range(6, 11):
        pal = generador.NUM_PALABRA[n]
        for ref in ("¡Ese es! Muy bien.", "Lo has contado muy bien."):
            salida.append(f"Ese grupo tiene {pal}. {ref}")
    for grupo in generador.SILABAS.values():
        for palabra in grupo:
            partes = [palabra[k:k + 2].lower() for k in range(0, len(palabra), 2)]
            frase = f"{', '.join(partes)}... {palabra.lower()}."
            for ref in ("Lo has leído tú. ¡Muy bien!",
                        "Sílabas juntas, palabra leída. ¡Genial!"):
                salida.append(f"{frase} {ref}")
    for a in (1, 2, 3):
        salida.append(f"{generador.NUM_PALABRA[a]} y {generador.NUM_PALABRA[a]} "
                      f"son {generador.NUM_PALABRA[2 * a]}. "
                      "Los dos platos con lo mismo. ¡Genial!")
    for total, visibles in ((4, 3), (5, 4), (4, 2), (5, 3), (4, 1), (5, 2)):
        faltan = total - visibles
        frase = (f"{generador.NUM_PALABRA[visibles]} y {generador.NUM_PALABRA[faltan]} "
                 f"son {generador.NUM_PALABRA[total]}.")
        for ref in ("¡Ese es! Lo has visto sin contarlo todo.",
                    "Has pensado cuántos faltaban. ¡Muy bien!"):
            salida.append(f"{frase} {ref}")
    return list(dict.fromkeys(x for x in salida if x))


def _frases_fijas() -> list[str]:
    salida = _frases_dinamicas() + [
        "Uno.", "Dos.", "Tres.", "Cuatro.", "Cinco.", "Seis.", "Siete.", "Ocho.",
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


version_imagenes()   # primera llamada al arrancar: quita 7 ms al primer /v2
crear_bd()
tts.precalentar(_frases_fijas())
print(f"[tutor] {len(cargar_actividades())} actividades · base {BD} · voz {'sí' if tts.disponible() else 'NO'}")
