"""Léxico de objetos: quién es cada imagen y cómo se llama en voz alta.

Existe por un fallo real: el modelo escribió «¿Cuántas cucharas hay?» sobre una
pantalla de tenedores. La instrucción y los objetos tienen que hablar del mismo
objeto, o el ejercicio enseña a contar lo que no está.
"""

from __future__ import annotations

# familia (prefijo del id) → (singular, plural, artículo)
FAMILIAS: dict[str, tuple[str, str, str]] = {
    "balon":     ("balón", "balones", "los"),
    "pokeball":  ("pokébol", "pokébols", "las"),
    "tenedor":   ("tenedor", "tenedores", "los"),
    "cuchara":   ("cuchara", "cucharas", "las"),
    "huella":    ("huella", "huellas", "las"),
    "huevo":     ("huevo", "huevos", "los"),
    "capa":      ("capa", "capas", "las"),
    "galleta":   ("galleta", "galletas", "las"),
    "plato":     ("plato", "platos", "los"),
    "nido":      ("nido", "nidos", "los"),
    "escudo":    ("escudo", "escudos", "los"),
    "guantes":   ("guante", "guantes", "los"),
}

# Palabras que el modelo puede usar aunque la imagen no las represente (lugares,
# acciones, colores). No son objetos contables.
NEUTRAS = {
    "mesa", "caja", "campo", "cocina", "casa", "suelo", "nido", "escudo",
    "color", "rojo", "roja", "rojas", "rojos", "azul", "azules", "verde",
    "verdes", "amarillo", "amarilla", "blanco", "blanca", "redondo", "redonda",
    "redondos", "redondas", "cuadrado", "cuadrada", "círculo", "círculos",
    "número", "total", "serie", "patrón", "forma", "formas", "fila", "montón",
    "dinosaurio", "dinosaurios", "pokébol", "pokébols", "superhéroe",
    "superhéroes", "jugador", "jugadores", "equipo", "equipos", "vez", "veces",
}


def familia(ident: str) -> str | None:
    """`pokeball-roja` → `pokeball`. Devuelve None si no se reconoce."""
    for prefijo in sorted(FAMILIAS, key=len, reverse=True):
        if ident.startswith(prefijo):
            return prefijo
    return None


def familias_de(ids: list[str]) -> set[str]:
    return {f for f in (familia(i) for i in ids) if f}


def sustantivos_en(texto: str) -> set[str]:
    """Familias nombradas en el texto, en singular o plural."""
    palabras = {p.lower().strip(".,;:¡!¿?") for p in texto.split()}
    halladas = set()
    for prefijo, (sing, plur, _) in FAMILIAS.items():
        if sing in palabras or plur in palabras:
            halladas.add(prefijo)
    return halladas


def coherencia(texto: str, ids: list[str]) -> tuple[bool, str]:
    """(válido, motivo) — lo que se dice tiene que estar en pantalla."""
    presentes = familias_de(ids)
    nombradas = sustantivos_en(texto)
    if not nombradas:
        return True, ""                      # no nombra objetos: vale
    sobran = nombradas - presentes
    if sobran:
        nombres = ", ".join(FAMILIAS[f][1] for f in sobran)
        return False, f"nombra objetos que no están: {nombres}"
    return True, ""


def nombres_para(ids: list[str]) -> str:
    """Lista legible para el prompt: «balones, guantes»."""
    fams = sorted(familias_de(ids))
    return ", ".join(FAMILIAS[f][1] for f in fams) or "objetos de la pantalla"
