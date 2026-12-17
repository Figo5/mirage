FROM mitmproxy/mitmproxy:12.3.2

LABEL org.opencontainers.image.source="https://github.com/Figo5/mirage" \
      org.opencontainers.image.description="Deception reverse-proxy that detects and derails autonomous AI web agents" \
      org.opencontainers.image.licenses="MIT"

USER root
RUN mkdir -p /data && chown mitmproxy:mitmproxy /data

WORKDIR /app
COPY mirage/ /app/mirage/
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/mirage-entrypoint

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    MIRAGE_STATE_DIR=/data \
    MIRAGE_CONFIG=/config/mirage.toml

USER mitmproxy
EXPOSE 8080 8090
ENTRYPOINT ["/usr/local/bin/mirage-entrypoint"]
