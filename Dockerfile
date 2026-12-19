FROM python:3.14-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CFR_JAR=/app/.tools/cfr-0.152.jar

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-21-jre-headless bash curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY . .

RUN bash scripts/install_cfr.sh \
    && python -m compileall -q .

EXPOSE 10000

CMD ["python", "server.py"]
