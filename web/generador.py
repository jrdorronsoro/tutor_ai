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
}

# color → (singular m, singular f, plural m, plural f)
COLORES = {
    "rojo": ("rojo", "roja", "rojos", "rojas"),
    "azul": ("azul", "azul", "azules", "azules"),
    "verde": ("verde", "verde", "verdes", "verdes"),
    "amarillo": ("amarillo", "amarilla", "amarillos", "amarillas"),
}

CON_COLOR = {"balon", "pokeball", "capa", "escudo"}

# todas las formas en que un color puede aparecer en un id
TOKENS_COLOR = {forma for formas in COLORES.values() for forma in formas}


def tiene_color(ident: str) -> bool:
    return any(t in ident for t in TOKENS_COLOR)


def _color(color: str, genero: str, plural: bool) -> str:
    m, f, pm, pf = COLORES[color]
    if plural:
        return pm if genero == "m" else pf
    return m if genero == "m" else f


def _familia_para(semilla: str, candidatas: list[str]) -> str:
    """Estable para (sesión, paso) y distinta entre pasos consecutivos."""
    h = int(hashlib.sha256(semilla.encode()).hexdigest(), 16)
    return candidatas[h % len(candidatas)]


def _ids(familia: str, cuantos: int, color: str | None, genero: str, desde: int = 1) -> list[str]:
    token = _color(color, genero, plural=False) if color else None
    return [f"{familia}-{token}-{desde + i}" if token else f"{familia}-{desde + i}"
            for i in range(cuantos)]


def contar(habilidad: str, nivel: int, semilla: str, cantidad: int | None = None) -> dict:
    """Pregunta por el número de objetos, con otra familia en cada paso."""
    rng = random.Random(f"contar:{semilla}")
    familia = _familia_para(semilla, [f for f in FAMILIAS if f != "capa"])
    plural, singular, genero = FAMILIAS[familia]
    cantidad = int(cantidad or min(8, 3 + 2 * (nivel - 1)))
    color = rng.choice(list(COLORES)) if familia in CON_COLOR else None

    if color:
        plural_dicho = f"{plural} {_color(color, genero, plural=True)}"
        singular_dicho = f"{_color(color, genero, plural=False)} {singular}"
    else:
        plural_dicho, singular_dicho = plural, singular

    return {
        "imagenes": _ids(familia, cantidad, color, genero),
        "maximo": cantidad,
        "instruccion": f"¿Cuánt{'as' if genero == 'f' else 'os'} {plural_dicho} hay?",
        "refuerzo": [f"¡{cantidad}! Justo esos."],
        "ayuda": f"Cuéntalos con el dedo: uno, dos… hasta {cantidad}.",
        "cierre": "Contado. ¡A por otra cosa!",
    }


def filtrar_color(habilidad: str, nivel: int, semilla: str) -> dict:
    """Un color va dentro y otro fuera; cambian colores y objetos."""
    rng = random.Random(f"filtrar:{semilla}")
    familia = _familia_para(semilla, ["capa", "balon", "pokeball", "escudo"])
    plural, singular, genero = FAMILIAS[familia]
    dentro, fuera = rng.sample(list(COLORES), 2)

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
        "refuerzo": [f"Todos los {plural_dentro} dentro. ¡Bien!"],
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


def variar(act: dict, nivel: int, semilla: str) -> dict | None:
    """Cambios para que la misma habilidad no se repita igual."""
    if act["mecanica"] == "contar-y-elegir":
        return contar(act["habilidad"], nivel, semilla)

    if act["mecanica"] == "arrastrar-a-la-caja":
        if act["parametros"].get("patron"):
            return None                      # la serie es la serie; no se toca
        if act["parametros"].get("total"):
            return repartir(act["habilidad"], nivel, semilla)
        # Solo se cambian los objetos si el criterio es un color: en una
        # actividad de formas (círculo, cuadrado) cambiar el color cambia la
        # habilidad que se practica.
        validos = act["parametros"].get("validos") or []
        if validos and any(tiene_color(v) for v in validos):
            return filtrar_color(act["habilidad"], nivel, semilla)
        return None

    return None
