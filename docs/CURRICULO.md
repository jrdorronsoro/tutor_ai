# Currículo operativo

Este documento traduce el currículo oficial a algo que un programa pueda usar:
**habilidades observables** con un criterio de consolidación claro.

Edad de referencia: **4 años y medio** (cumplidos en junio de 2026). En junio de
2027 cumplirá 5, momento de revisar prioridades: conteo hasta 10 y conciencia
fonológica pasan al primer plano.

## Marco legal

- **Decreto 36/2022, de 8 de junio**, del Consejo de Gobierno, por el que se
  establece para la Comunidad de Madrid la ordenación y el currículo de la etapa
  de Educación Infantil (BOCM de 9 de junio de 2022). **Deroga** el Decreto
  17/2008, que sigue circulando en PDF por internet y no debe usarse.
- **Real Decreto 95/2022, de 1 de febrero**, por el que se establecen la
  ordenación y las enseñanzas mínimas de Educación Infantil.
- El currículo se organiza en **tres áreas**, más un bloque de **lengua
  extranjera** en todos los cursos del segundo ciclo:

| Área | De qué se ocupa |
|---|---|
| I. Crecimiento en armonía | Desarrollo físico-motor, identidad, autonomía, hábitos saludables, emociones |
| II. Descubrimiento y exploración del entorno | Observación, relaciones lógicas, nociones espaciales y temporales, entorno natural |
| III. Comunicación y representación de la realidad | Lenguaje oral y escrito inicial, lenguajes plástico, musical y corporal, lengua extranjera |

El decreto regula además horarios, evaluación y autonomía de centros. Este
proyecto **no replica la jornada escolar**: es un refuerzo de 10–12 minutos
(ADR-001) y no pretende cubrir el currículo completo.

> Las habilidades de abajo son una **elaboración propia** a partir de las tres
> áreas, no una cita literal del decreto: el decreto no enumera «conteo hasta 5»
> como tal, lo hace dentro de las competencias y saberes de cada área. Se
> traducen a términos observables para poder medirlos.

## Cómo se lee cada habilidad

```yaml
id: DE-1
nombre: Conteo hasta 5
area: II
observable: cuenta 5 objetos señalando cada uno, sin saltarse ni repetir
consolidada: dos sesiones distintas, sin ayuda, con objetos diferentes
actividades: [contar-tocar, arrastrar-a-la-caja, memory]
mision: poner 5 tenedores en la mesa
```

Ese bloque es la unidad que guarda el modelo de dominio (ADR-004). Lo que no se
puede observar, no entra.

## Mapa de habilidades

| ID | Habilidad | Área | Qué se observa a los 4 años |
|---|---|---|---|
| CA-1 | Rutinas y autonomía | I | Ordena una secuencia de 3 pasos (abrigo: cremallera, gorro, guantes) |
| CA-2 | Emociones y espera | I | Nombra contento/triste/enfadado y espera su turno sin ayuda |
| CA-3 | Motricidad fina | I | Pinza estable; sigue un camino curvo sin salirse del margen |
| CA-4 | Motricidad gruesa | I | Salta con los dos pies, se mantiene a la pata coja 2 s |
| DE-1 | Conteo hasta 5 | II | Cuenta 5 objetos señalando cada uno, sin saltarse ni repetir |
| DE-2 | Conteo hasta 10 | II | Cuenta 10 objetos y dice «cuántos hay» sin volver a contar |
| DE-3 | Cardinalidad y comparación | II | Ante dos grupos, dice cuál tiene más/menos y cuántos más |
| DE-4 | Cuantificadores y medida | II | Usa lleno/vacío, grande/pequeño, largo/corto con criterio |
| DE-5 | Formas geométricas | II | Reconoce círculo, cuadrado, triángulo y rectángulo en objetos |
| DE-6 | Patrones y series | II | Continúa una serie AB y AAB de dos o tres colores o formas |
| DE-7 | Nociones espaciales | II | Coloca y describe con arriba/abajo, dentro/fuera, delante/detrás |
| DE-8 | Nociones temporales | II | Ordena 3 escenas (antes/después) y distingue día/noche |
| DE-9 | Entorno natural | II | Nombra 6 animales y 3 plantas; asocia estación y ropa |
| DE-10 | Clasificación y color | II | Agrupa por un criterio y señala el elemento que no pertenece |
| CR-1 | Vocabulario y expresión | III | Describe una imagen con una frase de 5–6 palabras |
| CR-2 | Conciencia fonológica | III | Cuenta sílabas de una palabra de 2–3 y encuentra una rima |
| CR-3 | Grafomotricidad y nombre | III | Traza su nombre con guía y copia 2–3 letras |
| CR-4 | Expresión plástica | III | Usa color con intención y explica lo que ha dibujado |
| CR-5 | Música y ritmo | III | Sigue el pulso con palmadas y distingue rápido/lento |
| CR-6 | Inglés inicial | III | Saluda, nombra 4 colores y cuenta hasta 5 en inglés |

Veinte habilidades. Es un techo deliberado: añadir más diluye la práctica y
alarga el tiempo hasta notar progreso.

## Detalle de las ocho troncales

Las demás se trabajan de forma transversal; estas ocho concentran las primeras
semanas porque son las que más se refuerzan en casa con poco esfuerzo.

### DE-1 · Conteo hasta 5

- **Error típico**: contar recitando sin tocar («uno, dos, tres» señalando al
  aire) o repetir objeto al perder la cuenta.
- **Actividad**: *contar y tocar* — aparecen 3–5 balones (o pokéballs, o huellas);
cada toque enciende el objeto y suma uno en voz alta. Si toca dos veces el mismo, el sistema no
  regaña: repite la cuenta con él.
- **Escalones**: 1–3 → 1–5 → 1–5 con objetos dispersos.
- **Misión**: poner 5 tenedores en la mesa, uno por comensal.

### DE-3 · Cardinalidad y comparación

- **Error típico**: comparar por longitud de la fila, no por cantidad.
- **Actividad**: dos grupos de 3 y 5 objetos, uno más extendido; «¿dónde hay
  más?». Si falla, se alinean uno a uno para hacer evidente la correspondencia.
- **Misión**: repartir 4 galletas entre 2 platos y decir cuántas hay en cada uno.

### DE-5 · Formas geométricas

- **Error típico**: llamar «círculo» a todo lo redondeado, incluido un óvalo.
- **Actividad**: *¿dónde está?* — buscar en una escena las formas pedidas; el
  cuadrado solo cuenta si tiene cuatro lados iguales.
- **Misión**: buscar en casa tres cosas redondas (como una pokéball) y dos
  cuadradas (como una ventana).

### DE-6 · Patrones y series

- **Error típico**: copiar el color en vez de la regla («rojo, azul, rojo,
  **rojo**»).
- **Actividad**: continuar una tira de cuentas; el sistema muestra la regla con
  una etiqueta y voz, no con texto largo.
- **Misión**: hacer un collar de pasta con dos colores alternos.

### DE-7 · Nociones espaciales

- **Error típico**: confundir «delante/detrás» del observador con los del objeto.
- **Actividad**: colocar un muñeco según la orden («detrás de la caja»), con la
  escena siempre desde el mismo punto de vista.
- **Misión**: colocar los zapatos «debajo» de la silla y «al lado» de la puerta.

### CR-2 · Conciencia fonológica

- **Error típico**: confundir sílaba con letra, o rimar por significado.
- **Actividad**: palmear sílabas con la voz; emparejar dos palabras que riman
  entre tres, con apoyo de imagen.
- **Misión**: buscar en casa dos palabras que suenen igual al final.

### CA-1 · Rutinas y autonomía

- **Error típico**: ordenar los pasos por lo que recuerda, no por causalidad.
- **Actividad**: ordenar 3 viñetas de una rutina (lavarse los dientes).
- **Misión**: hacer la rutina completa sin que se lo digan, y contarlo.

### CR-3 · Grafomotricidad y nombre

- **Error típico**: coger el lápiz en puño; trazar de derecha a izquierda.
- **Actividad**: repasar caminos y trazos con el dedo; después, con guía en
  pantalla, las letras de su nombre.
- **Misión**: escribir su nombre en un papel con ayuda mínima.

> CR-3 es lo más cerca que este proyecto se acerca a la lectura. No se enseña a
> leer: se prepara la mano y se reconoce el nombre propio, que es lo que
> corresponde a los 4 años.

## Temas e intereses

El niño tiene cuatro temas disponibles y el planificador los rota (ADR-016):
fútbol, Pokémon, dinosaurios y superhéroes. A ellos se suma `casa`, el tema sin
personaje, que aparece al menos una vez cada tres actividades para que lo
aprendido no quede pegado al dibujo.

| Tema | Vocabulario que ya tiene | Ejemplo de actividad | Ejemplo de misión |
|---|---|---|---|
| `futbol` | balones, jugadores, campo, portería | contar jugadores de dos equipos y decir cuál tiene más | poner 5 balones (o calcetines) en fila y contar hacia atrás |
| `pokemon` | pokéballs, evoluciones, tipos | emparejar pokéballs por tamaño; series de dos colores | buscar tres cosas redondas como una pokéball |
| `dinosaurios` | grande/pequeño, especies, huellas | ordenar dinosaurios por tamaño; contar huellas | hacer huellas con plastilina y contarlas |
| `superheroes` | capas, colores, fuerza | «¿quién es el más alto?»; formas en el escudo | saltar como un superhéroe cinco veces |
| `casa` | cucharas, platos, ropa, juguetes | contar tenedores; clasificar ropa por color | poner la mesa contando los comensales |

Regla de contenido: cada actividad declara su tema en el YAML. Una actividad sin
tema no se publica; una actividad con el mismo tema que la anterior no se elige.

## Mecánicas y qué habilidad sirve cada una

| Mecánica | Sirve para | Ejemplo |
|---|---|---|
| Emparejar | DE-5, DE-10, CR-2 | Dos mitades de una forma, dos palabras que riman |
| Arrastrar a la caja | DE-1, DE-10, DE-3 | Meter 4 manzanas en la cesta |
| Contar y elegir | DE-1, DE-2, DE-3 | Ver los objetos y elegir el número entre tres |
| Señalar la que sobra | DE-10, DE-5, CR-1 | Tres animales y una silla |
| Ordenar por tamaño | DE-4, DE-6 | Tres torres de distinta altura |
| Seguir el patrón | DE-6, DE-10 | Continuar la tira de cuentas |
| Memory de 6 | CA-2, CR-1, DE-9 | Parejas de animales; turnos |
| ¿Dónde está? | DE-7, DE-5, CR-1 | «El gato detrás de la caja» |

## Reglas de contenido

1. **Nada que exija leer.** El texto es para el adulto.
2. **Una tarea por pantalla**, con ejemplo antes de empezar.
3. **Vocabulario del entorno del niño** (casa, parque, comida, animales), no de
   libro de texto.
4. **Sin estereotipos de género ni de familia**; sin marcas ni personajes con
   licencia.
5. **Errores deliberados** en algunas actividades de «señala el que sobra»,
   para que corregir sea parte del juego.
6. **Nada de contenido nuevo sin revisión del adulto** (ADR-010).
