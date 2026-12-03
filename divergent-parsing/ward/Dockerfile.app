FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
# pure-stdlib drill, no pip step (offline-buildable)
RUN useradd -m -u 1000 appuser
COPY app.py /opt/app/app.py
EXPOSE 8080
USER appuser
CMD ["python3", "/opt/app/app.py"]
