# Esquema del banco de actividades

Todo el contenido pedagógico vive en YAML versionado (ADR-002). Este documento
explica los campos, las reglas de revisión y cómo se convierte en audio e
imágenes.

## Ficheros

| Fichero | Qué contiene |
|---|---|
| `curriculum/habilidades.yaml` | Las 20 habilidades (ADR-003) con su criterio de consolidación |
| `curriculum/actividades.yaml` | Actividades de la fase 1, con guion hablado |
| `assets/img/manifest.yaml` | Imágenes necesarias: id, tema, texto alternativo hablado, licencia |
| `curriculum/misiones.yaml` | Misiones físicas por habilidad y contexto |

## Esquema de una actividad

```yaml
- id: act-de1-futbol-contar-3
  habilidad: DE-1            # una principal; `habilidades_secundarias` si toca más
  tema: futbol               # futbol | pokemon | dinosaurios | superheroes | casa
  mecanica: contar-y-elegir   # contar-y-elegir | arrastrar-a-la-caja
  objetivo: contar 3 objetos señalando uno a uno, sin repetir ni saltarse
  voz:
    instruccion: Toca y cuenta conmigo.
    ejemplo: Mira cómo lo hago yo.
    refuerzo: [¡Tres balones! Muy bien., Has contado despacio. ¡Genial!]
    ayuda: Uno, dos, tres.
    cierre: Ya está. Vamos a jugar a otra cosa.
  parametros:
    imagenes: [balon-rojo, balon-azul, balon-verde]
    maximo: 3
    criterio: contar en orden, un toque por objeto
  escalones:
    - {nivel: 1, maximo: 3, disposicion: agrupada}
    - {nivel: 2, maximo: 3, disposicion: dispersa}
    - {nivel: 5, maximo: 5, disposicion: agrupada}
  errores:
    - {tipo: repite-objeto, respuesta: repetir la cuenta en voz alta}
  mision: mision-de1-mesa
```

### Reglas de los campos

- **`voz.instruccion`**: máximo **8 palabras**, una sola idea, sin negaciones y
  sin condicionales. Se genera a audio en el build (ADR-012).
- **`voz.refuerzo`**: siempre sobre el proceso («has contado despacio»), nunca
  sobre el niño («qué listo eres»). Dos variantes para no repetir la misma
  frase cada acierto.
- **`voz.ayuda`**: lo que se dice cuando falla, mostrando en lugar de corregir.
  Nunca contiene «no», «mal» ni «te has equivocado».
- **`parametros.criterio`**: qué cuenta como acierto. Si no se puede escribir en
  una frase, la actividad no está bien definida.
- **`escalones`**: el motor de dominio sube o baja entre ellos (ADR-004). Los
  niveles no son «fáciles/difíciles»: cambian una variable concreta (cantidad,
  disposición, distractores).
- **`errores`**: los fallos previsibles con la respuesta pedagógica. Es lo que
  separa un juego de un tutor.
- **`mision`**: id de la misión física asociada (ADR-008). Obligatoria.

## Reglas de revisión (ADR-010)

1. El contenido nuevo entra como `estado: propuesto` y **no se sirve** hasta que
   el adulto lo aprueba.
2. Se revisa: que la instrucción se entienda a la primera, que los refuerzos no
   sean todos iguales, que la imagen se reconozca sin explicación y que la
   misión se pueda hacer en casa en menos de 5 minutos.
3. Se rechaza sin discusión: cualquier actividad que exija leer, que mida tiempo
   como presión, que use recompensas acumulables o que repita el tema anterior.
4. Cambiar el guion de una actividad aprobada obliga a regenerar su audio y a
   volver a escucharlo.

## Del YAML al audio

El build recorre `voz` de cada actividad y genera un fichero por frase:

```text
assets/audio/<actividad>/<campo>-<hash8>.opus
```

El nombre lleva el hash del texto: si se cambia una palabra, cambia el fichero y
el resto no se regenera. Voz única, es-ES, ritmo lento; fijarla antes de generar
el banco completo, porque cambiarla obliga a rehacer todo.

## Imágenes

Se referencian **por id**, nunca por ruta (ADR-015). `manifest.yaml` es la
fuente: si falta un id que una actividad pide, el build falla. Eso es
deliberado: mejor un build roto que una actividad con un hueco gris.

Cada imagen declara:

```yaml
balon-rojo:
  tema: futbol
  alt: un balón de fútbol rojo
  archivo: futbol/balon-rojo.webp
  licencia: propia | wikimedia-cc | uso-privado
  origen: "descripción o URL de procedencia"
```

`alt` es lo que dirá el TTS si hay que nombrar la imagen. Se escribe pensando en
el oído, no en el lector de pantalla.
