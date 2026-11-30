FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd -m -u 1000 appuser
WORKDIR /app
COPY app.py /app/app.py
RUN mkdir -p /srv/assets /etc/keeper && chown -R appuser:appuser /srv /etc/keeper
USER appuser
CMD ["python3", "/app/app.py"]
