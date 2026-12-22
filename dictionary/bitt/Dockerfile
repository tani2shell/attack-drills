FROM python:3.12-slim
# Offline single-container drill: stdlib-only, zero pip, zero external deps
RUN useradd -r -u 10055 bitt
WORKDIR /opt/bitt
COPY app.py wordlist.json /opt/bitt/
RUN mkdir -p /var/lib/bitt && chown -R bitt /var/lib/bitt
USER bitt
EXPOSE 8080
CMD ["python3", "/opt/bitt/app.py"]
