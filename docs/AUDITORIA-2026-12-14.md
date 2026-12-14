# Auditoría de producto y UX — 14 de diciembre de 2026

Cinco lentes, cinco modelos del proveedor (máximo cinco en vuelo), con el código
real delante y las reglas del producto como restricción. Los informes crudos
están en `~/.hermes/cache/scratch/auditoria_tutor/`.

| Lente | Modelo pedido | Modelo que respondió |
|---|---|---|
| Pedagogía y claridad por actividad | `claude-opus-5-5` | `gpt-6.1-terra` (Claude devolvió vacío) |
| Arte, ilustración y movimiento | `gpt-6-astra` | `gpt-6-astra` |
| Interacción táctil, voz y estados | `claude-sonnet-5-5` | `gpt-6.1-terra` (Claude, vacío ×2) |
| Producto, sesión y panel | `gpt-6.1-terra` | `gpt-6.1-terra` |
| Técnica y robustez | `gpt-6.1-sol` | `gpt-6.1-sol` |

Los dos servicios de Claude devolvieron respuesta vacía (fallo conocido del
proveedor, ~1 de cada 3) cinco veces seguidas con el encargo largo. Con un
encargo corto (solo la descripción de la pantalla del nido, sin código) **Claude
Sonnet sí respondió**; su análisis va como anexo y coincide con lo que vieron
los otros cuatro sin hablarse:

**Regla de esta auditoría:** un informe de modelo es una lista de sospechas. Solo
entra en el plan lo que he comprobado en el código o en la imagen. Lo comprobado
lleva archivo y línea; lo demás va marcado como «sin verificar».

---

## 1. Lo que han visto varios sin hablarse

Convergencia de tres o más lentes. Es la prioridad alta real.

### P0 · El nido de las huellas enseña una respuesta falsa

`curriculum/actividades.yaml` (`act-de11-nido-tapados`) + `web/static/juego.js`
(modo `descomponer`, ~línea 709) + `web/static/estilo.css` (`.tapado`, línea 477).

El escalón 2 dice: en el nido hay 4, se ven 2, la respuesta es 2. En pantalla hay
un **«4» con cuatro puntos**, el grupo de huellas visibles y **una sola hoja** del
tamaño de una huella (`.tapado{width:clamp(48px,13vw,76px)}`). El dibujo dice
«queda una cosa» y la respuesta correcta es dos. Además al acertar solo cambia el
«?» por la cifra: el niño nunca ve las dos partes juntas.

Y no hace falta restar: el currículo de esta actividad es **descomponer viendo**,
no calcular un complemento de memoria.

**Verificado.** Es el fallo que el adulto vio sin buscar.

### P0 · Los triángulos se sirven con el dibujo del cuadrado

`web/app.py`, tabla `ARTE`: `("huevo-triangulo", None, "r-huevo-cuadrado.png")`.

**Verificado además mirando el PNG**: `r-huevo-cuadrado.png` no es un cuadrado —
es una pieza orgánica abombada con semillas, y `r-huevo-redondo.png` es un huevo
ovoide. Es decir: las tres formas de la actividad de reconocimiento de formas no
se distinguen entre sí, y dos de ellas son el mismo dibujo. El niño no puede
acertar mirando porque **no hay nada que mirar**.

### P0 · La prórroga del adulto concede una hora, no cinco minutos

`web/app.py:868`: `extra = max(60, min(15, minutos)) * 60`.

Con el valor por defecto (5) devuelve 3600 segundos. La sesión de 12 minutos se
convierte en 72. **Verificado.** Debe ser `min(15, max(1, minutos)) * 60`.

### P0 · El límite diario no existe

`web/app.py`, `entrar()`: cada POST crea una sesión nueva con presupuesto nuevo y
no mira cuántas hay hoy. Entrar dos veces son 24 minutos. ADR-009 pide 12 minutos
al día y 4 días por semana; hoy el servidor no lo comprueba. **Verificado.**

### P0 · Una sesión cerrada se puede reabrir

`web/app.py`, `sesion()` devuelve la fila sin mirar `fin`, y `fin()` reescribe
`fin`/`segundos` en cada visita. `api_paso` solo corta por presupuesto. Volver a
`/j/0` sigue la sesión. **Verificado.**

### P0 · La ayuda de dos peldaños se pierde en la primera línea de la base

`web/app.py:793`: `ayuda = bool(cuerpo.get("ayuda"))`. El cliente manda 2 (pista
señalada) y se guarda 1 (pista dicha). El peldaño que baja dificultad y el
informe del adulto nunca ven el 2. **Verificado.**

### P0 · Si la voz no responde, el acierto no avanza (suma y descomposición)

`web/static/juego.js`, ramas `suma` y `descomponer`: `decir(...).then(...)` es lo
que programa `acierto()`. `sonarServidor` hace `fetch` **sin límite de espera**.
Si la petición se cuelga, el niño acierta y la pantalla se queda quieta, para
siempre. **Verificado en el código** (el cuelgue no reproducido).

---

## 2. Verificado y no convergente (una lente, comprobado por mí)

- **El compañero siempre es el cohete.** `web/static/juego.js:1034` usa `d.id`
  (que no existe en la escena) para elegir entre `r-cohete`, `r-dino` y
  `r-pelota`; siempre cae en el `|| 'r-cohete'`. Rex y Piko pierden su cara a
  mitad de sesión. Debe ser `d.companero`.
- **La pista de la segunda equivocación no se ve.** `senalar()` añade `.pista` a
  la opción correcta, pero el CSS solo tiene `.ficha.pista` (línea 194). En los
  botones de respuesta no cambia nada: el niño oye «mira otra vez» y la pantalla
  sigue igual.
- **El patrón ignora el escalón.** `web/templates/_escena.html:8` pasa
  `actividad.parametros.patron`, no `escalon.patron`: el nivel 3 (roja-roja-azul)
  se juega con la serie alternante. **Verificado.**
- **La voz del sonido pregunta siempre por el elefante.** La instrucción es fija
  en el YAML («Elefante. ¿Con qué letra empieza?») y los escalones 2 y 3 cambian
  la palabra a estrella y escalera. La consigna contradice la actividad y la
  respuesta (E) es la misma en los tres niveles: se puede acertar sin escuchar.
  **Verificado.**
- **«Reparte las galletas en los dos platos» no pide lo que se corrige.** El
  objetivo es repartir igual; la frase admite cualquier reparto. **Verificado.**
- **El contador de contar-y-tocar no se ve.** `#cuenta` no recibe `.visible` y
  `.marcador` está a opacidad 0 (`estilo.css`). Se anuncia un número que no está.
- **`enviar()` no tiene límite de espera** y marca `terminado = true` antes: una
  petición colgada deja la sesión sin avanzar y sin corte por tiempo.

## 3. Sin verificar (queda apuntado, no al plan)

- Tableros que arrancan sin fichas válidas y llaman a `acierto()` sin resolver
  nada; reparto con total impar que no puede terminar. Depende de lo que sirva el
  generador en caliente.
- Dos pestañas duplicando intentos y pisando el plan.
- `SQLite` síncrono dentro de rutas `async` (bloquea el bucle de eventos hasta
  `busy_timeout`).
- Voz y `/api/dicho` sin sesión.
- Precarga que compite con la voz del niño.

## 4. Descartado, y por qué

- **«Los platos heredan la caja y desbordan 534 px»** (`gpt-6-astra`, P0). Falso:
  `.plato` viene después de `.caja` en `estilo.css` (líneas 224 y 235) y fija
  `max-width:210px`, `aspect-ratio:1`, `border:4px solid`, `min-height:0`. Los
  platos no desbordan. Se descarta.
- **«`.hablando` se quita al empezar el audio»** — cierto pero irrelevante: se
  quita en el `finally` de `decir()` y el efecto visible es de milisegundos. Se
  queda como pulido, no como hallazgo.
- **«El dibujo de la hoja no se levanta al acertar»** — cierto y ya está en el P0
  del nido, no como hallazgo aparte.

## 5. Sobre «más animado, como Synthesis»

`gpt-6-astra` coincide con lo que ya dice la skill: **no hay modelo de vídeo en el
proveedor** (28 modelos: imagen estática `qwen-image-2.1` y `flux-2-klein`, ningún
modelo de animación). Prometer «animaciones generadas» sería vender humo. Lo que
sí se puede hacer, y es lo que hace Synthesis:

1. **Ilustración generada** para todo lo que tiene identidad (objetos, compañero
   en poses, recipientes, fondos muy tenues).
2. **Movimiento programado** (CSS/SVG): entrada de objetos, presión de teclas,
   el compañero señalando lo que hay que contar, el contenedor latiendo al
   recibir. Es lo que da la sensación de «vivo», no los clips.
3. **Un solo foco**: hoy compiten consigna escrita, bocadillo, «Reto final»,
   respiración del avatar, flotación, pulso, temblor, destello y estrella. En el
   acierto coinciden tres.

## 6. Plan por tandas

**Tanda A — la pantalla que el adulto ya vio (esta semana).**
Nido redibujado: cuatro huellas en dos zonas, la preguntada en verde, sin hoja ni
cifra redundante; opciones con puntos además de la cifra; al acertar se nombran
las dos partes. Tres piezas de arte nuevas para las formas (círculo, cuadrado,
triángulo) generadas con el modelo de imagen para que la actividad de formas
tenga algo que mirar.

**Tanda B — cerrar los agujeros de sesión (P0 de servidor).**
Prórroga a 5 minutos, tope diario y de días por semana, sesión cerrada que no se
reabre, `ayuda` que conserva el 2, `d.id` → `d.companero`.
Coste: una tarde con pruebas.

**Tanda C — que la pantalla nunca se quede muerta.**
Límite de espera en `sonarServidor` y `enviar`, avance del acierto independiente
de la voz, pista visible en botones, marcador de conteo visible, patrón por
escalón, consigna del sonido por escalón, reparto con instrucción correcta.

**Tanda D — el salto visual.**
Reducir focos, compañero con tres poses generadas, recipiente ilustrado, fondos
tenues, y una pasada de movimiento coherente (una sola dirección de luz, un solo
grosor de contorno). Se enseña como maqueta antes de tocar producción.


---

## Anexo · Segunda opinión de Claude sobre la pantalla del nido

Encargo corto (sin código): descripción de la pantalla y tres preguntas. Modelo
`claude-sonnet-5-5`.

> **Qué cree que le preguntan.** Lo más probable es que entienda «¿cuántas hojas
> hay?» y responda 1, porque la hoja es un solo objeto grande con un solo «?». La
> otra opción es que cuente lo que ve y toque 2, con lo que acertaría por
> casualidad. Además, «tapadas» es una palabra poco conocida a esa edad, y el «4»
> está lejos del grupo, así que no lo relaciona con las huellas.
>
> **Qué dibujaría.** Una fila de cuatro huellas en el camino: dos visibles y dos
> cubiertas, cada una con su propia hoja pequeña y la silueta asomando por
> debajo. El niño solo tiene que contar las hojas. Al tocar el botón correcto, las
> hojas se levantan y muestran las huellas. La voz diría: «¿Cuántas huellas se
> esconden?».
>
> **Mejora del resto.** Puntos (●, ●●, ●●●) bajo los números de los botones, para
> emparejar sin depender de leer la cifra.

Coincide con la lente de arte (dos zonas visibles + revelación al acertar) y con
la de pedagogía (opciones con puntos). La variante de **una hoja por huella
escondida** es la más clara de las tres: el número de hojas *es* la respuesta, así
que no hay que restar nada — y eso es exactamente lo que pide DE-11 a esta edad.
