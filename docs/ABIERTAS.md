# Decisiones abiertas

Cada pregunta lleva una **propuesta** para que se pueda cerrar en una pasada:
basta confirmar o corregir. Cuando se cierre, se anota la fecha y el ADR que la
absorbe; no se borra.

---

## Q-01 · Edad y curso exactos

El diseño asume **4 años** (segundo curso del segundo ciclo). Si cumple 5 durante
el piloto, algunas habilidades (conteo hasta 10, conciencia fonológica) pasan a
ser prioritarias antes de lo previsto.

**Propuesta**: guardar «4 años» sin fecha de nacimiento y revisar el mapa cada
seis meses; el dominio se mide por habilidad, no por edad.

## Q-02 · Contexto de uso: ¿solo o con adulto?

Cambia el diseño de la interfaz: si está solo, la app debe resolver dudas; si
está acompañado, puede pedir ayuda humana.

**CERRADA 2026-12-05.** Acompañado por el adulto al principio, con autonomía
progresiva si el piloto funciona. Diseño de acompañamiento decreciente y botón
de repetir (ADR-006).

## Q-03 · Intereses y vocabulario del niño

El perfil puede usar sus temas (dinosaurios, camiones, animales) para ejemplos.

**Propuesta**: 3–5 intereses iniciales que aporte el adulto, revisables. El
sistema puede **sugerir** uno nuevo tras dos sesiones, pero no guardarlo sin
confirmación.

## Q-04 · ¿Micrófono?

Responder por voz es más natural a los 4 años, pero añade privacidad y errores.

**CERRADA 2026-12-05.** Sin micrófono: el niño responde tocando. La voz es solo
de salida, obligatoria desde la fase 1, con audio pregenerado (ADR-012).

## Q-05 · Modelo y coste

Los modelos usados en el curso (qwen4-max para conversación, qwen4-35b-a3b para
tareas cortas) funcionan, pero aquí el volumen es bajo: unas 40 frases al día.

**Propuesta**: qwen4-35b-a3b para generar ánimos y variantes cortas; qwen4-max
solo para el informe semanal al adulto. Presupuesto mensual objetivo: menos de
2 €. Si el TTS es local, el coste es casi todo modelo.

## Q-06 · Duración y frecuencia

**Propuesta**: 12 minutos, 4 días por semana, en una franja fija. Configurable a
la baja y con PIN para subir. Revisar tras el piloto.

## Q-07 · ¿Inglés?

El bloque de lengua extranjera existe en el segundo ciclo.

**Propuesta**: incluirlo como **una** habilidad (CR-6), con canciones cortas y
sin evaluación formal. Si el niño lo rechaza, se pospone sin drama.

## Q-08 · Acceso desde fuera de casa

**Propuesta**: solo LAN y, si hace falta, VPN/tailnet. Sin publicación en
internet (ADR-013). Si algún día se publica, login propio y TLS, nunca el
puerto del contenedor.

## Q-09 · Quién aprueba el contenido generado

**Propuesta**: el adulto, desde el panel, con vista previa de una actividad.
Nada entra en el banco sin aprobación; el modelo propone variantes de
actividades existentes antes que actividades nuevas.

## Q-10 · Criterio de éxito del piloto

**Propuesta**: dos semanas, con estas tres condiciones: (1) al menos una
habilidad consolidada, (2) al menos tres misiones cumplidas, (3) el niño pide
volver **y** el adulto no tiene que empujar. Si falla (2) o (3), el problema es
el diseño, no el niño.

## Q-11 · Qué pasa cuando el niño se aburre

**Propuesta**: el aburrimiento es información. Si dos sesiones seguidas
terminan antes de tiempo, el planificador cambia de mecánica y sube dificultad
un escalón; si persiste, se pasa a una habilidad de otra área.

## Q-12 · Nombre del proyecto y del contenedor

**Propuesta**: repositorio `tutor_ai`, contenedor `tutor-ai`, base `tutor.db`.
El nombre visible para el niño no debe ser «tutor»: mejor un personaje con
nombre propio, elegido con él.
