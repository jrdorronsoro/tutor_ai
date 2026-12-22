"""Variedad dentro de la misma habilidad.

Problema real: si la sesión se enfoca en una habilidad y en el banco solo hay
una actividad para ella, el niño ve cinco veces la misma pantalla con las mismas
huellas. La idea que se practica debe ser la misma; los objetos, no.

El dibujo de una figura depende del prefijo del id (`balon`, `capa`, `pokeball`…)
y del color que lleve dentro, así que se pueden fabricar ids nuevos —
`balon-verde-3`— sin añadir ficheros. Aquí se eligen familia y color y se
escriben las frases con plantillas, sin modelo de por medio: son frases cortas,
predecibles y verificables. El género y el número se conjugan, que en castellano
«cuántos galletas» se nota mucho.

La dificultad sube con el nivel sin depender de los totales del YAML, y la
familia de objetos es estable por sesión y paso pero cambia entre pasos.
"""

from __future__ import annotations

import hashlib
import random

# familia → (plural, singular, género)
FAMILIAS = {
    "balon": ("balones", "balón", "m"),
    "pokeball": ("pokébols", "pokébol", "f"),
    "tenedor": ("tenedores", "tenedor", "m"),
    "galleta": ("galletas", "galleta", "f"),
    "huella": ("huellas", "huella", "f"),
    "capa": ("capas", "capa", "f"),
    "escudo": ("escudos", "escudo", "m"),
    # Familias con dibujo propio para contar y para las cifras (sin color).
    "pato": ("patos", "pato", "m"),
    "pino": ("pinos", "pino", "m"),
    "tomate": ("tomates", "tomate", "m"),
    "pepino": ("pepinos", "pepino", "m"),
    "patata": ("patatas", "patata", "f"),
    "topo": ("topos", "topo", "m"),
    "mono": ("monos", "mono", "m"),
    "nota": ("notas", "nota", "f"),
    "hoja": ("hojas", "hoja", "f"),
}

# color → (singular m, singular f, plural m, plural f)
COLORES = {
    "rojo": ("rojo", "roja", "rojos", "rojas"),
    "azul": ("azul", "azul", "azules", "azules"),
    "verde": ("verde", "verde", "verdes", "verdes"),
    "amarillo": ("amarillo", "amarilla", "amarillos", "amarillas"),
    "blanco": ("blanco", "blanca", "blancos", "blancas"),
}

CON_COLOR = {"balon", "pokeball", "capa", "escudo"}

# Colores que el set sabe dibujar de verdad, por familia. El generador fabrica ids
# nuevos (`pokeball-verde-3`) y lo que no tiene arte cae al SVG de respaldo: una
# pokébola «verde» se pintaba roja porque el SVG tenía el color a fuego. Si un
# color no está aquí, no se pide.
COLORES_CON_ARTE = {
    "balon": {"rojo", "azul", "verde", "blanco"},
    "pokeball": {"rojo", "azul", "verde", "amarillo"},
    "capa": {"rojo", "azul", "verde", "amarillo"},
    "escudo": {"rojo", "azul", "amarillo", "verde"},
}


def _colores(familia: str) -> list[str]:
    return sorted(COLORES_CON_ARTE.get(familia, [])) or sorted(COLORES)

# todas las formas en que un color puede aparecer en un id
TOKENS_COLOR = {forma for formas in COLORES.values() for forma in formas}


def tiene_color(ident: str) -> bool:
    return any(t in ident for t in TOKENS_COLOR)


def _color(color: str, genero: str, plural: bool) -> str:
    m, f, pm, pf = COLORES[color]
    if plural:
        return pm if genero == "m" else pf
    return m if genero == "m" else f


def _base_paso(semilla: str) -> tuple[int, int]:
    try:
        paso = int(str(semilla).rsplit(":", 1)[1])
    except (IndexError, ValueError):
        paso = 0
    sesion = str(semilla).rsplit(":", 1)[0]
    base = int(hashlib.sha256(sesion.encode()).hexdigest(), 16)
    return base, paso


def _norm(valor):
    return tuple(valor) if isinstance(valor, (list, tuple)) else valor


def _elige(items, semilla: str, evitar=None):
    """Elección determinista por sesión y paso, sin repetir `evitar`."""
    items = list(items)
    if not items:
        return None
    base, paso = _base_paso(semilla)
    i = (base + paso) % len(items)
    if evitar is not None:
        ev = _norm(evitar)
        for k in range(len(items)):
            cand = items[(i + k) % len(items)]
            if _norm(cand) != ev:
                return cand
    return items[i]


def _familia_para(semilla: str, candidatas: list[str], evitar: str | None = None) -> str:
    """Estable para (sesión, paso) y distinta entre pasos consecutivos."""
    return _elige(candidatas, semilla, evitar)


def _ids(familia: str, cuantos: int, color: str | None, genero: str, desde: int = 1) -> list[str]:
    token = _color(color, genero, plural=False) if color else None
    return [f"{familia}-{token}-{desde + i}" if token else f"{familia}-{desde + i}"
            for i in range(cuantos)]


def contar(habilidad: str, nivel: int, semilla: str, cantidad: int | None = None,
           banda: tuple | None = None, evitar=None) -> dict:
    """Pregunta por el número de objetos, con otra familia en cada paso.

    `banda` (a, b) fija el rango de cantidad en vez de la banda por nivel: las
    actividades de números del 6 al 10 lo piden en sus parámetros.
    """
    rng = random.Random(f"contar:{semilla}")
    fam_prev = cant_prev = None
    if isinstance(evitar, (list, tuple)) and len(evitar) >= 2:
        fam_prev, cant_prev = evitar[0], evitar[1]
    familia = _familia_para(semilla, [f for f in FAMILIAS if f != "capa"], fam_prev)
    plural, singular, genero = FAMILIAS[familia]
    # La cantidad varía dentro de la banda del nivel: antes era fija (3, 5, 7) y
    # en el nivel 2 todas las rondas de contar eran «cinco» — el adulto lo vio:
    # «las de contar son siempre 5, muy repetitivo».
    if not cantidad:
        if banda:
            banda = (int(banda[0]), int(banda[1]))
        else:
            banda = {1: (2, 3), 2: (4, 6), 3: (7, 8)}.get(max(1, min(3, int(nivel))), (4, 6))
        cantidad = rng.randint(*banda)
        if cant_prev is not None and cantidad == cant_prev and banda[1] > banda[0]:
            ancho = banda[1] - banda[0] + 1
            cantidad = banda[0] + ((cantidad - banda[0] + 1) % ancho)
    cantidad = int(cantidad)
    color = rng.choice(_colores(familia)) if familia in CON_COLOR else None

    if color:
        plural_dicho = f"{plural} {_color(color, genero, plural=True)}"
        singular_dicho = f"{_color(color, genero, plural=False)} {singular}"
    else:
        plural_dicho, singular_dicho = plural, singular

    return {
        "imagenes": _ids(familia, cantidad, color, genero),
        "maximo": cantidad,
        "instruccion": f"¿Cuánt{'as' if genero == 'f' else 'os'} {plural_dicho} hay?",
        "refuerzo": [f"¡{cantidad}! Justo {'esas' if genero == 'f' else 'esos'}."],
        "ayuda": f"Cuéntal{'as' if genero == 'f' else 'os'} con el dedo: uno, dos… hasta {cantidad}.",
        "cierre": "Contado. ¡A por otra cosa!",
    }


def filtrar_color(habilidad: str, nivel: int, semilla: str) -> dict:
    """Un color va dentro y otro fuera; cambian colores y objetos."""
    rng = random.Random(f"filtrar:{semilla}")
    familia = _familia_para(semilla, ["capa", "balon", "pokeball", "escudo"])
    plural, singular, genero = FAMILIAS[familia]
    # solo colores que el set dibuja para esa familia (ver COLORES_CON_ARTE)
    disponibles = _colores(familia)
    dentro, fuera = rng.sample(disponibles, 2)

    n_dentro = 2 + (nivel - 1)
    n_fuera = 2
    imagenes = (_ids(familia, n_dentro, dentro, genero)
                + _ids(familia, n_fuera, fuera, genero, desde=10))

    plural_dentro = _color(dentro, genero, plural=True)
    singular_dentro = _color(dentro, genero, plural=False)
    articulo = "los" if genero == "m" else "las"
    return {
        "imagenes": imagenes,
        "validos": [i for i in imagenes if singular_dentro in i],
        "instruccion": f"Mete en la caja {articulo} {plural} {plural_dentro}.",
        "refuerzo": [f"{'Todas las' if genero == 'f' else 'Todos los'} {plural_dentro} dentro. ¡Bien!"],
        "ayuda": f"Mira el color. Si es {singular_dentro}, va dentro.",
        "cierre": "Caja llena. ¡Buen ojo!",
    }


def repartir(habilidad: str, nivel: int, semilla: str, cantidad: int | None = None) -> dict:
    """Reparto en dos platos: cambia lo que se reparte, no la idea."""
    familia = _familia_para(semilla, ["galleta", "balon", "tenedor"])
    plural, singular, genero = FAMILIAS[familia]
    cantidad = int(cantidad or 2 * nivel)
    articulo = "los" if genero == "m" else "las"
    return {
        "imagenes": _ids(familia, cantidad, None, genero),
        "total": cantidad,
        "instruccion": f"Reparte {articulo} {plural} en los dos platos.",
        "refuerzo": ["Los dos platos con lo mismo. ¡Genial!"],
        "ayuda": "Uno para cada plato, por turnos.",
        "cierre": "Repartido. ¡Buen trabajo!",
    }


# Las tres formas del set, con cómo se dicen. `huevo` va en masculino.
FORMAS = {
    "huevo-circulo": ("redondos", "redondo"),
    "huevo-cuadrado": ("cuadrados", "cuadrado"),
    "huevo-triangulo": ("de tres puntas", "de tres puntas"),
}


# Sumas por nivel: el YAML trae un solo par por escalón (n1 1+1, n2 2+1, n3 2+2)
# y una sesión encadena cinco o siete pasos del mismo nivel: el niño veía «2+1»
# seis veces seguidas y parecía que la app no avanzaba.
SUMAS = {
    1: [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (1, 3)],
    2: [(2, 2), (3, 1), (1, 3), (3, 2), (2, 3), (4, 1), (1, 4),
        (4, 2), (2, 4), (3, 3)],
    3: [(3, 3), (4, 2), (2, 4), (4, 3), (3, 4), (5, 2), (2, 5),
        (4, 4), (5, 3), (3, 5), (6, 2), (2, 6), (5, 4), (4, 5),
        (6, 3), (3, 6), (5, 5), (6, 4), (4, 6)],
}

FORMAS_HUEVO = ["huevo-circulo", "huevo-cuadrado", "huevo-triangulo"]


def suma(act: dict, nivel: int, semilla: str, evitar: tuple | None = None) -> dict:
    """Otra suma del mismo escalón, distinta de la del paso anterior.

    `evitar` es el par del paso anterior: los escalones comparten pares (1+2 y
    2+1 están en los tres), así que al subir o bajar de nivel la rotación podía
    caer otra vez en el mismo. Se salta al siguiente si coincide.
    """
    pares = SUMAS.get(int(nivel), SUMAS[2])
    try:
        paso = int(str(semilla).rsplit(":", 1)[1])
    except (IndexError, ValueError):
        paso = 0
    sesion = str(semilla).rsplit(":", 1)[0]
    base = int(hashlib.sha256(sesion.encode()).hexdigest(), 16)
    i = (base + paso) % len(pares)
    if evitar:
        for k in range(len(pares)):
            if pares[(i + k) % len(pares)] != tuple(evitar):
                i = (i + k) % len(pares)
                break
    a, b = pares[i]
    total = a + b
    params = act.get("parametros") or {}
    objetos = list(params.get("imagenes") or ["balon-rojo"])
    # Los huevos de dinosaurio rotan de forma entre pasos, pero dentro de una
    # misma suma todos son iguales: mezclar formas confunde y no es la tarea.
    formas = list(params.get("formas_huevo") or [])
    if not formas and any(str(o).startswith("huevo-") for o in objetos):
        formas = list(FORMAS_HUEVO)
    if formas:
        forma = _elige(formas, semilla)
        objetos = [f"{forma}-1"]
    voz = act.get("voz") or {}
    return {
        "a": a, "b": b,
        "imagenes": [objetos[i % len(objetos)] for i in range(total)],
        "instruccion": voz.get("instruccion", "¿Cuántos hay en total?"),
        "refuerzo": list(voz.get("refuerzo") or [""]),
        "ayuda": voz.get("ayuda", ""),
        "cierre": voz.get("cierre", ""),
    }


# Números del 6 al 10: la grafía y su cantidad. Las bandas suben con el nivel.
BANDAS_CIFRA = {1: (6, 7), 2: (7, 9), 3: (8, 10)}
NUM_PALABRA = {1: "uno", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco",
               6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez"}


def cifra(act: dict, nivel: int, semilla: str, evitar=None) -> dict:
    """La cifra delante y tres grupos: se toca el que tiene esa cantidad.

    Asocia la grafía (6-10) con su cantidad. Los grupos son de objetos
    dibujados, no de puntos: a esta edad se cuentan cosas.
    """
    rng = random.Random(f"cifra:{semilla}")
    banda = BANDAS_CIFRA.get(max(1, min(3, int(nivel))), BANDAS_CIFRA[2])
    n_prev = fam_prev = None
    if isinstance(evitar, (list, tuple)) and len(evitar) >= 2:
        n_prev, fam_prev = evitar[0], evitar[1]
    n = _elige(list(range(banda[0], banda[1] + 1)), f"cifra-n:{semilla}", n_prev)
    cerca = [x for x in range(max(4, n - 3), min(10, n + 3) + 1) if x != n]
    rng.shuffle(cerca)
    grupos = [n] + cerca[:2]
    rng.shuffle(grupos)

    familia = _familia_para(semilla, [f for f in FAMILIAS if f != "capa"], fam_prev)
    plural, singular, genero = FAMILIAS[familia]
    color = rng.choice(_colores(familia)) if familia in CON_COLOR else None
    imagenes = _ids(familia, max(grupos), color, genero)
    palabra = NUM_PALABRA[n]
    return {
        "cifra": n,
        "grupos": grupos,
        "imagenes": imagenes,
        "instruccion": f"Toca el grupo de {palabra}.",
        "refuerzo": [f"¡{palabra.capitalize()}! Ese es.", f"Ese grupo tiene {palabra}. ¡Muy bien!"],
        "ayuda": "Cuenta despacio, con el dedo.",
        "cierre": "La cifra y su cantidad. ¡Genial!",
    }


def filtrar_forma(habilidad: str, nivel: int, semilla: str, evitar=None) -> dict | None:
    """Misma habilidad (reconocer la forma), otra forma pedida en cada paso.

    Cambiar el objeto por otro de distinta forma sí cambia lo que se practica,
    pero cambiar *cuál* de las tres se pide, no: sigue siendo discriminación de
    forma. Antes esta rama devolvía None y el niño veía doce veces la misma
    pantalla con dos huevos redondos.
    """
    formas = list(FORMAS)
    pedida = _elige(formas, semilla, evitar)
    otra = next(f for f in formas if f != pedida)
    plural, singular = FORMAS[pedida]

    n_dentro = 2 + (nivel - 1)
    n_fuera = 2
    imagenes = ([f"{pedida}-{i}" for i in range(1, n_dentro + 1)]
                + [f"{otra}-{i}" for i in range(1, n_fuera + 1)])
    return {
        "imagenes": imagenes,
        "validos": [i for i in imagenes if i.startswith(pedida)],
        # «Mete en la caja los huevos de tres puntas» son nueve palabras; el
        # tope de la casa para una consigna son ocho.
        "instruccion": f"Mete los huevos {plural}.",
        "refuerzo": [f"Los {singular}, dentro. ¡Bien!"],
        "ayuda": f"Mira la forma: si es {singular}, va dentro.",
        "cierre": "Formas clasificadas. ¡A otra cosa!",
    }


# Palabras para ordenar letras, por nivel (largo 3, 4 y 5). El YAML trae una
# sola por escalón y la sesión encadenaba cinco o siete pasos de nivel: el niño
# ordenaba DINO una y otra vez y lo leía como un bucle. Se rota por sesión y
# paso, y nunca se repite la del paso anterior. Letras sin tildes ni Ñ para que
# el abecedario de botones no tenga sorpresas.
PALABRAS = {
    1: ["SOL", "PAN", "PEZ", "REX", "MAR", "LUZ"],
    2: ["DINO", "GATO", "LUNA", "MESA", "PATO", "NUBE"],
    3: ["HUESO", "PLATO", "BALON", "TIGRE", "PERRO"],
}


def ordenar_palabra(act: dict, nivel: int, semilla: str, evitar: str | None = None) -> dict:
    """Otra palabra del mismo escalón, distinta de la del paso anterior."""
    grupo = PALABRAS.get(max(1, min(3, int(nivel))), PALABRAS[2])
    return {"palabra": _elige(grupo, semilla, evitar)}


# Palabras que empiezan por E para el sonido inicial. El YAML trae «elefante»
# fijo, y en los niveles 2 y 3 la escena ya es «estrella» o «escalera»: la voz
# decía «Elefante. ¿Con qué letra empieza?» sobre la palabra que no era.
SONIDO_E = {
    1: ["elefante", "estrella", "escalera", "espejo",
        "espada", "escoba", "erizo", "enano"],
    2: ["elefante", "estrella", "escalera", "espejo",
        "espada", "escuela", "escoba", "erizo", "enano"],
    3: ["elefante", "estrella", "escalera", "espejo",
        "espada", "escuela", "escoba", "erizo", "enano", "espuma"],
}


def sonido_inicial(act: dict, nivel: int, semilla: str, evitar: str | None = None) -> dict:
    """Otra palabra que empieza por E, con su consigna, distinta de la anterior."""
    grupo = SONIDO_E.get(max(1, min(3, int(nivel))), SONIDO_E[2])
    palabra = _elige(grupo, semilla, evitar)
    letra = palabra[0].upper()
    return {
        "palabra": palabra,
        "letra": letra,
        "instruccion": f"{palabra.capitalize()}. ¿Con qué letra empieza?",
        "ayuda": f"Alarga el primer sonido: {palabra[0].lower() * 4}... {palabra}.",
    }


def elegir_letra(act: dict, nivel: int, semilla: str, evitar: str | None = None) -> dict:
    """Otra letra del pozo de la actividad, distinta de la del paso anterior."""
    crudo = (act.get("parametros") or {}).get("letras") or []
    letras = [str(x).strip().upper() for x in crudo if str(x).strip()]
    if not letras:
        letras = ["E", "A", "I", "O", "U", "M", "S", "P", "L"]
    return {"letra": _elige(letras, semilla, evitar)}


# Leer por sílabas: MA + PA = MAPA. Ordenar letras sueltas (REX) no enseña a
# leer; juntar dos sílabas sí. Todas son bisílabas de dos letras (CV-CV).
# Solo consonantes M, P, T y N (lo que está aprendiendo): bisílabas con dibujo.
SILABAS = {
    1: ["MAPA", "MANO", "MOTO", "MONO"],
    2: ["PATO", "PINO", "TOPO", "NENA", "PITO", "PUMA", "PATA", "TINA", "NATA", "META"],
    3: ["TOMATE", "PEPINO", "PATATA"],
}


def leer_silabas(act: dict, nivel: int, semilla: str, evitar: str | None = None) -> dict:
    """Otra palabra bisílaba para juntar, distinta de la del paso anterior."""
    grupo = SILABAS.get(max(1, min(3, int(nivel))), SILABAS[2])
    palabra = _elige(grupo, semilla, evitar)
    s = [palabra[i:i + 2] for i in range(0, len(palabra), 2)]
    return {"palabra": palabra, "silabas": s,
            # La voz la lleva el cliente: pide sílaba a sílaba («la eme con la
            # a suena ma») y espera a cada toque. Esta consigna es solo respaldo.
            "instruccion": "Escucha y toca la sílaba.",
            "refuerzo": [f"¡{palabra}! Lo has leído tú. Muy bien.",
                         "Sílabas juntas, palabra leída. ¡Genial!"]}


# Descomponer el nido: siempre falta 1, 2 o 3 según el nivel; el total alterna
# entre 4 y 5 para que no sea siempre la misma foto.
NIDOS = {
    1: [(4, 3), (5, 4)],
    2: [(4, 2), (5, 3)],
    3: [(4, 1), (5, 2)],
}


def descomponer(act: dict, nivel: int, semilla: str, evitar=None) -> dict:
    opciones = NIDOS.get(max(1, min(3, int(nivel))), NIDOS[2])
    total_nido, visibles = _elige(opciones, semilla, evitar)
    return {
        "total_nido": total_nido,
        "visibles": visibles,
        "imagenes": [f"huella-{i}" for i in range(1, total_nido + 1)],
    }


# Patrón de pokébols: pares de colores distintos que el set dibuja de verdad.
COLORES_PATRON = ["rojo", "azul", "verde", "amarillo"]


def _par_patron(patron) -> tuple | None:
    if not patron:
        return None
    pat = list(patron)
    a = pat[0]
    b = next((x for x in pat if x != a), None)
    return (a, b) if b else None


def patron_pokeball(act: dict, nivel: int, semilla: str, evitar=None) -> dict:
    """Otro par de colores para la serie; AB hasta nivel 2 y AAB en nivel 3."""
    ids = [f"pokeball-{_color(c, 'f', False)}" for c in COLORES_PATRON]
    pares = [(a, b) for i, a in enumerate(ids) for j, b in enumerate(ids) if i != j]
    a, b = _elige(pares, semilla, _par_patron(evitar))
    patron = [a, a, b] if int(nivel) >= 3 else [a, b]
    escs = act.get("escalones") or [{}]
    esc = escs[min(max(1, int(nivel)), len(escs)) - 1]
    visibles = int(esc.get("visibles") or 2)
    correcta = patron[visibles % len(patron)]
    color = correcta.rsplit("-", 1)[-1]
    return {
        "patron": patron,
        "refuerzo": [f"¡{color.capitalize()}! Has visto el patrón.",
                     "Sigues la serie sin ayuda. ¡Muy bien!"],
    }


def variar(act: dict, nivel: int, semilla: str, evitar=None) -> dict | None:
    """Cambios para que la misma habilidad no se repita igual."""
    if act["mecanica"] == "contar-y-elegir":
        banda = (act.get("parametros") or {}).get("banda")
        return contar(act["habilidad"], nivel, semilla, banda=banda, evitar=evitar)

    if act["mecanica"] == "elegir":
        modo = (act.get("parametros") or {}).get("modo")
        if modo == "suma":
            return suma(act, nivel, semilla, evitar)
        if modo == "cifra":
            return cifra(act, nivel, semilla, evitar)
        if modo == "palabra":
            return ordenar_palabra(act, nivel, semilla, evitar)
        if modo == "sonido":
            return sonido_inicial(act, nivel, semilla, evitar)
        if modo == "silabas":
            return leer_silabas(act, nivel, semilla, evitar)
        if modo == "letra":
            return elegir_letra(act, nivel, semilla, evitar)
        if modo == "descomponer":
            return descomponer(act, nivel, semilla, evitar)
        return None

    if act["mecanica"] == "arrastrar-a-la-caja":
        if act["parametros"].get("patron"):
            return patron_pokeball(act, nivel, semilla, evitar)
        if act["parametros"].get("total"):
            return repartir(act["habilidad"], nivel, semilla)
        # Solo se cambian los objetos si el criterio es un color: en una
        # actividad de formas (círculo, cuadrado) cambiar el color cambia la
        # habilidad que se practica.
        validos = act["parametros"].get("validos") or []
        if validos and any(tiene_color(v) for v in validos):
            return filtrar_color(act["habilidad"], nivel, semilla)
        # Formas: se cambia cuál se pide, no el objeto.
        if any(str(v).startswith("huevo-") or "huevo" in str(v) for v in validos):
            return filtrar_forma(act["habilidad"], nivel, semilla, evitar)
        return None

    return None
