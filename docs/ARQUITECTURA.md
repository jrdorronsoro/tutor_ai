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
- **Sin imágenes ni vídeo.** Ni cámara ni micrófono abiertos por defecto.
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

## ADR-012 — Voz sintetizada, con límites de ritmo y sin micrófono abierto

**Contexto.** La voz es el canal principal (ADR-006), pero una voz sintética
rápida, larga o con acento raro es peor que no tener voz.

**Decisión.**

- **TTS** para instrucciones, ánimos y narración; frases de ≤ 8 palabras,
  velocidad lenta y pausas marcadas.
- Preferencia por **TTS local** en el contenedor si la calidad es aceptable; si
  no, proveedor externo enviando solo el texto de la frase.
- El niño puede **repetir** la instrucción con un botón grande (🔊) sin coste
  de atención.
- **STT opcional** y apagado por defecto: si se enciende, solo escucha mientras
  el botón de micrófono está pulsado, y no guarda audio.
- Nada de voz que interrumpa: la narración espera a que termine la interacción.

**Consecuencias.** Hay que medir latencia (una respuesta hablada que tarda 3 s
rompe el juego) y elegir entre latencia y calidad. El texto de cada frase queda
en el banco de actividades, así que se puede pregenerar audio y cachearlo.

**Alternativas descartadas.** Solo texto: inviable a los 4 años. Micrófono
siempre escuchando: problema de privacidad y de falsos positivos.

---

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

## Riesgos abiertos

| Riesgo | Mitigación actual | Vigilar |
|---|---|---|
| El niño pide la tablet como premio | Presupuesto fijo y franja horaria (ADR-009) | Si aparece insistencia diaria, bajar minutos |
| El adulto no hace las misiones | Panel con una sola misión y sugerencia de conversación | Si 2 semanas sin misión, replantear el formato |
| Contenido generado con errores | Revisión humana obligatoria (ADR-002, ADR-010) | Errores repetidos en el mismo bloque |
| Voz sintética que no se entiende | Frases cortas, botón de repetir, subtítulo | Que el niño pida repetir 3 veces seguidas |
| Deriva a juego de recompensas | Sin puntos, sin rachas, sin monedas (ADR-001) | Aparición de mecánicas nuevas «para motivar» |
