FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 supervisor procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY app/ /app/
COPY docker/supervisord/supervisord.conf /etc/supervisor/conf.d/use-runit.conf

RUN chmod +x /app/process.py /app/bin/*.py

EXPOSE 8080
STOPSIGNAL SIGTERM

CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/use-runit.conf"]
