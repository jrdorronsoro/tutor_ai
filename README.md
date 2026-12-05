# Tutor adaptativo para Educación Infantil (4 años)

Tutor de refuerzo para un niño de 4 años (segundo curso de Educación Infantil,
Comunidad de Madrid). Interactivo, con juegos, adaptativo, y con un límite duro
de tiempo de pantalla: la mitad del trabajo ocurre fuera de la tablet.

**Estado: diseño.** No hay despliegue ni código de aplicación todavía.

## Documentos

| Documento | Qué contiene |
|---|---|
| [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) | Registro de decisiones (ADR 001–014) y visión de la arquitectura |
| [`docs/CURRICULO.md`](docs/CURRICULO.md) | Marco legal, bloques de habilidad y catálogo de actividades |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Fases con criterio de cierre verificable |
| [`docs/ABIERTAS.md`](docs/ABIERTAS.md) | Preguntas pendientes con propuesta para confirmar |
| [`curriculum/`](curriculum/) | Banco de contenido: esquema, 20 habilidades, 8 actividades y 8 misiones |
| [`assets/img/manifest.yaml`](assets/img/manifest.yaml) | Imágenes necesarias, con texto hablado y licencia |

## Regla de registro

Toda decisión de arquitectura vive en `docs/ARQUITECTURA.md`, no en el chat ni en
la memoria del asistente. La numeración es correlativa y no se reescribe: una
decisión superada se marca como tal y se añade una nueva que la sustituye.

## Validar el contenido

```bash
python3 tools/validar_contenido.py
```

Comprueba instrucciones de más de 8 palabras, negaciones en la ayuda, imágenes
que no están en el manifiesto, misiones huérfanas, temas repetidos seguidos y
actividades sin errores previstos. Si falla, no se construye.

## Principios

1. **Refuerza, no sustituye.** Es un complemento de la escuela y de la familia.
2. **Poco tiempo de pantalla.** Presupuesto diario cerrado y cierre amable.
3. **La mitad, en el mundo real.** Cada sesión termina con una misión física.
4. **Nada de leer para jugar.** El niño de 4 años no lee: voz, imagen y gesto.
5. **Sin enganche.** Ni recompensas variables, ni rachas, ni «un nivel más».
6. **Datos mínimos.** Alias, sin voz grabada, todo en el servidor de casa.

## Desplegar

```bash
./deploy/instalar_voz.sh    # una vez: voz castellana en el volumen tutor-voz
./deploy/run.sh             # construye y levanta en 127.0.0.1:8032
sudo bash deploy/publicar.sh   # nginx + TLS en tutor.jrdorronsoro.com
```

Contraseña y PIN: `/home/hermes/servicios/tutor_ai/tutor.env` (0600),
fuera del directorio del asistente a propósito.

El servicio no ejecuta Hermes: es un contenedor propio (`tutor-ai`) con su
imagen, su volumen de datos (`tutor-datos`) y el de voz (`tutor-voz`).
