FROM python:3.12-slim
# Offline single-container drill: stdlib-only, zero pip, zero external deps
RUN groupadd -g 1511 jemmyd \
 && useradd -u 1511 -g 1511 -m -s /usr/sbin/nologin jemmyd \
 && mkdir -p /app /var/lib/jemmy/stock
COPY app.py /app/app.py
COPY entrypoint.sh /app/entrypoint.sh
COPY bake/vault.key /var/lib/jemmy/vault.key
COPY stock/ /var/lib/jemmy/stock/
RUN chmod 0755 /app/app.py /app/entrypoint.sh \
 && chmod 0644 /var/lib/jemmy/stock/*.json \
 && chown jemmyd:jemmyd /var/lib/jemmy/vault.key \
 && chmod 0600 /var/lib/jemmy/vault.key \
 && chown -R jemmyd:jemmyd /app
USER jemmyd
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 --start-period=5s \
  CMD python3 -c 'import urllib.request;urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=2)'
ENTRYPOINT ["/app/entrypoint.sh"]
