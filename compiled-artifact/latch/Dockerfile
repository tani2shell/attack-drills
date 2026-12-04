FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
# pure-stdlib drill, no pip step (offline-build surface)
# tokens.json carries hashed constants only; the proof flag is never in-image
COPY app.py tokens.json latch.wasm /opt/app/
RUN useradd -m -u 1000 appuser
USER appuser
EXPOSE 8080
CMD ["python3", "/opt/app/app.py"]
