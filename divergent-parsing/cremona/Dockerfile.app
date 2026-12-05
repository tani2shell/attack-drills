FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY app.py .
COPY docs/ /srv/docs/
RUN mkdir -p /srv/docs && chown -R 65534:65534 /app /srv
USER 65534
EXPOSE 8080
CMD ["python3", "app.py"]
