# Hoja de ruta

Cada fase termina en algo que se puede **ver funcionando**, no en «código
escrito». Nada se despliega hasta la fase 3, y la fase 0 es este diseño.

## Fase 0 — Diseño (actual)

**Entregable**: ADR 001–014, mapa de habilidades, catálogo de mecánicas y
preguntas abiertas con propuesta.

**Cierre**: el adulto revisa el mapa de habilidades y responde a las preguntas
de `ABIERTAS.md`. Sin esa revisión, no se escribe código: el riesgo de construir
el tutor equivocado es mayor que el de esperar una semana.

## Fase 1 — Sesión mínima con voz  ·  **en pruebas**

Publicada en `tutor.jrdorronsoro.com` bajo contraseña para revisar el plano visual
y la experiencia. Voz del navegador como desviación declarada (ADR-017).

Objetivo: que una sesión completa funcione de principio a fin, fea pero con voz:
el niño no lee y sin audio no hay instrucción (ADR-012).

- Contenedor con FastAPI + SQLite y un único perfil de niño.
- Banco de **8 actividades** en YAML: conteo 1–5, formas, patrones, «el que
  sobra», repartidas entre los cinco temas (ADR-016).
- **Audio pregrabado en el servidor** (Piper es_ES, ADR-018) y botón 🔊 de repetir.
- **Imágenes reales** empaquetadas con manifiesto (ADR-015).
- Dos mecánicas: *contar y tocar* y *arrastrar a la caja*.
- Registro de intentos y cálculo de dominio por habilidad (ADR-004).
- Cierre con **tarjeta de misión** en pantalla, sin panel del adulto todavía.

**Cierre verificable**: tres sesiones seguidas con el niño, sin que el adulto
tenga que leerle nada, y las evidencias guardadas con la habilidad correcta.

## Fase 2 — Adaptación, variantes y ayuda escalonada

- Compositor de variantes con esquema, validador en ejecución y fallback al banco
  (ADR-019), con precarga y caché.
- Escalera de ayuda de tres peldaños (ADR-020) con evidencia por peldaño.
- Panel: propuestas generadas con aprobar/descartar y promoción a `curriculum/`.
- Antirrepetición: ni la misma plantilla ni la misma variante dos veces seguidas.

### Fase 2b — Memoria · HECHA

- Planificador 70/20/10 con escalones (ADR-022): 6 pasos, plan guardado y
  semilla; mantenimiento y exploración con vuelta al refuerzo si no hay candidata.
- Perfil de intereses curado por el adulto, con decaimiento por uso.
- Panel del adulto: qué se practicó, qué cuesta, misión pendiente, aprobar
  contenido y marcar gustos.
- Presupuesto con corte en servidor, cierre amable y prórroga de cinco minutos
  con PIN (ADR-009).

**Cierre verificable**: tras dos semanas, el sistema cambia de habilidad sin
intervención y el adulto entiende el informe en menos de un minuto.

## Fase 3 — Voz y juego

- TTS con frases ≤ 8 palabras, botón de repetir y subtítulo para el adulto.
- Resto de mecánicas (memory, ordenar, patrón, ¿dónde está?) hasta 8.
- Catálogo de misiones por habilidad y contexto.

**Cierre verificable**: el niño completa una actividad nueva **sin que nadie le
lea nada** y repite la instrucción con el botón cuando no la entiende.

## Fase 4 — Piloto de dos semanas

- Uso real: 4 sesiones por semana, 12 minutos.
- Medición: misiones cumplidas, habilidades que pasan a «practicando», veces que
  pide repetir, y una pregunta abierta al adulto cada semana.
- Ajuste del reparto 70/20/10 y del catálogo.

**Cierre verificable**: informe de dos semanas con al menos una habilidad
consolidada y al menos tres misiones hechas. Si no se cumple, se revisa el
diseño, no se añaden funciones.

## Fase 5 — Fuera de alcance por ahora

Inglés con voz nativa, cuentos interactivos, generación de actividades en
caliente sin revisión, segundo niño, app móvil. Todo eso se decide **después**
del piloto, y solo si el piloto demuestra transferencia al mundo real.
