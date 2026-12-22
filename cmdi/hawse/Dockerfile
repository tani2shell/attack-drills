FROM python:3.12-slim
# Offline single-container drill: stdlib-only, zero pip, zero external deps
RUN groupadd -g 1510 hawsed \
 && useradd -u 1510 -g 1510 -m -s /usr/sbin/nologin hawsed \
 && mkdir -p /app /var/lib/hawse/ledger /opt/wharf/toolbox
COPY app.py /app/app.py
COPY entrypoint.sh /app/entrypoint.sh
# office.hash is a sha256 digest of the station word, not a flag value —
# baking it in leaks nothing (the digest IS the puzzle piece)
COPY bake/office.hash /var/lib/hawse/office.hash
RUN chmod 0755 /app/app.py /app/entrypoint.sh \
 && chmod 0644 /var/lib/hawse/office.hash \
 && chown -R hawsed:hawsed /app
USER hawsed
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 --start-period=5s \
  CMD python3 -c 'import urllib.request;urllib.request.urlopen("http://127.0.0.1:8080/status",timeout=2)'
ENTRYPOINT ["/app/entrypoint.sh"]
