# Arquitectura — tutor adaptativo de Educación Infantil

Diseño de un tutor para un niño de **4 años** (segundo curso de Educación
Infantil, Comunidad de Madrid). Interactivo, adaptativo, con juegos y con un
límite de pantalla que no se negocia.

## Índice de decisiones

| ADR | Decisión | Estado | Fecha |
|---|---|---|---|
| [001](#adr-001--alcance-refuerzo-acotado-y-con-fecha-de-caducidad) | Alcance: refuerzo acotado, no sustituto escolar | Aceptada | 2026-12-05 |
| [002](#adr-002--el-currículo-es-dato-no-código) | El currículo es dato, no código | Aceptada | 2026-12-05 |
| [003](#adr-003--modelo-de-dominio-cinco-entidades-y-tres-separaciones) | Modelo de dominio: cinco entidades, tres separaciones | Aceptada | 2026-12-05 |
| [004](#adr-004--adaptación-por-habilidad-con-modelo-de-dominio-no-por-llm) | Adaptación por habilidad con modelo de dominio | Aceptada | 2026-12-05 |
| [005](#adr-005--memoria-en-tres-capas-estilo-hermes) | Memoria en tres capas, estilo Hermes | Aceptada | 2026-12-05 |
| [006](#adr-006--interfaz-para-quien-no-lee-voz-pictograma-y-gesto) | Interfaz para quien no lee: voz, pictograma y gesto | Aceptada | 2026-12-05 |
| [007](#adr-007--minijuegos-como-componentes-con-contrato-fijo) | Minijuegos como componentes con contrato fijo | Aceptada | 2026-12-05 |
| [008](#adr-008--la-misión-del-mundo-real-es-parte-del-curriculum) | La misión del mundo real es parte del currículo | Aceptada | 2026-12-05 |
| [009](#adr-009--presupuesto-de-pantalla-duro-y-cierre-amable) | Presupuesto de pantalla duro y cierre amable | Aceptada | 2026-12-05 |
| [010](#adr-010--el-adulto-es-parte-del-sistema-no-un-espectador) | El adulto es parte del sistema, no un espectador | Aceptada | 2026-12-05 |
| [011](#adr-011--privacidad-datos-mínimos-y-sin-voz-del-niño) | Privacidad: datos mínimos y sin voz del niño | Aceptada | 2026-12-05 |
| [012](#adr-012--voz-sintetizada-con-límites-de-ritmo-y-sin-microfono-abierto) | Voz sintetizada, sin micrófono abierto | Aceptada | 2026-12-05 |
| [013](#adr-013--arquitectura-técnica-un-contenedor-en-casa-sin-exposición-pública) | Un contenedor en casa, sin exposición pública | Aceptada | 2026-12-05 |
| [014](#adr-014--evaluación-por-evidencia-sin-notas) | Evaluación por evidencia, sin notas | Aceptada | 2026-12-05 |
| [015](#adr-015--imágenes-reales-empaquetadas-y-sin-llamadas-externas) | Imágenes reales empaquetadas, sin llamadas externas | Aceptada | 2026-12-05 |
| [016](#adr-016--temas-por-interés-con-rotación-forzada) | Temas por interés, con rotación forzada | Aceptada | 2026-12-05 |
| [017](#adr-017--voz-del-navegador-en-la-fase-1-desviación-con-salida) | Voz del navegador en la fase 1 (desviación con salida) | Sustituida por 018 | 2026-12-05 |
| [018](#adr-018--voz-castellana-sintetizada-en-el-servidor) | Voz castellana sintetizada en el servidor | Aceptada | 2026-12-05 |
| [019](#adr-019--generación-de-variantes-en-caliente-con-esquema-y-fallback) | Variantes en caliente con esquema, validación y fallback | Aceptada | 2026-12-05 |
| [020](#adr-020--escalera-de-ayuda-de-tres-peldaños-en-lugar-de-repetir) | Escalera de ayuda de tres peldaños en lugar de repetir | Aceptada | 2026-12-05 |

---

## Visión general

```text
                 ┌───────────────────────────────────────────┐
   Tablet  ──────►  1. Interfaz (voz + pictogramas + juego)   │
   (niño)         └───────────────┬───────────────────────────┘
                                  │ eventos de actividad
                 ┌───────────────▼───────────────────────────┐
                 │  2. Sesión: planificador de secuencia      │
                 │     (elige qué toca según dominio)         │
                 └───────┬───────────────────────┬───────────┘
                         │                       │
        ┌────────────────▼───────┐   ┌───────────▼──────────────┐
        │ 3. Motor de dominio    │   │ 4. Banco de actividades  │
        │ (por habilidad, Elo)   │   │ + mecánicas de juego     │
        └────────────────┬───────┘   └──────────────────────────┘
                         │
        ┌────────────────▼──────────────────────────────────────┐
        │ 5. Memoria en capas: perfil · episódica · habilidades │
        └────────────────┬──────────────────────────────────────┘
                         │
        ┌────────────────▼───────────────┐   ┌──────────────────┐
        │ 6. Tutor conversacional (LLM)  │   │ 7. Panel adulto  │
        │ narra, anima, explica; no      │   │ misiones, avance │
        │ decide dificultad              │   └──────────────────┘
        └────────────────────────────────┘
```

Siete piezas. La regla que las ordena: **el LLM habla, el motor de dominio
decide**. Un modelo de lenguaje es bueno eligiendo palabras y malo midiendo
aprendizaje; mezclarlos produce un tutor que parece listo y no enseña.

---

## ADR-001 — Alcance: refuerzo acotado y con fecha de caducidad

**Contexto.** El destinatario tiene 4 años. A esa edad el desarrollo se juega en
el cuerpo, el juego simbólico y la interacción con adultos, no en una pantalla.
Existe además un riesgo real de que la herramienta se convierta en guardería
digital y de que el padre (que es quien la pide) acabe midiendo el progreso por
el tiempo de uso.

**Decisión.** El producto es un **refuerzo** de 10–12 minutos al día, 4 días por
semana, sobre un conjunto cerrado de habilidades del currículo de Infantil. No
sustituye a la escuela ni al juego libre, no evalúa al niño para etiquetarlo y
no crece en horas de pantalla para «mejorar resultados». El éxito se mide por
transferencia al mundo real, no por sesiones acumuladas.

**Consecuencias.** Todo lo demás se subordina a esto: presupuesto de pantalla
(ADR-009), misiones físicas (ADR-008), ausencia de mecánicas de enganche
(ADR-001 y ADR-009) y un catálogo de contenido deliberadamente pequeño.

**Alternativas descartadas.** Un «curso» completo de Infantil: convierte un
refuerzo en una obligación y duplica la escuela. Una app abierta sin límites: el
niño la usaría como entretenimiento y el aprendizaje se diluiría.

---

## ADR-002 — El currículo es dato, no código

**Contexto.** El currículo aplicable es el de la Comunidad de Madrid
(**Decreto 36/2022**, que deroga el 17/2008) y el marco estatal (RD 95/2022):
tres áreas —Crecimiento en armonía, Descubrimiento y exploración del entorno,
Comunicación y representación de la realidad—, más un bloque de lengua
extranjera en el segundo ciclo. Un currículo se lee, se discute y se ajusta; si
está incrustado en condicionales de Python, cada ajuste es un despliegue.

**Decisión.** El currículo vive en ficheros versionados (`curriculum/*.yaml`):
áreas, bloques de habilidad, habilidades con su criterio de consolidación, y
actividades con sus parámetros. El código **solo** conoce el esquema. El mapa
completo está en [`CURRICULO.md`](CURRICULO.md).

**Consecuencias.** Cambiar el orden de una secuencia, añadir una habilidad de
lectoescritura o retirar una actividad es editar un fichero y recargar. El
contenido generado por modelo entra por el mismo camino y pasa revisión humana
antes de ser visible (ADR-010). Se puede auditar qué se enseña sin leer código.

**Alternativas descartadas.** Base de datos como fuente de verdad del contenido:
cómoda para editar en caliente, mala para revisar cambios y para revertir. Currículo
en código: rígido y opaco.

---

## ADR-003 — Modelo de dominio: cinco entidades y tres separaciones

**Contexto.** Un tutor adaptativo mal modelado acaba con la dificultad pegada al
contenido («esta actividad es de nivel 3») y sin forma de saber qué sabe el niño.

**Decisión.** Cinco entidades:

- **Niño**: alias, edad, intereses, preferencias sensoriales, límites de sesión.
- **Habilidad**: qué se aprende (`DE-1 conteo hasta 5`), con criterio observable.
- **Actividad**: una tarea concreta que ejercita una o varias habilidades.
- **Intento**: un evento observable (acierto, error, ayuda pedida, tiempo).
- **Sesión**: la secuencia de intentos de un día, con su misión asociada.

Y tres separaciones que no se rompen: **habilidad ≠ actividad** (muchas
actividades para una habilidad, una actividad puede tocar dos), **contenido ≠
mecánica** (el mismo juego sirve para contar y para reconocer formas), y
**dominio ≠ dificultad** (el dominio es del niño en la habilidad; la dificultad
es de la actividad).

**Consecuencias.** Permite saber *qué* falla, no solo *que* falla. El banco de
actividades puede crecer sin tocar el modelo. Los informes al adulto hablan de
habilidades, no de pantallas superadas.

**Alternativas descartadas.** Unidades tipo «lección 7»: cómodas para producir,
ciegas para adaptar.

---

## ADR-004 — Adaptación por habilidad con modelo de dominio, no por LLM

**Contexto.** Se quiere adaptabilidad «estilo Hermes»: que el sistema aprenda
del niño. La tentación es pedirle al modelo de lenguaje que decida qué toca
después. Un LLM no tiene estado fiable, no es calibrable y alucina progreso.

**Decisión.** Cada habilidad tiene un **dominio estimado** como probabilidad de
acierto (modelo tipo Elo/BKT, con olvido suave entre sesiones). El planificador
elige la siguiente actividad con una regla explícita: ~70 % en habilidades en
banda de aprendizaje (0,55–0,85 de probabilidad), ~20 % de repaso para
consolidar, ~10 % de exploración para descubrir intereses y evitar
encasillamiento. La dificultad se ajusta por escalones dentro de la actividad
(por ejemplo, rango numérico 1–3 → 1–5 → 1–10).

El LLM **no** decide dificultad ni evalúa aprendizaje. Recibe el estado ya
calculado y lo convierte en palabras.

**Consecuencias.** Adaptación explicable («sube porque acierta 4 de 5 sin
ayuda»), reproducible y barata. El modelo puede cambiar sin alterar el
aprendizaje. Requiere definir el criterio de éxito de cada actividad, que es
trabajo pedagógico, no técnico.

**Alternativas descartadas.** Dificultad fija por edad: ignora al niño. Banda
elástica pura (subir tras dos aciertos): oscila y castiga el error exploratorio,
que a los 4 años es la norma.

---

## ADR-005 — Memoria en tres capas, estilo Hermes

**Contexto.** «Que vaya aprendiendo del usuario» puede significar dos cosas muy
distintas: recordar hechos (le gustan los dinosaurios) o modelar competencia
(sabe contar hasta 5, todavía confunde el 7 con el 1). La primera es memoria; la
segunda es evaluación.

**Decisión.** Tres capas con propósitos y caducidades distintas:

1. **Perfil duradero** (memoria): intereses, miedos, rutinas familiares, nivel
   de ruido tolerado, qué le hace reír. Se escribe **curado**: el sistema
   propone, el adulto confirma. Presupuesto cerrado (unas 40 entradas) y
   consolidación periódica, como la memoria de un agente.
2. **Episódica** (por sesión): qué se hizo, qué costó, qué misión quedó
   pendiente. Se resume al cerrar; el detalle crudo caduca.
3. **Habilidades** (modelo de dominio): numérico y persistente, sin texto.

**Consecuencias.** El tutor personaliza el ejemplo («contamos tus dinosaurios»)
sin inventar progreso. Nada de perfil se escribe automáticamente desde una
conversación: un adulto valida, igual que el asistente no guarda recuerdos sin
criterio.

**Alternativas descartadas.** Guardar el historial completo y pasarlo al modelo:
caro, opaco y con datos de un menor dentro. Un único «nivel» global: pierde el
detalle que hace útil la adaptación.

---

## ADR-006 — Interfaz para quien no lee: voz, pictograma y gesto

**Contexto.** A los 4 años no hay lectura funcional. Cualquier instrucción
escrita es decorativa o frustrante. Además, la motricidad fina limita el toque
preciso.

**Decisión.** Reglas de interfaz no negociables:

- Instrucción hablada de **≤ 8 palabras**, con pictograma y una animación de
  ejemplo antes de interactuar.
- Zonas táctiles de **≥ 64 px**, separadas; nada de arrastrar con precisión ni
  de doble toque.
- **Sin texto obligatorio**. El texto existe para el adulto (subtítulo de lo que
  se dijo) y se puede ocultar.
- Feedback inmediato y siempre positivo en la forma: el error se corrige
  mostrando, nunca con una cruz ni un sonido negativo.
- Una sola tarea por pantalla; ni menús ni navegación libre.
- **Acompañamiento decreciente**: al principio el adulto está presente al abrir
  y al cerrar; la interfaz se diseña para que pueda retirarse sin que la sesión
  se rompa (botón de repetir en lugar de «preguntar a papá»).

**Consecuencias.** Limita el catálogo de mecánicas (ADR-007) y obliga a doblar
cada actividad en audio. A cambio, el niño puede jugar solo desde la primera
sesión, que es la condición para que el adulto no esté pegado a la tablet.

**Alternativas descartadas.** Instrucciones escritas con letra grande: no
resuelve el problema y añade carga. Voz del adulto grabada para todo: rígida,
imposible de mantener.

---

## ADR-007 — Minijuegos como componentes con contrato fijo

**Contexto.** «Juegos interactivos y divertidos» puede derivar en un motor de
videojuego: meses de trabajo y una atracción que compite con el propósito.

**Decisión.** Un **catálogo cerrado de 8 mecánicas** reutilizables, cada una un
componente web (DOM/canvas 2D, sin motor 3D) con el mismo contrato:

```text
montar(contenedor, actividad) → interfaz de eventos:
  on_resultado(acierto: bool, ayuda: bool, ms: int)
  on_terminado()
```

Mecánicas iniciales: emparejar, arrastrar a la caja, contar y tocar, señalar la
que sobra, ordenar por tamaño, seguir el patrón, memory de 6, y «¿dónde está?»
(espacial). Toda actividad declara a qué mecánica pertenece y qué parámetros
usa.

**Consecuencias.** Una mecánica nueva sirve para varias habilidades y varias
edades. El rendimiento es predecible en tablet modesta. Se puede sustituir un
juego sin tocar el resto del sistema.

**Alternativas descartadas.** Juegos a medida por actividad: coste lineal y
mantenimiento imposible. Motor 3D: sobra para el objetivo y añade peso,
distracción y dependencia.

---

## ADR-008 — La misión del mundo real es parte del currículo

**Contexto.** El objetivo no es que maneje una app: es que cuente cucharas, note
formas en la calle y ordene sus zapatos. El aprendizaje a esta edad se consolida
con el cuerpo y con el adulto.

**Decisión.** **Cada sesión termina con una misión física**, generada a partir de
la habilidad trabajada y del contexto de la casa: «busca tres cosas redondas en
la cocina», «pon la mesa contando cinco tenedores», «haz una torre más alta que
tú». La misión se muestra en la tablet **y** se envía al panel del adulto; el
adulto la marca como hecha y puede dejar una nota. El sistema apunta que la
misión se cumplió, no que se «puntuó».

Regla de reparto: si una semana hay 4 sesiones, al menos **2 de las 4** deben
cerrar con misión cumplida; las misiones pendientes se retoman antes de abrir
contenido nuevo.

**Consecuencias.** El tiempo de pantalla deja de ser el eje. El adulto tiene un
papel concreto y breve. Obliga a tener un catálogo de misiones por habilidad y
contexto, más difícil de generar que una actividad digital, y a aceptar que a
veces no se cumplen.

**Alternativas descartadas.** Misión opcional: no se hace. Misión genérica
(«juega con plastilina»): no refuerza nada concreto.

---

## ADR-009 — Presupuesto de pantalla duro y cierre amable

**Contexto.** Un niño de 4 años no autorregula el uso de pantallas, y el adulto
tampoco quiere convertir cada sesión en una negociación. La app debe terminar
sola.

**Decisión.** Presupuesto por defecto **12 minutos al día**, configurable a la
baja, nunca al alza sin intervención explícita del adulto. Reglas:

- Cuenta atrás visible para el adulto; para el niño, una señal amable a los 2
  minutos restantes («una canción más y vamos a jugar a otra cosa»).
- Al agotarse, **cierre amable**: despedida, resumen de la misión y pantalla
  final sin botón de «seguir».
- Bloqueo por **PIN del adulto** para ampliar o saltar; sin PIN no hay prórroga.
- Sin autoplay: entre actividades siempre hay una acción del niño.
- Franja horaria configurable (por ejemplo, después de merendar) para que la
  tablet no sea lo primero del día.

**Consecuencias.** El límite es del sistema, no del carácter del padre. Hay que
diseñar un final que no frustre: la última actividad se elige para que sea
fácil y termine en éxito.

**Alternativas descartadas.** Límite blando con aviso: se ignora. Tiempo
ilimitado «porque aprende»: precisamente lo que este diseño quiere evitar.

---

## ADR-010 — El adulto es parte del sistema, no un espectador

**Contexto.** Hoy el adulto abre la app y se va. Si el sistema no le devuelve
nada útil, no podrá apoyar el aprendizaje ni detectar cuándo parar.

**Decisión.** Un **panel del adulto** (mismo sitio, con PIN) que muestra, en una
pantalla y sin jerga: qué se practicó esta semana, qué habilidad está costando,
la misión pendiente y una sugerencia de conversación («pregúntale qué forma
tenía la ventana»). Además:

- Aprueba o descarta el contenido nuevo generado por el modelo.
- Confirma las misiones y puede añadir una nota corta.
- Ve el tiempo consumido y puede bajar el presupuesto.

Cero métricas de comparación con otros niños ni «porcentaje de nivel».

**Consecuencias.** El adulto se convierte en el evaluador real de la
transferencia. El panel es también el lugar donde se ejerce el control parental
(ADR-011) y donde se corta cualquier deriva del sistema.

**Alternativas descartadas.** Notificaciones al móvil del padre con progreso
diario: ruido y presión. Informe semanal por correo: llega cuando ya no importa.

---

## ADR-011 — Privacidad: datos mínimos y sin voz del niño

**Contexto.** Se trata de datos de un menor de 4 años, en un servidor doméstico.
El RGPD exige base legal (consentimiento de los titulares de la patria potestad),
minimización y seguridad; y el sentido común exige no construir un archivo de la
infancia de un niño para enseñarle a contar hasta diez.

**Decisión.**

- **Alias**, no nombre completo ni fecha de nacimiento exacta: basta «4 años».
- **Sin voz del niño almacenada.** El reconocimiento de voz, si se activa, es
  efímero (transcripción en memoria, se descarta al responder) y opcional.
- **Sin imágenes ni vídeo del niño.** Ni cámara ni micrófono abiertos. Las
  imágenes del catálogo son objetos y personajes descargados (ADR-015), nunca
  material del menor.
- Datos en el servidor de casa (ADR-013), cifrado en reposo, copias cifradas.
- Al proveedor del modelo solo viaja **texto de la actividad** y el alias; nunca
  el perfil completo ni audio.
- Retención: evidencias detalladas 90 días; agregados por habilidad, 12 meses;
  borrado total a un clic desde el panel del adulto.
- Base legal documentada: consentimiento de los progenitores, revocable.

**Consecuencias.** Se renuncia a análisis ricos (vídeo, entonación) que no son
necesarios. El tutor pierde poder «ver» al niño, lo que es una ventaja: obliga a
diseñar actividades cuya señal sea el propio acierto.

**Alternativas descartadas.** Cuenta en un servicio en la nube con vídeo: coste
de privacidad desproporcionado. Guardar audio «para mejorar el modelo»: archivo
innecesario de la voz de un menor.

---

## ADR-012 — Voz obligatoria, audio pregenerado y sin micrófono

**Contexto.** El niño tiene 4 años y medio y no lee: si no hay voz, no hay
instrucción. Al principio estará acompañado por el adulto, pero el objetivo es
que pueda jugar solo, y depender de que alguien le lea cada pantalla lo impide.
El reconocimiento de voz, en cambio, añade privacidad, latencia y errores de
transcripción para un beneficio pequeño: a esta edad responder tocando es
natural.

**Decisión.** (Cierra Q-04.)

- **TTS obligatorio desde la fase 1**, en español de España, ritmo lento y
  frases de ≤ 8 palabras con pausas marcadas.
- **Audio pregenerado en el build** para todas las frases fijas (instrucciones,
  ánimos, nombres de actividad, misiones). Se guarda como ficheros junto a la
  actividad; cero latencia, cero coste por sesión, funciona sin red.
- TTS en caliente solo si algún día hay texto dinámico, y siempre con caché por
  hash del texto.
- **Botón 🔊** grande en cada pantalla para repetir la instrucción sin gastar
  atención ni pedir ayuda.
- **Sin micrófono**: el niño responde tocando. El STT queda fuera de alcance
  hasta después del piloto, y si se retoma será efímero y opcional (ADR-011).
- Si el audio falla, subtítulo grande en pantalla y el adulto lee: la sesión no
  se bloquea por un fichero que no carga.

**Consecuencias.** El banco de actividades crece en megas de audio (mitigable con
Opus mono a 32 kbps: unos 4 KB por segundo). Hay que fijar la voz y escucharla
antes de generar cien frases: cambiar de voz después obliga a regenerar todo. La
calidad de la voz deja de ser un riesgo de latencia, que era el principal.

**Alternativas descartadas.** Voz del adulto grabada para cada frase: rígida y
mantenida por una sola persona. TTS en caliente para todo: latencia de segundos
que rompe el turno de juego. Solo texto: inviable a esta edad.

## ADR-013 — Arquitectura técnica: un contenedor en casa, sin exposición pública

**Contexto.** El proyecto nace en el mismo VPS que el resto de servicios del
padre, con experiencia previa de contenedores por usuario y de llamadas a
modelos a través de un túnel de salida residencial. No hay requisito de acceso
desde fuera de casa.

**Decisión.**

- **Un contenedor dedicado** (`tutor-ai`) con FastAPI + SQLite + estáticos, sin
  dependencias de servicios internos del resto de la plataforma.
- **Sin puerto público**: acceso por LAN o VPN/tailnet; nginx del host solo si
  se decide publicarlo con login, y entonces con TLS propio.
- Límites de recursos y `no-new-privileges`, como en el resto de servicios.
- Las llamadas al modelo salen por el **egress residencial** existente cuando el
  proveedor lo requiera; si no, directo. El modelo es reemplazable (ADR-004).
- Copias: SQLite por la API de backup, cifradas, fuera del volumen.
- Un solo usuario infantil; el panel del adulto comparte instancia.

**Consecuencias.** Coste casi nulo y control total. La disponibilidad depende de
la casa, aceptable porque el uso es doméstico y no hay obligación horaria.
Impedir la exposición pública elimina de golpe la mayor parte del riesgo de
seguridad de una aplicación con datos de un menor.

**Alternativas descartadas.** App móvil nativa: dos plataformas para un solo
usuario. Servicio en la nube: datos de un menor fuera de casa sin necesidad.

---

## ADR-014 — Evaluación por evidencia, sin notas

**Contexto.** A los 4 años, una nota es ruido: el desarrollo es irregular y el
error forma parte del aprendizaje. Pero sin alguna señal no hay adaptación.

**Decisión.** No hay exámenes ni puntuaciones visibles para el niño. El sistema
acumula **evidencias** (acierto/error, ayuda requerida, tiempo, repetición del
mismo error) y las resume en tres estados por habilidad: **explorando**,
**practicando**, **consolidada**.

Criterio de consolidación: acierta de forma consistente en dos sesiones
distintas, sin ayuda y con una actividad que no es la misma, y la misión física
asociada se cumplió al menos una vez. Para el adulto, un informe en lenguaje
natural, no un cuadro de mandos.

**Consecuencias.** El progreso se demuestra con transferencia, no con repetición
en la misma pantalla. Hay que aceptar que muchas habilidades se queden en
«practicando» durante semanas, y que eso está bien.

**Alternativas descartadas.** Porcentaje de acierto por sesión: mide la
actividad, no el aprendizaje. Niveles tipo videojuego: convierten el refuerzo en
una carrera.

---

## ADR-015 — Imágenes reales, empaquetadas y sin llamadas externas

**Contexto.** A los 4 años se reconoce antes un objeto real que un dibujo
esquemático, y los intereses del niño (fútbol, Pokémon, dinosaurios,
superhéroes) son material concreto. El proyecto es privado y no comercial, así
que el uso de imágenes de personajes no plantea el problema de licencias de un
producto que se distribuye. Pero cargar imágenes de internet desde una app
infantil es lento, frágil y filtra a terceros qué se está viendo y cuándo.

**Decisión.**

- Todas las imágenes viven en el repo (`assets/img/<tema>/`), optimizadas
  (WebP, lado mayor ≤ 800 px), con un **manifiesto** que declara id, origen,
  licencia y **texto alternativo hablado**.
- **Nada de hotlinking ni CDN en ejecución**: cero peticiones externas.
- Las actividades referencian imágenes **por id**, nunca por ruta, para poder
  sustituir una imagen sin tocar contenido.
- Preferencia por material con licencia abierta cuando exista equivalente digno;
  para personajes y marcas, uso privado y offline, sin redistribuir el repo.
- Objetivo de tamaño: **< 40 MB** el paquete completo.

**Consecuencias.** La sesión funciona sin red y con latencia cero, y el niño no
ve publicidad ni contenido que cambia. El repo pesa más: se controla con WebP y
recorte. Si algún día se publicara, habría que revisar licencias imagen por
imagen; queda anotado como condición de esa decisión futura.

**Alternativas descartadas.** Ilustraciones vectoriales propias: bonitas,
neutras y mucho más lentas de producir para 20 habilidades. Banco de imágenes
externo por API: dependencia, coste y fuga de datos de uso.

---

## ADR-016 — Temas por interés, con rotación forzada

**Contexto.** Fútbol, Pokémon, dinosaurios y superhéroes son el vocabulario que
el niño ya tiene: usarlos multiplica la atención. El riesgo es el contrario,
que todo se resuelva «contando pokémons» y el aprendizaje no transfiera a la
mesa de la cocina.

**Decisión.**

- Cada actividad declara un **tema** (`futbol`, `pokemon`, `dinosaurios`,
  `superheroes`, `casa`).
- El planificador **no repite tema en dos actividades seguidas** y exige al
  menos dos temas por sesión.
- El tema es contexto, nunca la habilidad: la misma habilidad se practica con
  dinosaurios, con cucharas y con balones.
- Los intereses **caducan**: se revisan cada seis semanas. Uno nuevo lo propone
  el adulto, no el sistema (ADR-005).
- Al menos una actividad de cada tres usa objetos cotidianos sin personaje, para
  que lo aprendido no quede pegado al tema.

**Consecuencias.** El banco se multiplica por tema a partir de una plantilla
común; el contenido se escribe una vez y se decora cuatro. Riesgo de agotar
imágenes: se compensa con variedad de objetos reales.

**Alternativas descartadas.** Un único tema dominante: engancha rápido y aburre
en dos semanas. Sin temas: neutro y gris para un niño de 4 años.

---

## ADR-017 — Voz del navegador en la fase 1 (desviación con salida)

**Contexto.** ADR-012 pide audio pregenerado en el build. Se decide publicar una
versión para juzgar el plano visual y la experiencia antes de montar el pipeline
de voz: elegir voz, generar decenas de ficheros y escucharlos uno a uno es
trabajo de una fase, no de una tarde. Sin voz, la aplicación no se puede probar
con un niño de 4 años.

**Decisión.** La fase 1 usa `speechSynthesis` del navegador en español
(`es-ES`, ritmo 0,82) con botón de repetir y de silencio. El guion ya está en el
YAML con su forma definitiva, así que el audio pregrabado lo reutilizará sin
reescribir contenido.

**Consecuencias.** La voz depende del dispositivo (Android decente, iOS mejor) y
no hay control fino de timbre ni pausas. Ajustado en la primera prueba: ritmo
0,68, preferencia por la voz de Google en es-ES y una tabla de pronunciación
(`curriculum/pronunciacion.yaml`) para las palabras que el TTS español destroza
—«pokéball» salía «pokeballi»—. No hay audio si el navegador no trae
voces. Sirve para validar la experiencia, no para el piloto.

**Criterios de salida (cuándo deja de valer esta desviación).** Antes de la fase
4 el audio debe ser pregrabado; y si en dos sesiones seguidas el niño pulsa
«repetir» más de dos veces por actividad, se adelanta el pipeline.

**Alternativas descartadas.** Grabar la voz de un adulto de la casa: cálida, pero
atada a una sola persona y a un micrófono. Servicio TTS en la nube para todo:
latencia y dependencia de red en una app que debe funcionar en casa.

---

## ADR-018 — Voz castellana sintetizada en el servidor

**Contexto.** La primera prueba en la tablet dejó claro que la voz del navegador
no sirve: solo traía voces latinoamericanas, y decía «pokeballi». ADR-017 pedía
audio pregrabado «antes del piloto»; la prueba ha adelantado el plazo.

**Decisión.** La voz la sintetiza el servidor con **Piper**, modelo
`es_ES-davefx-medium` (castellano), a ritmo 1,12 (más lento que el natural).

- Endpoint `GET /api/voz?t=…` devuelve el WAV de la frase; se genera la primera
  vez y queda cacheado en `/data/voz` por hash del texto.
- Al arrancar se precalientan en segundo plano todas las frases fijas del banco
  (instrucciones, refuerzos, ayudas, misiones y los números).
- La tabla `curriculum/pronunciacion.yaml` se aplica **antes** de sintetizar, en
  el servidor, así que todos los clientes dicen lo mismo.
- El modelo (61 MB) **no va en el repo**: vive en el volumen Docker `tutor-voz`,
  montado en solo lectura. `deploy/instalar_voz.sh` lo descarga una vez. Así el
  servicio no depende del home del asistente.
- El navegador queda solo como último recurso y **únicamente** con voz `es-ES`;
  si no la hay, no se habla: mejor silencio que acento equivocado.

**Consecuencias.** Se acaba el problema de acento y de latencia de red al hablar.
El contenedor crece (onnxruntime + modelo) y tarda algo más en arrancar, pero la
síntesis es de ~0,1 s por frase y después es lectura de disco. Si se cambia el
ritmo o el modelo, hay que vaciar `/data/voz` (el hash incluye el ritmo).

**Alternativas descartadas.** Servicios TTS en la nube: dependencia, coste y voz
fuera de casa. `espeak-ng`: robótico. Grabar a un adulto: rígido y atado a una
persona.

---

## ADR-019 — Generación de variantes en caliente, con esquema y fallback

**Contexto.** El banco fijo de 8 actividades se agota: en dos semanas el niño ha
visto las mismas y el refuerzo se convierte en memoria de la pantalla, no en
aprendizaje. La referencia que se quiere imitar (Synthesis) no inventa contenido
en cada pantalla: adapta el camino y reformula la explicación. Aquí se puede ir
un paso más allá porque no hay coste de producto: hay tokens de sobra y un solo
usuario. El riesgo es evidente: contenido generado por un modelo que se sirve a
un niño sin revisión.

**Decisión.**

- El **runtime sigue siendo determinista**: la habilidad objetivo, el escalón y
  el momento de cambiar vienen del modelo de dominio (ADR-004). El LLM no decide
  dificultad ni evalúa.
- El LLM **sí puede generar**: (a) una variante de la misma actividad —otros
  objetos, otro tema, otro rango dentro del mismo escalón—, (b) una
  **reformulación** de la instrucción más corta y concreta, y (c) una ayuda
  visual concreta («señala y cuenta en voz alta»).
- La generación es **estructurada, no prosa**: devuelve el mismo JSON de
  actividad (esquema de `curriculum/LEEME.md`). Un validador en tiempo de
  ejecución comprueba: ≤ 8 palabras en la instrucción, sin negaciones ni
  descalificaciones, ids de imagen existentes, números dentro del escalón,
  mecánica permitida y tema distinto del anterior.
- El modelo escribe **el guion** (instrucción, refuerzos, ayuda, cierre); los
  objetos los pone el sistema salvo que proponga ids válidos en una mecánica que
  los admita. Así se elimina la mitad de los rechazos sin bajar el listón.
- Se comprueba además que la orden encaje con lo que se hace con el dedo: en la
  serie se pregunta, al contar se pide el número, al arrastrar se usa un verbo de
  arrastre. Si no encaja, se reintenta diciéndole al modelo **qué** falló.
- Si el modelo falla, tarda o devuelve algo inválido, **se sirve la actividad
  del banco**. La sesión nunca se queda esperando ni vacía: el banco fijo es el
  suelo, no el techo.
- **Precarga**: mientras el niño juega una actividad, se generan en segundo
  plano las dos siguientes. Cuando llega el turno, ya están.
- **Caché** por `(habilidad, escalón, tema)` con semilla fija: la misma variante
  no se paga dos veces y el comportamiento es reproducible en pruebas.
- **Efímero por defecto**: lo generado vive en la base con `origen=modelo` y no
  entra en el repositorio. Solo si el adulto lo aprueba en el panel pasa a
  `curriculum/` mediante el script de promoción.

**Consecuencias.** El contenido deja de agotarse y se adapta al vocabulario del
niño sin depender de que yo escriba más YAML. A cambio: hay que mantener el
validador como puerta única (si se relaja, entra basura), vigilar latencia
(p95 < 1,5 s para que la precarga llegue a tiempo) y aceptar que un porcentaje
de generaciones se descarte. El coste es bajo y acotado por la caché.

**Alternativas descartadas.** Generar en cada pantalla sin caché: pagas lo mismo
mil veces y la sesión depende de la red. Servir la prosa del modelo directamente:
imposible de validar, de medir y de reproducir. Dejar que el modelo elija la
siguiente habilidad: sustituye un modelo explicable por una caja negra.

---


## Sesión v2: una idea, cinco pasos, con compañero

Tomado de cómo trabaja Synthesis Tutor (pace propio, iteración sin castigo,
tutor predecible, micro-lecciones de una sola idea, exploración primero):

- **Una habilidad por sesión.** Se elige la más floja dentro de la banda de
  aprendizaje y se construyen 3-5 pasos sobre ella, no un muestrario de todo.
  Si la habilidad no admite variar objetos (formas, series), la sesión se acorta
  a tres pasos en lugar de repetir la misma pantalla cinco veces.
- **Equivocarse no termina la actividad.** Antes se cerraba la pantalla al primer
  fallo; ahora hay pista, después se señala la respuesta y es el niño quien la
  toca. Se registra el nivel de ayuda (0 solo, 1 pista, 2 guiado) y con eso se
  decide si el siguiente paso sube o baja.
- **Adaptación dentro de la sesión**, no al día siguiente: un acierto limpio
  sube el escalón del paso siguiente; dos fallos lo bajan.
- **Compañero estable** (Rex, Piko, Zum) con nombre, cara y frases propias:
  saluda al empezar y anima al fallar. La cara no cambia; el tono, sí.
- **Exploración antes de la orden.** Al tocar un objeto por primera vez, el tutor
  dice qué es («capa roja»). Se descubre antes de que se pida.
- **Variedad generada** (`web/generador.py`): misma habilidad, otros objetos y
  colores, fabricando ids como `balon-verde-3` que el dibujante ya sabe pintar.
  Determinista por sesión y paso: recargar enseña lo mismo.

**Una sola página por sesión.** Al terminar un paso se pide el fragmento
siguiente a `/api/paso` y se sustituye la escena, sin recargar. No es estética:
cada recarga crea un `AudioContext` nuevo y el móvil exige un toque para volver a
permitir el sonido — el síntoma era «solo suena en la primera prueba y luego tras
responder». Con una sola página, el contexto se desbloquea una vez y la
instrucción suena sola en los cinco pasos.

Lo que aún no tenemos de Synthesis: diálogo socrático abierto (preguntar «¿por
qué?» y escuchar la respuesta del niño), informes para el adulto más allá del
panel, y contenido más allá de contar/clasificar/repartir/series.

## ADR-020 — Escalera de ayuda de tres peldaños, en lugar de repetir

**Contexto.** Cuando un niño de 4 años no entiende algo, repetir la misma frase
más alto no ayuda: cambia el canal, no el concepto. La respuesta educativa es
cambiar de representación, y hacerlo en pasos, no de golpe.

**Decisión.** Ante un fallo, la actividad no se repite igual. Se sube un peldaño:

1. **Misma tarea, instrucción reformulada** (más corta, más concreta), generada
   con ADR-019 y validada con las mismas reglas.
2. **Misma tarea, apoyo visual**: los objetos se agrupan, se numeran o se
   destacan uno a uno mientras se cuentan.
3. **Tarea más simple de la misma habilidad**: menos elementos, mismo concepto.
   Si tampoco sale, el dominio baja la probabilidad y el planificador cambiará
   de habilidad en la sesión siguiente, no en la misma.

Cada peldaño se registra como `ayuda=1..3` en la evidencia. Un acierto tras
ayuda **no** cuenta como consolidación (ADR-014): cuenta como «necesita apoyo»,
que es información distinta y muy útil para el informe al adulto.

**Consecuencias.** El niño nunca se queda atascado repitiendo lo mismo, y el
adulto ve *en qué peldaño* se resolvió, que es la pista de qué le cuesta. El
sistema necesita tres representaciones por actividad, no una; el banco crece en
profundidad, no en número.

**Alternativas descartadas.** Repetir la misma pantalla: frustra y no enseña.
Pasar directamente a la actividad más fácil: pierde el concepto que se estaba
trabajando. Dar la respuesta: cierra la actividad, no el aprendizaje.

---

## ADR-021 — Lenguaje visual único y respuesta táctil explícita

**Contexto.** La primera versión funcionaba pero se veía plana: fondo crema, tarjetas
sin profundidad, objetos pequeños, botones que no parecían botones y, en móvil, media
pantalla vacía entre los objetos y las respuestas. El dueño lo resumió así: «mejorar la
interactividad y el plano visual, más parecido a Synthesis».

**Decisión.**

1. **Un solo lenguaje de piezas.** Tinta `#161233`, borde de 3 px, sombra dura de 6 px
   («pegatina»), esquinas de 20-28 px, cuatro acentos (violeta, coral, menta, ámbar) y
   nada de colores ad hoc. Los tokens viven en `:root` de `estilo.css`; una pantalla
   nueva no inventa colores, elige de la lista.
2. **Una columna que se lee de un vistazo.** Bocadillo arriba con la cola apuntando al
   compañero, juego en el centro, respuestas ancladas abajo, pie mínimo. En escritorio
   la columna se limita a 760 px y se centra: a 1280 px la escena se estiraba como un
   chicle y los platos parecían bandejas.
3. **Todo objetivo táctil mide 64 px o más**, y el dibujo nunca se come el área de
   toque: el relleno de las fichas va en píxeles, no en porcentaje (un `padding:9%`
   sobre un contenedor ancho dejaba el objeto en 16 px sin que nada avisara).
4. **El movimiento tiene un motivo.** Entrada escalonada de los objetos, respiración
   muy leve de lo que hay que contar, latido del bocadillo mientras el compañero habla,
   destello y estrella al acertar, temblor al fallar. Nada de animaciones decorativas
   infinitas sobre elementos que se arrastran. `prefers-reduced-motion` las apaga.
5. **Respuesta física.** `navigator.vibrate` 12 ms al tocar y un patrón corto al
   acertar, donde el navegador lo permita. Un toque sin respuesta en la mano se siente
   muerto, sobre todo con guantes o en una tablet vieja.
6. **Contar se ve.** Al tocar un objeto, la ficha se apaga y un marcador grande sube la
   cuenta; la voz dice el número que lleva, no el índice del objeto. Es lo que hace el
   dedo al contar y antes no tenía reflejo en pantalla.
7. **El desbloqueo de audio no tapa el juego.** Sustituye al velo difuminado a pantalla
   completa: tarjeta con el compañero, un botón grande y «Toca para oírme». El velo
   ocultaba justo lo que había que entender.
8. **Los platos son redondos.** Vistos desde arriba. En tarjeta rectangular se leían
   como dos barras blancas.

**Consecuencias.** Hay tres tamaños que se prueban en cada cambio: 390×844 (móvil),
844×390 (tablet en horizontal) y 1280×900 (escritorio). El horizontal tiene su propio
bloque de CSS compacto; sin él, 390 px de alto no dan para bocadillo, platos, fichas y
respuestas. Cualquier elemento nuevo debe caber en esos tres sin scroll.

**Alternativas descartadas.** Puntos, monedas y rachas para «motivar»: es exactamente
la deriva que prohíbe ADR-001. Degradados y sombras difusas: a tamaño de tableta se ven
sucios y cuestan pintar. Iconos de librería externa: una dependencia más y ningún
control sobre el trazo.

---

## Riesgos abiertos

| Riesgo | Mitigación actual | Vigilar |
|---|---|---|
| El niño pide la tablet como premio | Presupuesto fijo y franja horaria (ADR-009) | Si aparece insistencia diaria, bajar minutos |
| El adulto no hace las misiones | Panel con una sola misión y sugerencia de conversación | Si 2 semanas sin misión, replantear el formato |
| Contenido generado con errores | Revisión humana obligatoria (ADR-002, ADR-010) | Errores repetidos en el mismo bloque |
| Voz sintética que no se entiende | Frases cortas, botón de repetir, subtítulo | Que el niño pida repetir 3 veces seguidas |
| Vocabulario que solo funciona con personajes | Una de cada tres actividades usa objetos cotidianos (ADR-016) | Que no cuente tenedores en la mesa |
| Deriva a juego de recompensas | Sin puntos, sin rachas, sin monedas (ADR-001) | Aparición de mecánicas nuevas «para motivar» |

## ADR-022 — Planificador 70/20/10 con memoria entre sesiones

**Decisión.** Cada sesión son **seis pasos** repartidos así: cuatro de refuerzo
(la habilidad floja dentro de la banda 0,45–0,85), uno de mantenimiento (una
consolidada: ≥80 % sin ayuda, ≥4 intentos, sin practicar desde antes de la
penúltima sesión) y uno de exploración (un tema que el adulto haya marcado como
gusto del niño). Si no hay candidata para mantenimiento o exploración, ese hueco
vuelve al refuerzo: la sesión siempre tiene seis pasos.

**Cómo se guarda.** El plan se genera **una vez**, al abrir la sesión, con
`seed = time_ns()`, y se escribe en la fila de la sesión. `/api/paso` lo **lee**,
no lo recalcula: recargar no cambia la sesión y el reparto es reproducible.

**Evidencia.** Dos tablas nuevas, `estado_habilidad` y `interes`, se **recalculan
desde los intentos en crudo** (no se acumulan), para que el número del panel y la
decisión del planificador salgan de la misma fuente aunque se borre el progreso.
El peso de un tema decae ×0,9 cada vez que se usa: un interés no puede secuestrar
todas las sesiones.

**Por qué no lo decide el modelo.** El LLM narra; la dificultad y el reparto son
del motor (ADR-014). Un modelo que elige nivel convierte la progresión en ruido.

## ADR-023 — La estrella y el marcador no son puntuación

**Decisión.** La ⭐ que sube al acertar y el contador de objetos que se enciende
al contar **se quedan**, porque ninguno puntúa: la estrella es un refuerzo fijo
que aparece y desaparece —no se acumula, no se guarda, no desbloquea nada— y el
marcador es una ayuda al conteo, el equivalente a mover el dedo.

**Lo que los haría ilegales** (ADR-001): que la estrella se acumule en una
colección, que el contador se compare con el de ayer, o que cualquiera de los dos
aparezca en el panel del adulto como medida de progreso. El progreso se mide con
intentos, ayuda y misiones, no con estrellas.

**Señal de deriva.** Si alguien propone «una estrella más por racha» o «premio a
las diez estrellas», esto es puntuación con otro nombre.

## ADR-026 — El cierre es un ritual: comer y dormir hasta mañana

**Contexto.** El arco de doce pasos termina en una pantalla de despedida que
solo informa. La sesión no tiene un final *que se haga*, y el adulto pidió un
aliciente para volver cada día sin recurrir a rachas.

**Decisión.** El último gesto de la sesión es dar de comer al compañero: se le
acerca la comida, come, bosteza, se acurruca y la pantalla se apaga con «hasta
mañana». Al día siguiente está despierto otra vez.

Tres reglas que lo mantienen dentro de ADR-001 y ADR-023:

1. **No hay hambre.** El compañero nunca aparece triste, débil ni con un medidor
   que baje. Duerme porque el día ha terminado, no porque el niño haya fallado.
   Un animal que sufre si no vienes es culpa, no motivación.
2. **No hay racha ni contador de días.** Volver no acumula nada; faltar no quita
   nada. El tirón es el afecto («se ha dormido, mañana lo despiertas»), no la
   pérdida.
3. **Dormido significa cerrado.** Una vez alimentado, la sesión del día está
   hecha: entrar otra vez muestra al compañero dormido y la opción de la
   batería de práctica para el adulto. Eso da un final claro a los doce minutos
   sin poner un reloj delante del niño.

**Consecuencia.** El álbum de destrezas (ADR-026a) no se vacía nunca: los cromos
se encienden con la primera evidencia y se apagan a los siete días sin practicar,
y se vuelven a encender con la primera vez. El enfriamiento es información —lo
que no se practica se olvida—, no un castigo por la ausencia.

**Coste.** Una tabla de estado por día (fecha de la última comida), una animación
de tres fotogramas y un paso más en el cierre.

## ADR-027 — Números del 6 al 10 y su grafía; el conteo hasta 5 pasa a repaso

**Contexto.** El adulto vio que las actividades de contar pedían siempre cinco y
que, a los cuatro años y medio, contar hasta cinco ya está dominado. Pidió
trabajar los números del 6 al 10 y, más que contar, **asociar la cifra con su
cantidad**.

**Decisión.**
- `contar()` baraja la cantidad dentro de la banda del nivel (n1 2‑3, n2 4‑6,
  n3 7‑8) y admite `banda` en los parámetros de la actividad para las de 6‑10.
- Nuevas actividades de DE‑2: `act-de2-contar-6-10` (contar galletas de seis a
  diez) y `act-de2-cifra-grupos` (modo `cifra` de `elegir`: la cifra grande
  delante y tres grupos de objetos; se toca el que tiene esa cantidad).
  `generador.cifra()` rota el número por nivel (6‑7 / 7‑9 / 8‑10), tres grupos
  cercanos y objetos de la familia dibujada.
- En la batería de prácticas, si DE‑1 o DE‑2 están consolidadas (p ≥ 0,9 y
  n ≥ 6), cada una sale una vez y hasta cuatro huecos los ocupa la suma corta.
- DE‑1 (conteo hasta 5) sigue en el banco como repaso: el plan ya no la elige
  de foco porque su dominio está alto.

**Consecuencia.** Sube el juego de contenido sin añadir habilidades ni
mecánicas nuevas: `cifra` es un modo de `elegir`, con el mismo motor y las
mismas reglas de respuesta (tocar la buena avanza, la otra da pista).

**Coste.** Un modo más en `elegir` (unos 40 renglones de JS y 15 de CSS), una
función de generador y dos entradas de contenido.

## ADR-028 — Fluidez: relevo de escenas, acierto que sale del botón y caja imán

**Contexto.** El adulto marcó como techo la fluidez de Synthesis Tutor y pidió
una pasada con varios modelos. Cinco propuestas (deepseek‑v4‑flash,
claude‑sonnet‑5‑5, gpt‑6.1‑sol, glm5.4, qwen4‑max) coincidieron en tres cosas:
la pantalla no puede cortar en seco, el acierto tiene que nacer del botón y el
arrastre debe avisar antes de soltar.

**Decisión.**
- **Relevo:** la escena que sale sube 14 px y se desvanece (160 ms); la que
  entra hace lo mismo por hijos, en cascada con `--i` de 55 ms. El fin de
  sesión queda fuera (`.fin-escena`).
- **Acierto:** la tecla salta con rebote y suelta un aro que se expande desde
  su propio borde (`::after`, 550 ms); el verde es el mismo `--menta-osc`.
- **Imán:** al arrastrar, si la ficha está a menos de 26 px del borde de la
  caja o del plato, el destino la llama (`casi`).
- **Vida:** la bolita que toca late al entrar y el compañero respira suave.
- `prefers-reduced-motion` apaga todo ello.

**Consecuencia.** Cero píxeles de layout nuevo; el presupuesto de alturas a
390×844 no cambia. Las animaciones van por debajo de 500 ms: respuesta antes
que la mano.

**Coste.** CSS en un bloque al final de `estilo.css`, 20 líneas de JS en
`juego.js` (`escenaEntra`, la salida en `siguiente()` y el imán en
`arrastrar`).

## ADR-029 — El plan deja de repetir la misma pantalla y el Jardín de luces se juega entero

**Contexto.** El adulto probó el Jardín de luces (`/v2`) y «ha entrado en un bucle
de poner las letras de rex y dino en orden». La sesión guardada (105) lo confirmó:
11 de los 12 pasos eran `act-cr3-ordenar-palabra` en nivel 1, con `palabra: DINO`
fija en el escalón. Tres causas encadenadas: (1) el login pisaba el nivel de
todos los pasos con `_nivel = 1`; (2) CR-3 tiene una sola actividad en el banco
y el planista rellenaba con ella los diez huecos de refuerzo; (3) `variar()` no
tenía rama para `palabra`, así que el mismo escalón repetía la misma palabra.

**Decisión.**
- **Nivel:** `entrar` y `practica` dejan de sobrescribir `_nivel`; manda la rampa
  del plan (base − 1, base, …, base + 2) y la adaptación por intento.
- **Foco:** si la segunda destreza más floja está a ≤0,1 de la primera, el foco
  rota entre las dos al azar (con semilla); así el foco no se queda fijo días.
- **Sin monólogos:** si el foco solo tiene una actividad, los pasos impares de
  refuerzo los pone otra destreza (la más floja de las demás) y el nivel se
  recalcula para esa habilidad. Nunca dos pasos seguidos con el mismo id.
- **Variedad del contenido:**
  - `generador.ordenar_palabra`: palabras por nivel (3/4/5 letras: SOL, PAN, PEZ,
    MAR, LUZ / DINO, GATO, LUNA, MESA, PATO, NUBE / HUESO, PLATO, BALON, TIGRE,
    PERRO), deterministas por sesión y paso, sin repetir la del paso anterior.
    El YAML queda con SOL / DINO / HUESO (subir de nivel se nota en el largo).
  - `generador.sonido_inicial`: palabras que empiezan por E con su consigna
    («Espejo. ¿Con qué letra empieza?»), para que la voz no diga «Elefante»
    sobre «estrella».
  - La variación se aplica también en el paso 0: si no, el primer paso servía
    los datos fijos del YAML y salía el grupo de 8 con la voz «Toca el grupo de
    seis». La instrucción del YAML de `cifra` pasa a ser neutra.
- **v2 se juega entero:** `elegir/letra` y `elegir/sonido` leen `letras` como
  lista (llegaba como array y `.split` tiraba la pantalla: 0 botones y un
  TypeError). El modo `letra` respeta `escalones.opciones` (2 en el nivel 1).
- **Vista previa v2:** `/v2/ver/{id}?nivel=N&pin=…` crea una sesión de un paso
  marcada `_previa` (no suma intentos ni mueve dominio) y pinta 12 pips, para
  que el QA y las capturas se parezcan a una sesión de verdad.
- **QA v2:** `tools/qa_v2.py` recorre las 15 actividades × 3 niveles, resuelve
  cada pantalla y exige que llegue a `/fin`. 45/45 a 390×844, 844×390 y 1280×800.

**Consecuencia.** Una sesión sobre CR-3 alterna palabra y repaso (6 + 5 pasos),
sube de nivel 1 → 2 → 3 y no repite palabra seguida. La `entrar` ya no aplana
la rampa, así que el niño ve la escalera que el ADR-025 diseñó.

**Coste.** ~40 líneas en `app.py` (foco, alternancia, `_par_anterior`, ruta
previa), ~60 en `generador.py`, 6 en `v2.js` y el nuevo `tools/qa_v2.py`.

## ADR-030 — Ronda de arte de v2 con cinco modelos sobre capturas reales

**Contexto.** Con la base jugable, el adulto pidió pulir el diseño «con los
modelos más adecuados». Se pasaron seis capturas a 390×844 (suma, cifra, contar,
nido, caja, palabra) a claude-opus-5-5, claude-sonnet-5-5, gpt-6.1-sol, qwen4-max
y deepseek-v4-pro, con las reglas del producto como restricción.

**Coincidencia (aplicada).** Las tres nebulosas grandes ensuciaban el cielo; la
consigna no era un bocadillo; los pips no se leían; el «?» de la suma parecía
un botón; la caja tenía una banda ámbar que parecía un fallo; los grupos en
`flex-wrap` rompían en 8+1; las letras guía se confundían con las puestas; la
tarjeta de inicio era lo más pobre.

**Decisión.** Bloque aditivo al final de `v2.css` (nada de reescribir lo que ya
funciona):
- Cielo: luceros al 7–14 %, polvo al 32 %, fondo radial más profundo; pradera 96.
- Cabecera: careta 52, pips de 7 px con `hecho` teal y `ahora` ámbar de 10 px
  (sin píldora: es orientación, no barra de progreso), mandos 64 con disco
  oscuro y borde teal.
- Consigna: panel con degradado, borde teal tenue y cola **hacia arriba**
  (el compañero está en la cabecera); texto 21 px.
- Zona: halo radial teal al 13 % detrás de la tarea (llena el vacío sin ruido).
- Grupos y nido: panel sólido (el discontinuo queda para huecos vacíos).
- Suma: el «?» es un hueco (`pointer-events:none`, borde discontinuo ámbar).
- Cifra: `--cols` por cantidad (4→2×2, 6→3+3, 8→4+4, 10→5+5), tarjetas al ancho
  de su contenido y centradas.
- Letras: guía en contorno (`-webkit-text-stroke`), puesta en lima, hueco que
  toca con borde lima y pulso (`.ahora`, se mueve con `colocadas`).
- Caja: interior oscuro, sin banda ámbar, filo teal; tablero de fichas con
  filas equilibradas (4→2+2, 5→3+2) calculadas por nº de fichas.
- Inicio: tarjeta con borde, orbe más viva con anillo discontinuo girando.
- `@media (max-height:560px)`: tallas por `vh` para apaisado (52–96 px).
- Botones: `.num` y `.letra-op` en la misma familia de relieve (canto 7 px,
  pulsación 4–5 px).

**Descartado.** Numerar los pips (1/9, «3/10»), añadir textos nuevos y convertir
el «?» en una piedra más; nada de puntos, rachas ni contadores: ADR-001/023.

**Consecuencia.** El `qa_v2.py` sigue en 45/45 en los tres tamaños tras la
ronda; la cabecera mide 70 px, el bocadillo 52, la respuesta 112 y el pie 34
(medido en Chrome a 390×844).

**Coste.** Un bloque de ~140 líneas al final de `v2.css` y tres retoques de JS.


## ADR-031 — Un locutor con cola: la voz no se pisa ni se pasa de un ejercicio a otro

**Problema (owner, 16-12).** El audio «va a trompicones» y, cuando se contesta
muy rápido, la voz de una prueba sigue sonando en la siguiente.

**Diagnóstico.**
- Cada `decir()` incrementaba `turno` y mandaba parar la frase anterior: dos
  respuestas de red que llegan desordenadas se pisan, y una frase larga se corta
  a media palabra cuando entra la siguiente.
- `montar()` esperaba a la voz anterior **con tope de 1,8 s** y luego decía la
  consigna: si el refuerzo duraba más, la escena nueva aparecía con la voz
  vieja sonando y la consigna cortándola. Por eso «se pasaba» a la prueba
  siguiente.
- Las cadenas que dicen varias frases seguidas (contar 1…8, la suma «más uno,
  son cinco», la lección de sílabas) no estaban calentadas: cada frase esperaba
  a su descarga + TTS (mediana 40–160 ms, máximo 1,6 s) → huecos a trompicones.

**Decisión.**
- **Cola de voz única** en `v2.js` (`cola`, `actual`, `bombeando`): `decir()`
  encola y resuelve cuando esa frase termina; nunca hay dos frases sonando.
  `cortarVoz(motivo)` vacía la cola y para la que suene.
- **Cortar antes de construir** en `montar()` (si no, se cancelaba la lección de
  sílabas que acaba de encolar `build()`), y luego `decir(consigna)` ya.
- **El refuerzo se oye entero** antes de cambiar de pantalla: `exito()` espera
  a `decir(refuerzo)` con tope de 6,5 s y calienta la consigna siguiente en
  cuanto llega `res.escena`. Al entrar en `exito()` se corta lo que quedase
  (varios «¡Dentro!» de la caja, la consigna) para que hable el acierto.
- **Lo inmediato manda**: al acertar (`cortarVoz('acierto')`), al fallar
  (`'fallo'`, la ayuda no espera a la lección) y al colocar una sílaba
  (`'silaba'`).
- **Calentar lo que viene**: `calentar()` comparte la descarga en vuelo
  (`enVuelo`); `numerar()` calienta todos los números antes de empezar; la
  consigna siguiente se calienta durante el refuerzo.
- **Se revisa por log, no de oído**: `vozEvento()` manda eventos
  (`encola`, `baja`, `suena`, `fin`, `corte`, `error`, `audio`) con
  `navigator.sendBeacon('/api/log')`; el servidor los imprime como `[voz] {json}`
  (docker logs). `tools/probar_voz.py` arranca Chrome con autoplay permitido,
  contesta rápido 12 pasos y falla si hay dos `suena` sin `fin`/`corte` en medio;
  informa de cortes, huecos fin→suena y latencia del TTS. Última pasada:
  0 solapes, 0 errores, cortes solo por `silaba`/`acierto`/`exito`, huecos de
  caché 2–98 ms.

**Coste.** Un `POST /api/log` por evento (sendBeacon, best-effort, sin
respuesta) y hasta ~1–2 s más por paso a cambio de que el refuerzo se oiga
entero. QA (`qa_v2.py`) y `probar_avance.py` no se enteran: su AudioContext
queda suspendido y `decir()` resuelve al instante.

## ADR-032 — Leer sílabas: «la eme con la a suena ma», solo con M, P, T y N

**Problema (owner).** Faltaba enseñar la síntesis («la M con la A suena MA») y
las palabras traían consonantes que aún no toca (C, S, L: CASA, LUNA).

**Decisión.**
- Palabras solo con **M, P, T y N**: nivel 1 MAPA·MANO·MOTO·MONO (2 sílabas);
  nivel 2 PATO·PINO·TOPO·NENA; nivel 3 de tres sílabas TOMATE·PEPINO·PATATA
  (el motor parte la palabra en pares: TO·MA·TE). El pozo de distractores de
  `silabas` en `v2.js` también se limita a esas consonantes.
- **La lección suena antes de la pregunta**: al montar, el cliente encola una
  frase por sílaba con el nombre de la letra (`La eme con la a suena ma.`,
  `NOMBRE = {M:'eme', P:'pe', T:'te', N:'ene'}`), y al colocar cada sílaba la
  repite (cortando la cola). La consigna queda en «¿Qué palabra sale?».
- En cada hueco se ven las dos letras que se juntan (`M + A`, pequeñas) y al
  rellenarlo, la sílaba.
- **Al terminar se enseña el dibujo de la palabra** (`.dibujo-palabra`,
  `/img/<palabra>-1.svg` → `r-<palabra>.png` en `ARTE`), generado con
  `qwen-image-2.1` en el mismo estilo que el resto (13 piezas: se descartaron
  NATA, PATA, TAPA y TINA porque un modelo de visión no las leyó a la primera;
  «nota» se rehízo en dorado para contrastar con el cielo).
- La voz no dice letras sueltas en mayúscula: el texto que suena va en
  minúsculas y con el nombre de la letra, para que Piper no deletree.

**Verificado.** `validar_contenido.py` OK; `qa_v2.py --solo
act-cr3-leer-silabas` 3/3 a 390×844 (también el nivel de tres sílabas); captura
revisada a 390 (tres huecos con `T+O`, `M+A`, `T+E`, sin desbordes).


## ADR-033 — La voz no se pierde: contenedor con 2 CPU, síntesis aparte y reintento

**Problema (owner, 16-12).** «El audio sigue funcionando a ratos, en las de
lectura a veces dice las letras y las sílabas y otras no»; al descubrir la
palabra no se oía.

**Evidencia (log de voz de producción, 108 eventos de una sesión real).** 7
descargas de voz fallidas con motivo `red`: la lección de sílabas (`calentar`
de 3 fórmulas a la vez), «La ene con la o suena no.» y la frase de la palabra
(«pa, ta, ta... patata. ¡PATATA!…»). Causa: el tope de descarga era 4 s y la
síntesis en frío tardaba 2,7–3 s con el contenedor a **0,4 CPU** (`--cpus 0.4`),
en serie bajo el candado global del TTS; 3–4 peticiones a la vez pasaban del
tope y se abandonaban. El `fetch` abortado dejaba la frase sin sonar (error
silencioso en pantalla). Además el precalentado corría en un **hilo** del
servidor y, al compartir candado, una frase nueva podía esperar 9,4 s detrás
de él (medido).

**Decisión.**
- **Contenedor con 2 CPU y 768 MB** (`deploy/run.sh`, `set_password.sh`): la
  síntesis en frío pasa de 3,6–5,7 s a 0,9–1,9 s.
- **Precalentado en proceso aparte** (`voz.precalentar` lanza un hijo con la
  lista de frases y comparte `/data/voz`; el `.tmp` del WAV lleva el pid). Así
  no compite por el candado del servidor.
- **Frases dinámicas primero en el precalentado** (`_frases_dinamicas`): las 20
  fórmulas «La eme con la a suena ma.», las sílabas sueltas, la frase de fin de
  palabra y el refuerzo de cada palabra, números en minúscula («uno»…), «más N»,
  «son N», «¿Qué palabra sale?», «Casi. Mira otra vez.», «¡Dentro!».
- **Descarga con tope de 9 s y segundo intento** (`eventos reintento`/`error`).
- **`decir()` calienta la frase siguiente de la cola** mientras suena la actual;
  en sílabas ya no se descargan 3–4 fórmulas a la vez; `montar()` calienta
  también el refuerzo.
- **`despertarAudio()` en cualquier `pointerdown`** (global, captura) y
  `ctx.onstatechange` → `bombear()`: si el móvil duerme el AudioContext la
  frase se registra como `pausa` y no se bloquea la pantalla.
- **La palabra se dice y se ve**: al completarla suena
  «pa, ta, ta… patata. ¡PATATA! Lo has leído tú.», el bocadillo pasa a
  «¡PATATA!», el resultado se pinta en verde y el dibujo aparece debajo de la
  ecuación (no dentro de la fila).

**Interfaz de sílabas.** Las tres sílabas caben en una fila a 390 px
(`:has(.hueco-silaba:nth-child(5))` aprieta huecos y signos); las letras
pequeñas del hueco («P + A») van en `clamp(13px, 3.6vw, 19px)`; el dibujo
`clamp(96px, 26vw, 148px)` debajo.

**Verificado.** `probar_voz.py` 12 pasos: 0 solapes, 0 errores; `qa_v2.py`
sílabas 3/3 a 390×844 y suma 3/3; `probar_avance.py` OK; capturas antes/después
de nivel 2 y 3 revisadas a 390; frase nueva en caliente: 0,9–1,9 s.


## ADR-034 — Sílabas de una en una y voz un poco más lenta

**Problema (owner, 16-12).** «En las de lectura es mejor que vayamos sílaba a
sílaba: en TOMATE, la T con la O suena TO y esperar a que lo elija; después M
con A… Si pulsa una incorrecta, leer la sílaba de la misma forma: la T con la A
suena TA.» Y «el audio va muy rápido».

**Antes.** Al montar se encolaban TODAS las fórmulas de la palabra y luego la
pregunta «¿Qué palabra sale?»; el niño podía tocar en medio y el flujo no
esperaba a nadie.

**Decisión.**
- `v2.js` modo `silabas`: estado `puestas`; `pedir()` pone la burbuja
  «¿Dónde está TO?» y dice solo la fórmula de ESA sílaba
  (`La te con la o suena to.`). `montar()` salta la consigna genérica en las
  escenas `modo === 'silabas'` (la voz la lleva la actividad desde `build()`).
  Al tocar la correcta: se rellena el hueco, `cortarVoz('silaba')` y `pedir()`
  de la siguiente (o final: `¡PALABRA!` + imagen + frase+refuerzo).
  Al tocar una incorrecta: `reaccion('duda')`, clase `mal`, `S.fallos += 1`,
  y se dicen DOS fórmulas: la pulsada (`La te con la a suena ta.`) y otra vez la
  que toca; a la segunda equivocación `senalar()` marca el botón (`pista`,
  `S.pista = true` → ayuda 2 al servidor).
- `marcar()` (data-ok de la sílaba que toca) va DESPUÉS de crear los botones:
  al rodar `pedir()` antes del bucle el primer data-ok no existía y el QA no
  tenía botón que pulsar (detectado con la prueba de flujo, no por el QA).
- `generador.leer_silabas` y el YAML: consigna de respaldo «Escucha y toca la
  sílaba.» (la usada antes deja de sonar en este modo).
- `voz.py`: `TUTOR_VOZ_RITMO` por defecto 1.10 → **1.22** (25 % más lento).
  Cambia `LENTO`, luego cambia la clave del caché y `version_voz()` (las URLs
  del audio cambian y el móvil vuelve a pedir la voz nueva; el precalentado en
  subproceso regenera en segundo plano). Si el owner quiere otro punto, es ese
  número.

**Verificado.** Prueba de flujo con Chrome real (autoplay permitido, preview
nivel 3): PATATA → «¿Dónde está PA?» → toca TA mal: suenan `ta` y `pa` (en
ese orden, según `[voz] suena` del log) → PA → TA → TA → «¡PATATA!» + imagen;
el log muestra una fórmula por sílaba y ninguna de más. `qa_v2.py` sílabas
3/3 y `probar_voz.py` OK.


## ADR-035 — Tercera pasada de rendimiento, accesibilidad y limpieza (4 agentes)

Disparados 4 agentes de solo lectura (backend, front, UX/a11y, QA/contenido). Se
aplicó lo verificado con evidencia; lo dudoso o caro queda al final.

**Backend (`web/app.py`, `web/voz.py`).**
- **GZip solo para texto**: en la versión fijada de Starlette (0.41) el
  `GZipMiddleware` recomprime también PNG y fuentes. Un middleware interior
  `sin_gzip_binario` pone `Content-Encoding: identity` a `image/`, `font/` y
  `audio/`: el de Starlette respeta esa cabecera y los binarios pasan tal cual.
- **`cargar_habilidades()`** cacheado por mtime (se parseaba el YAML en cada
  `/fin`, `/album` y panel: 25–80 ms por petición).
- **`/api/intento` atómico**: `_fase` + `UPDATE fases ... WHERE COALESCE(completado,0)=0`
  + `INSERT intentos` + `actualizar_dominio(..., conexion=c)` + `actualizar_estado`
  + plan en UNA transacción; `repetido = cur.rowcount == 0`. Dos POST
  simultáneos ya no duplican intento, Elo ni nivel.
- **`actualizar_estado`** con agregado SQL (COUNT/SUM/AVG/MAX) y `seguidos`
  sobre los últimos 200 intentos (antes traía todo el historial: 39 ms con
  20.000 filas).
- **La escena adelantada anota la vista** (`_escena_payload(fila, siguiente)`
  sin el `False`): el cliente ya no llama a `/api/vista` y `/api/salud` no
  podía ver colgadas.
- **`/api/voz`** exige sesión (401 sin cookie) y frase de 1–240 caracteres;
  `voz.disponible()`/`_ruta()` usan el `MODELO` ya resuelto y no hacen
  `mkdir`/`stat` de más.
- **`/api/log`** acepta un lote (hasta 60 eventos) y `/api/dicho` pasa a `def`
  con `Body` y valida objeto; `intento` devuelve 400 si `indice`/`ms` no son
  números; `api_vista` rechaza índices negativos.
- **Arte en WebP**: `_ruta_arte()` prefiere `r-*.webp` (224 px, q82: 37 piezas
  de 2,77 a 0,31 MB); `mimetypes.add_type("image/webp", ".webp")` es necesario
  para que `StaticFiles` no lo sirva como texto. `version_imagenes()` hashea la
  ruta que se sirve.

**Front (`v2.js`, `v2.css`, `v2.html`).**
- **Registro de voz en lotes**: `vozEvento()` acumula y manda un solo POST cada
  segundo o al ocultar la pestaña (antes: un beacon por evento, ~50 peticiones
  por paso).
- **La frase final (frase + refuerzo) se calienta** al entrar en `exito()`
  (antes se calentaba el refuerzo suelto, que no es la URL que suena);
  `montar()` calienta la ayuda; el temporizador de seguridad de `reproducir`
  se limpia al terminar.
- **Doble toque = un fallo** (debounce de 350 ms en `fallo()`); al acertar se
  desactivan los botones de opciones; los botones `usada` se deshabilitan de
  verdad (`disabled`).
- **Accesibilidad**: aria-label en fichas, altavoz y objetos de contar (role
  button + Enter/Espacio; **superado por ADR-036**: los objetos de contar ya no
  se tocan); `pips` con role progressbar y valuenow/max; `#inicio`
  como dialog modal con foco en el orbe; el icono de sonido ya no fuerza
  reflow.
- **Animaciones**: `.obj` solo anima al entrar (fuera el `flotaObj` infinito de
  5–10 imágenes), `.lucero` sin blur ni animación (era invisible), `.obj.contada`
  vuelve a escalar, `.ficha.mal` tiembla, `bien` bota en fichas y letras,
  reduced-motion cubre las animaciones nuevas, `.pip` más visible y 4 px a
  ≤350 px, letras de sílaba `clamp(17px,4.8vw,24px)`.
- Limpieza: fuera `animo()`, `enviar()`, `usados`, bucle vacío, reflow del
  altavoz, `userVersion` inexistente; `aplicar()` envuelve `montar()` en
  try/catch y registra `pintado` en vez de dejar la promesa rechazada; la
  careta lleva `?v=` (y .webp) para la caché inmutable.

**Queda anotado (no aplicado).** `/cambios` de vídeo/KPI no aplica aquí. De los
informes: reparto con total impar (latente: el generador nunca lo produce),
prórroga cuando ya se pasó el tiempo, no avanzar si `/api/intento` falla
(hoy se salta el paso sin registrarlo: riesgo real), reanudar por índice tras
recargar (hoy vuelve al paso 0), fallback de `img()` sin `onerror`, y borrar
los 13 PNG antiguos sin uso (6,7 MB).


**ADR-034 (matiz, 16-12).** El owner pidió bajarlo más: `TUTOR_VOZ_RITMO` por
 defecto 1.22 → **1.35**. Cambia `LENTO`, la clave del caché y `version_voz()`; el
 precalentado en subproceso regenera los WAV en segundo plano.


## ADR-036 — Contar sin tocar los objetos, pulsaciones largas y registro de interfaz (20-12-2026)

**Contexto.** El owner pide tres cambios tras ver al niño usar el tutor: (1) en
los ejercicios de contar, no depender de tocar objeto a objeto porque los toques
se desincronizan y confunden; (2) las pulsaciones de un niño son más largas que
las de un adulto y deben ser válidas como respuesta; (3) hace falta un registro
de ejecución que permita detectar errores de pulsado, audio o red.

**Decisión.**
- `buildContar` deja los `.obj` como imágenes sin rol, sin `tabIndex`, sin
  listener ni `aria-label` de «toca para contar». Se miran y la respuesta se
  elige entre los tres números (`botonesNum`). `numerar()` sigue marcando
  `.contada` solo durante la explicación.
- Nuevo helper `pulsar(el, fn, nombre)` en `v2.js`: escucha `pointerdown` →
  `pointerup` con el mismo `pointerId` y resuelve ahí, sin depender del `click`
  del navegador (que una pulsación larga puede cancelar por selección o menú
  contextual). Mantiene `click` como respaldo (deduplicado 700 ms) para
  teclado y `element.click()`, y `Enter`/Espacio. Se usa en todos los botones
  de respuesta, fichas, platos, altavoz, repetir, silencio, orbe y empezar.
  `contextmenu` se previene sobre botones, orbe, bocadillo y escena; CSS añade
  `-webkit-user-select:none` y `-webkit-touch-callout:none`.
- **Registro `[ui]`.** `uiEvento(tipo, datos)` reutiliza el buzón de `/api/log`
  con `cat:"ui"` (la voz lleva `cat:"voz"`). Se registran cada `pulso` (con
  `ok`, `ms`, `q` y `via`), `sin_red` y `js_error` (window.onerror y
  unhandledrejection); los errores de voz ya existentes (`error`, `corte`) se
  guardan también. El servidor imprime `[ui]`/`[voz]` en `docker logs` y
  guarda en la tabla `eventos` (tope 3000 filas) los eventos `ui` y los
  errores de voz. El panel `/adulto` muestra una sección «Avisos recientes»
  con los últimos 15 pulsos cancelados, fallos de red, errores JS y errores de
  voz. `ses` se obtiene de `sesion(request)["id"]`, no del `Row` completo.

**Pruebas.** QA v2 sobre contar (6/6), cifra/suma/letra/sílabas (12/12) y
arrastre/platos/patrón/nido/sonido (15/15). Prueba con toque táctil de 1,1 s
en un objeto (no marca `.contada`, sin rol) y en el número correcto (resuelve y
sale `bien`); el log `[ui]` muestra `pulso` `ms≈1114` y la fila queda en
`eventos` con la sesión. Panel comprobado con un pulso `ok:false`.


## ADR-037 — Revisión UX/UI, arte nuevo, más variedad y rendimiento (22-12-2026)

**Contexto.** El owner pide una revisión del producto con ojos de niño de 4 años
y medio: que sea más atractivo gráficamente, que aumente la variedad de palabras
para leer, sumas y juegos, y que se optimice el rendimiento, comprobando todo con
pruebas reales. Se despacharon cinco agentes de solo lectura (arte, UX/visual,
variabilidad, rendimiento, cierre/inicio/voz) y se aplicó lo que se sostuvo en
el código.

**Decisión.**

- **Arte (18 piezas nuevas, todo WebP):** ilustraciones propias para las palabras
  de leer por sílabas `PITO, PUMA, PATA, TINA, NATA, META` y para el sonido
  inicial de la E (`ELEFANTE, ESTRELLA, ESCALERA, ESPEJO, ESPADA, ESCUELA,
  ESCOBA, ERIZO, ENANO, ESPUMA`), más `r-baya` (arándanos para dar de comer) y
  `r-casa` (misión). Se borran 54 PNG obsoletos o duplicados (los 13 restos de
  v1 y los 41 duplicados de los WebP): `web/static/arte` pasa de 9,8 MB a
  ~0,55 MB. En `ARTE`, `pata` va **después** de `patata` (`patata-1` empieza
  por `pata`).
- **Más variedad sin cambiar la habilidad** (`web/generador.py`, todo
  determinista por sesión y paso): `SILABAS` 4/10/3 (17 palabras, solo M/P/T/N y
  sin tildes); `SONIDO_E` 8/9/10 con `letra` y `ayuda` dinámica; `SUMAS` hasta
  total 10 en nivel 3 (n1 ≤4, n2 ≤6) y en `act-de12-suma-huevos` rota la forma
  del huevo entre pasos (una sola forma por suma); `NIDOS` admite total 4 o 5
  manteniendo que falten 1/2/3 según nivel; el patrón de pokébols rota entre los
  cuatro colores con AB hasta nivel 2 y AAB en nivel 3 y refuerzo dinámico; el
  modo `letra` elige de `parametros.letras`; nueve familias nuevas para contar y
  cifra reutilizando arte (`pato, pino, tomate, pepino, patata, topo, mono,
  nota, hoja`) con concordancia de género; `_par_anterior` reconstruye con memo
  la cadena de pasos anteriores con su `evitar` real (antes solo miraba el paso
  inmediato de la misma actividad y trataba el paso 0 como YAML fijo) y
  `aplicar_variedad` copia `letra`, `opciones`, `patron`, `visibles` y
  `total_nido`. `validar_contenido.py` admite sumas hasta 10 y nidos hasta 5 y
  comprueba letra/palabra de sonido; `tools/test_generador.py` valida el banco
  generado (consonantes, arte, rangos). Se actualizan los textos fijos del YAML
  que contradecían la variación (ejemplo/ayuda de sonido, refuerzo de patrón,
  ejemplo del nido).
- **UX/UI y gráficos (`v2.css`, `v2.js`, `v2.html`):** objetos de contar más
  grandes y en rejilla equilibrada según `data-n` (3/4/5+ y 9/10 en 5 columnas);
  en apaisado `caja` y `platos` van en fila (antes la caja se aplastaba a 42 px
  y los platos se recortaban) y `cifra` pasa a fila sin estilos inline; la caja
  gana contraste (borde discontinuo teal 3 px y boca hundida); el altavoz de
  `sonido` es SVG (no el emoji 🔊, que salía como caja sin fuentes emoji) y
  muestra el dibujo de la palabra; la serie del patrón va sobre panel; los
  botones de mandos en apaisado tienen área táctil de 64 px con disco de 52; la
  tarjeta de inicio es opaca y muestra al compañero real de la sesión (nombre e
  ilustración dentro del orbe, servido desde `/v2` y `/v2/ver`) en vez del
  «Zum» fijo; `pulsar()` descarta el `pointerup` si el dedo termina fuera;
  `vuelaEstrella` usa SVG; el índice se guarda con `history.replaceState` en
  `?i=` para reanudar al recargar; el altavoz de silencio actualiza su
  `aria-label`; `theme-color`, `color-scheme`, favicon vacío y safe-area.
- **Cierre (`/fin`) en el jardín de noche:** `fin.html` deja de extender la v1
  clara y usa `v2.css` + `fin.css` nuevos: compañero del set (con Zzz y filtro
  de dormido al haber comido), misión con ilustración, botón de audio que pide
  `/api/voz` del servidor (nunca `speechSynthesis`), ritual de dar de comer con
  `r-baya`, «Mañana: …», resumen del adulto plegado y prórroga con PIN. El
  motivo `tiempo` se conserva en `/comer`, `/fin/mision` y al recargar.
  `/adulto` deja de desbordar a 390 px (`min-width:0` en el PIN) y `/entrar`
  gana label y `role="alert"`.
- **Rendimiento:** `bd()` reutiliza una conexión SQLite por hilo (antes 5–7
  conexiones y PRAGMA por petición; medido: `/api/escena` p50 8,1→4,1 ms y
  `/api/intento` 10,3→5,4 ms en el mismo entorno); `GZipMiddleware` a nivel 6;
  `/api/log` descarga el trabajo síncrono con `run_in_threadpool`;
  `version_imagenes()` se precalienta al arrancar; `/img` y `/api/voz` con `?v=`
  pasan a `Cache-Control: immutable` de un año; `v2.html` precarga la fuente
  Nunito; `img()` canonicaliza los ids sin el `-N` final (de 48 a 16 peticiones
  de imagen y 199 KB menos por sesión de doce pasos); se precargan las imágenes
  de la escena que ya viene en `/api/intento`; la ayuda de voz deja de
  descargarse siempre (solo si el niño tarda o falla); el log de voz/UI agrupa
  más (24 eventos / 2 s); las animaciones que repintaban `text-shadow` o
  `box-shadow` infinitos pasan a `transform` o a estado estático; se quita el
  doble parseo del plan en `/api/escena`.
- **Voz:** `_frases_dinamicas` precalienta también las palabras y ayuda de
  sonido, los refuerzos de patrón, las instrucciones de cifra 6–10 y las frases
  de contar de las familias nuevas y con color.

**Pruebas.** QA v2 48/48 a 390×844, 844×390 y 1280×800 (en la segunda pasada,
con el reparto nuevo de objetos); casos extremos forzados y capturados: suma
5+5 (balones y huevos triangulares), nido de 5 con 2 visibles, patrón AAB
amarillo/verde, contar 10 huellas, sílabas NATA y sonido ESPUMA a 390 y
apaisado sin desbordes; `probar_avance.py` y `probar_voz.py` sin regresión;
validadores `validar_contenido.py` y `test_generador.py` en verde. El cierre se
comprobó en `/fin` con y sin comida, en 390×844 y 844×390 (390 exactos de alto),
y `/adulto` a 390 sin scroll horizontal. No se pudo probar la voz real en el
Chrome de QA (AudioContext suspendido); el botón de la misión usa el mismo
`/api/voz` verificado por HTTP (`audio/wav`, `immutable`).


## ADR-038 — Fuera el modo «palabra» (ordenar letras) y TINA de sílabas (22-12-2026)

**Contexto.** El owner pide borrar el modo de ordenar letras sueltas y quitar la
palabra TINA de leer por sílabas. `act-cr3-ordenar-palabra` ya estaba retirada
(`estado: retirado`) y no entraba en planes nuevos, pero seguían vivos su
código de generación, su rama de interfaz y su actividad en el YAML.

**Decisión.** Se elimina por completo el modo `palabra`: `PALABRAS` y
`ordenar_palabra()` y la rama `modo == "palabra"` en `web/generador.py`; la rama
`modo === 'palabra'` en `web/static/v2.js` (queda el fallback de modo
desconocido); el modo en `MODOS` y su comprobación en `tools/validar_contenido.py`;
y la actividad `act-cr3-ordenar-palabra` de `curriculum/actividades.yaml` (su
misión `mision-cr8-trazo` sigue referenciada por el trazo). En `SILABAS` nivel 2
se quita `TINA` (quedan 9: `PATO, PINO, TOPO, NENA, PITO, PUMA, PATA, NATA, META`)
y se borra `web/static/arte/r-tina.webp` y su entrada en `ARTE`; el total de leer
por sílabas queda en 16 palabras (4/9/3). También se quita la frase suelta
«¿Qué palabra sale?» del precalentado de voz.

**Pruebas.** `validar_contenido.py` y `test_generador.py` en verde; QA v2
completo 48/48 a 390×844 y 3/3 sobre `act-cr3-leer-silabas` en 844×390; sin
referencias a `PALABRAS`, `ordenar_palabra`, `TINA` ni `r-tina` en código, YAML,
plantillas ni JS activos.


## ADR-039 — Voz natural y sincronizada: conteo en una frase y fuera ecos (23-12-2026)

**Contexto.** El owner nota que en la misma pantalla hay expresiones a
velocidades distintas y palabras que se repiten varias veces seguidas. Sin
poder oírlo, se midió en el WAV y en el log `[voz]`: los números sueltos tenían
duraciones muy dispares («uno» 0,33 s y «cinco» 0,79 s, ambos de dos sílabas;
velocidad mínima 1,66 grupos vocálicos/s frente a 6,39); `numerar()` encolaba
un WAV por número con 90 ms de espera; contar 7 decía «siete» tres veces
seguidas (último número, «Son siete.» y «¡7! Justo esas.»); `cifra` llegaba a
cuatro; `silabas` decía «mono. ¡MONO!» y en PATATA repetía la fórmula entera
de TA porque hay dos TA; `caja` repetía «¡Dentro!» por ficha; `suma` encolaba
«más uno» y «son tres» como frases sueltas; al pulsar una respuesta,
`pointerdown` la recitaba y `cortarVoz` la cortaba a mitad. Además, en
`repartir` el selector `p.querySelectorAll('.dentro img')` coincidía con
`#escena.dentro` (la clase de entrada de escena): contaba la foto del plato
como una ficha («cuatro tenedores: tres y tres») y al devolver una ficha podía
mover el dibujo del plato.

**Decisión.**
- **Conteo continuo y sincronizado.** `_frases_dinamicas` precalienta
  `uno, dos, … N.` (N 1–10). `numerar()` descarga UNA frase, detecta el inicio
  de cada número por energía del AudioBuffer (marcos RMS de 20 ms, umbral 4 %
  del máximo, se unen huecos < 85 ms y se descartan tramos < 80 ms) y enciende
  cada globo con `decir(frase, {marcas, alMarca})`; medido: marcas del WAV y
  eventos `num` coinciden dentro de ±30 ms. Si el AudioContext no corre (QA) o
  está silenciado, los globos se pintan en 70 ms. `cortarVoz()` limpia los
  temporizadores.
- **Sin ecos.** `generador.contar` y `cifra` dan refuerzos genéricos sin
  número; `cifra` dice solo «Ese grupo tiene N.». `suma` cuenta 1..a y continúa
  con «más b son c.» (el «a» del final de la cuenta no se repite al empezar la
  frase). `silabas` pide «Otra vez ta.» si la sílaba siguiente es igual a la
  anterior y el refuerzo ya no repite la palabra. `repartir` no cuenta en voz
  alta los dos platos; dice «dos y dos son cuatro.» y calcula el total por
  `2*a`. `caja` y `platos` sustituyen el «¡Dentro!» por ficha por un tintineo
  Web Audio (`tintinear`). En `repartir`, `fichasEn(p)` busca dentro del div
  `.dentro` del plato concreto (`dentroDe`) en vez de usar el selector suelto
  `.dentro img`, que también casaba con `#escena.dentro`; así el número de
  fichas es el real (2+2 en nivel 2, «dos y dos son cuatro») y devolver una
  ficha no toca el dibujo del plato. Precalentado de las frases finales montadas, `más b
  son c.`, `Es/Hay X.`, `Otra vez sílaba.`, `¡Con la E!` y `_frases_dinamicas`
  deduplicada con `dict.fromkeys` (523 frases fijas).
- **Botones sin cortes.** La opción correcta ya no se recita en `pointerdown`;
  la equivocada dice «Es cinco.» / «Hay cinco.» (frases cortas precalentadas) y
  `fallo()` encola la ayuda detrás (`previa`/`vozDeBoton`) en vez de cortarla.
  La cifra grande dice «Es siete.». El ritmo global `LENTO=1.35` no se toca.

**Pruebas.** `validar_contenido.py` y `test_generador.py` en verde. QA v2
48/48 a 390×844; QA dirigido tras el último cambio (reparto, suma, sonido,
contar, cifra, sílabas) sin fallos. `probar_voz.py` 10 pasos: 0 solapes, 0
errores, huecos de caché 1–78 ms tras el primer paso, 0 palabras repetidas
seguidas (antes 7); sesiones por modo con Chrome real (cifra, suma, reparto,
caja, sílabas, sonido, patrón) sin ecos; PATATA dice «La te con la a suena ta.»
→ «Otra vez ta.»; pulsar una opción equivocada deja terminar «Es uno.» y encola
la ayuda 21 ms después sin corte; reparto nivel 2 con 4 fichas dice «dos y dos
son cuatro.» y conserva el dibujo de los platos al deshacer un reparto
desigual. Métricas del log: CV de velocidad 0,32→0,19, repetidas adyacentes
por paso 7→0 (salvo la TA propia de PATATA), velocidad mínima 1,66→2,63
grupos/s; sincronía de globos ±30 ms.


## ADR-040 — Las sumas que se practican nunca pasan de 5 (23-12-2026)

**Contexto.** El owner pide que las sumas que hay que practicar sean como
máximo de 5 en total. La habilidad `DE-12` ya se llama «Suma hasta cinco»
(`curriculum/habilidades.yaml`), pero el banco generado tenía pares hasta 10
(`SUMAS` nivel 3) y el YAML de `act-de12-balon-suma` llegaba a 2+2 con el
comentario «suma hasta 4»; el generador podía sacar 4+2, 5+5 o 6+4.

**Decisión.**
- `web/generador.py` `SUMAS`: nivel 1 hasta total 4 (`1+1 … 3+1`), nivel 2
  resultados 4–5 (`2+2, 3+1, 1+3, 3+2, 2+3, 4+1, 1+4`), nivel 3 descompone el 5
  de todas las formas (`1+4, 4+1, 2+3, 3+2`). Ningún par suma más de 5.
- `curriculum/actividades.yaml`: `act-de12-balon-suma` nivel 3 pasa a `3+2`
  (total 5) y el comentario a «suma hasta 5»; `act-de12-suma-huevos` ya tenía
  `3+2` en nivel 3. Los escalones 1 y 2 siguen dentro del límite.
- `tools/validar_contenido.py` rechaza `a+b > 5` (y sumandos <1) con el mensaje
  «se sale de hasta cinco»; `tools/test_generador.py` exige `a+b ≤ 5` y lo
  anuncia en su resumen. El precalentado de voz no necesita frases nuevas:
  todos los pares posibles ya estaban en `SUMAS`.

**Pruebas.** `validar_contenido.py` y `test_generador.py` en verde; 200
semillas por nivel generan solo pares con total ≤5 (niveles 1/2/3: máximos 4,
5 y 5); QA dirigido de `act-de12-balon-suma` y `act-de12-suma-huevos` 6/6 a
390×844; sin cambios de interfaz.


## ADR-041 — La suma se explica contando los dos grupos y cerrando con la ecuación (24-12-2026)

**Contexto.** Al acertar una suma, la explicación contaba en voz alta solo el
primer grupo (`uno, dos, tres.`); el segundo se marcaba con números encima pero
mudo, y la frase final era «más dos son cinco.» encadenada al conteo. El dueño
lo detectó jugando: la mitad de la suma no se explicaba y el cierre no se
entendía como una cuenta completa.

**Decisión.**
- En `web/static/v2.js`, la explicación de `modo: suma` cuenta **los dos
  grupos** con `numerar(..., 1)` (cada uno desde 1, con su globo y su voz) y,
  después de llenar el hueco con el total, dice la ecuación entera:
  «dos más tres es igual a cinco.».
- `web/app.py` (`_frases_dinamicas`) precalienta esas frases completas para
  todos los pares de `generador.SUMAS` en lugar de las antiguas «más N son M.».

**Pruebas.** Sesión forzada de `act-de12-balon-suma` (niveles 1-3) con audio
real en `tutor-test` y log `[voz]`: se oye «uno, dos, tres.» + «uno.» +
«tres más uno es igual a cuatro.»; «uno, dos, tres.» + «uno, dos.» + «tres
más dos es igual a cinco.»; «uno.» + «uno, dos, tres, cuatro.» + «uno más
cuatro es igual a cinco.», sin solapes ni errores. `validar_contenido.py` y
`test_generador.py` en verde; QA dirigido de las dos actividades de suma 6/6 a
390×844; `probar_avance.py` AVANCE OK.

## ADR-042 — El plan no se vuelve de contar: foco por tramos y sílabas garantizadas (24-12-2026)

**Contexto.** El owner juega y reporta: «me salen siempre tareas de contar y no
de lectura por sílabas». En la base, la sesión 154 salió con foco `DE-1` (5
pasos de contar) y una sola sílaba en el paso 11; el estado de dominio tenía
`CR-2` en 0,792 (única destreza en la banda 0,45–0,85) y `DE-1` en 0,882.
Tres causas encadenadas en `elegir_plan`:

- La rotación de foco comparaba solo `|p1 - p0| ≤ 0,1` sin mirar el tramo:
  `DE-1` (fuera de banda, 0,882) le quitaba el foco por azar a `CR-2` (en
  banda, 0,792) y toda la sesión pasaba a contar.
- El hueco de «otra destreza» ordenaba las actividades por `puntua` y se
  quedaba con las tres primeras del YAML, que son las de contar: hasta cinco
  pasos de contar por sesión aunque el foco no fuera contar.
- El hueco de lectura elegía al azar entre `CR-2` (una actividad) y `CR-7`
  (dos): leer sílabas podía salir una sola vez y en el último paso.

**Decisión.**
- La rotación de foco solo se aplica dentro del mismo tramo (`puntua`):
  una destreza consolidada fuera de banda no roba el foco a la que está en
  banda.
- Los huecos de «otra destreza» reparten por destreza (no por actividad),
  ordenadas por `(usos en la sesión, puntua)` y eligiendo entre las tres
  primeras; contar consolidado (`DE-1`/`DE-2` con `p ≥ 0,9` y `n ≥ 6`, la
  misma regla que `/practica`) no rellena huecos mientras haya otra.
- Los tres huecos de lectura alternan sílabas y letras empezando por sílabas
  (`CR-2`, `CR-7`, `CR-2`); si el foco es leer letras (`CR-7`) las plazas de
  lectura no se convierten en refuerzo, porque son el único sitio por donde
  entra `CR-2`.
- `PLAN_VERSION` 5 → 6: los planes guardados se rehacen al abrir sesión.

**Pruebas.** `tools/test_plan.py` (nuevo): cuatro estados de dominio × 40
semillas comprueban foco estable, ≥3 pasos de sílabas en las primeras cinco
posiciones y ≤4 de contar; con la copia del estado real del 24-12 salen 5
pasos de sílabas, 0–2 de contar y 2 de suma. `validar_contenido.py`,
`test_generador.py` y QA v2 48/48 a 390×844 en verde; `probar_voz.py` 8 pasos
sin solapes ni errores.

## ADR-043 — Voz: ritmo 1.15, Piper 1.9.2 y hablante configurable (24-12-2026)

**Contexto.** El owner: «la voz suena bastante robótica, no sé si por la
velocidad». Medido: el volumen tiene `es_ES-sharvard-medium` retrenado el
26-11-2026, cuya ficha exige **Piper ≥ 1.5** y la imagen montaba 1.3.0; el
ritmo estaba en 1.35 cuando el modelo está entrenado a 1.0 (y su JSON fija
`noise_scale 0.5`, `noise_w 0.333`, que `voz.py` ya respetaba al no
sobrescribirlos); y sharvard trae dos hablantes (`M` 139 Hz, `F` 232 Hz) y la
app usaba siempre el 0 sin poder elegir. Además la huella de caché/URL solo
incluía modelo y ritmo.

**Decisión.**
- `TUTOR_VOZ_RITMO` por defecto 1.15 (1.0 natural, 1.15 frena sin arrastrar).
- `deploy/requirements.txt`: `piper-tts==1.9.2` (la versión que pide el modelo).
- `TUTOR_VOZ_HABLANTE` (`M`, `F` o id) en `voz.py`, resuelto contra
  `speaker_id_map` del modelo; vacío mantiene el hablante por defecto.
- `voz.huella_voz()` = `modelo|ritmo|hablante`: una sola fuente para la clave
  del WAV, para `?v=` de `/api/voz` (`version_voz()`) y para
  `/api/voz/estado`.
- Página temporal de escucha en producción (`/static/voz_probar/`, fuera del
  repo): 40 clips (4 frases × 10 variantes) con sharvard hombre a 1.35
  (anterior), 1.25, 1.15 y 1.00, sharvard mujer a 1.15 y 1.00, sharvard con
  más expresión, `davefx` y `carlfm` (medium nuevo) a 1.15 y 1.00, generados
  con Piper 1.9.2 y convertidos a mp3.

**Pruebas.** `tutor-test` con la imagen nueva: `/api/voz/estado` → ritmo 1.15,
`/api/voz` 200 WAV 22.050 Hz; QA v2 48/48 a 390×844; `probar_voz.py` 8 pasos
con 0 solapes, 0 errores, 0 palabras repetidas y CV 0,23. Duraciones medidas
en banco (Piper 1.9.2): sharvard M 1.15 «¿Cuántos patos hay?» 1,09 s frente a
1,24 s a 1.35. **Sin verificar:** el juicio del timbre es del oído del owner a
través de la página; si elige mujer, `carlfm` u otro ritmo, se apunta aquí y
se ajusta el valor por defecto.

## ADR-044 — Sílabas con pausas que se oyen y voz que no come el arranque (24-12-2026)

**Contexto.** El owner: «me suenan todos igual de rápido y todas se comen la
pronunciación de la primera letra sílaba». Medido sobre el WAV: la fórmula
`La eme con la a suena ma.` salía en 1,39 s **sin un solo silencio interno**
(≥40 ms): «la eme» se encadenaba como «laeme» y «con la a» como «con la».
Transcrito con `faster-whisper` (small) el banco entero de voces
(sharvard M/F, davefx y carlfm) decía «La M con la suena ma»: se comía la
vocal. Además `sharvard` arranca en 0–30 ms, sin silencio inicial (davefx y
carlfm traen ~250 ms), así que en la tablet el primer fonema queda expuesto al
arranque del audio; y los clips de escucha iban en mp3 y a ritmos 1.00/1.15/
1.25, con diferencias de duración de un 10–15 % que no se aprecian.

**Decisión.**
- **Comas que son pausas.** La fórmula pasa a
  `La <nombre>, con la, <vocal>, suena <sílaba>.` en `web/static/v2.js` y en
  `_frases_dinamicas()` (`web/app.py`). Las comas añaden pausas reales de
  ~200 ms (la frase dura ~2,25 s en vez de 1,39 s). Verificado con ASR en las
  20 combinaciones M/P/T/N × aeiou: todas dicen la vocal suelta y la sílaba.
- **Acolchado de la voz.** `web/voz.py` mete 150 ms de silencio delante y
  120 ms detrás de cada frase (`SILENCIO`), y lo incluye en `huella_voz()`: la
  clave del WAV y el `?v=` de `/api/voz` cambian, nadie oye la caché vieja.
- **Comparador legible.** La página de escucha (temporal, copiada al contenedor
  prod en `/static/voz_probar/`) lleva clips **WAV** (sin mp3), la fórmula
  corregida y acolchada, la duración escrita en cada botón y un reproductor
  por fila que encadena los ritmos de la misma voz y frase (1.00 → 1.15 →
  1.35 → 1.55 en sharvard hombre; 1.15/1.35 en mujer y davefx; 1.00/1.15 en
  carlfm), para que la diferencia de velocidad se oiga seguida.

**Pruebas.** `/api/voz` en `tutor-test`: WAV con 150 ms de silencio inicial
(primer fonema a 165 ms) y ASR «La M con la A suena más.»; las 20 fórmulas
pasan el ASR con la vocal presente (antes ninguna); QA v2 48/48 a 390×844;
`probar_voz.py` 8 pasos `VOZ OK` (0 solapes, 0 errores); desplegado en
producción (`/api/voz/estado` → ritmo 1.15, versión `8518687f`). **Sin
verificar:** la elección de voz y ritmo es del oído del owner sobre la página;
la app sigue con sharvard hombre a 1.15.
