# SaqrFlow in a container: data in the /data volume, no secret in the image, no dependency to install.
FROM python:3.13-slim

# git to fetch repositories, ssh for remote agents; nothing else. Published Debian security fixes are applied at each build.
RUN apt-get update \
 && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends git openssh-client \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 saqrflow \
 && mkdir /data && chown saqrflow /data

WORKDIR /app
COPY saqrflow/ saqrflow/
COPY tableau/ tableau/

# Listens on every interface of the container; the published port decides who can reach it (see compose.yaml).
ENV SAQRFLOW_DONNEES=/data \
    SAQRFLOW_SERVEUR_ECOUTE=0.0.0.0 \
    SAQRFLOW_INTEGRATIONS_GITHUB=no \
    SAQRFLOW_INTEGRATIONS_DOCKER=no \
    PYTHONUNBUFFERED=1

USER saqrflow
VOLUME /data
EXPOSE 8790
HEALTHCHECK --interval=10s --timeout=5s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/api/sf/session', timeout=4)"]
CMD ["python", "-m", "saqrflow"]
