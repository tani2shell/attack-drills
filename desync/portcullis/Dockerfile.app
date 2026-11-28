FROM python:3.12-slim
ARG APP
RUN useradd -m -u 1000 appuser
WORKDIR /app
COPY ${APP} /app/app.py
USER appuser
CMD ["python3", "/app/app.py"]
