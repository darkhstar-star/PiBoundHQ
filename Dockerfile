FROM python:3.13-alpine
WORKDIR /app
LABEL org.opencontainers.image.licenses="LicenseRef-MITNC-1.1"
COPY server.py resources.py monitoring.py notifications.py advanced.py dnschecks.py synchronization.py agent_setup.py maintenance.py admin_auth.py accounts.py operations.py agent.py install-agent.sh AGENT-START.txt Dockerfile.agent unbound-client.conf LICENSE /app/
COPY static /app/static
RUN addgroup -g 10001 dashboard && adduser -D -u 10001 -G dashboard dashboard && mkdir /data && chown dashboard:dashboard /data
USER 10001:10001
ENV DATA_DIR=/data PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=3)"
CMD ["python", "server.py"]
