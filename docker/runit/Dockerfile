FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 runit procps \
    && rm -rf /etc/service/* \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY app/ /app/
COPY docker/runit/services/ /etc/service/
COPY docker/runit/entrypoint.sh /usr/local/bin/runit-entrypoint

RUN chmod +x /usr/local/bin/runit-entrypoint \
    && chmod +x /app/process.py /app/bin/*.py \
    && chmod +x /etc/service/*/run

EXPOSE 8080
STOPSIGNAL SIGTERM

CMD ["/usr/local/bin/runit-entrypoint"]
