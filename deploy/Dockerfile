FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY deploy/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY web ./web
COPY curriculum ./curriculum

ENV TUTOR_BD=/data/tutor.db
# Sin fijar el modelo: `web/voz.py` prefiere sharvard y cae a davefx según lo que
# haya en el volumen `tutor-voz`. Fijarlo aquí fue lo que dejó a producción con la
# voz vieja aun estando la nueva instalada.
ENV TUTOR_VOZ_CACHE=/data/voz
EXPOSE 8000

CMD ["uvicorn", "web.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
