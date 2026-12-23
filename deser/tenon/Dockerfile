# freightd — attack-drills package build (two-stage: source stage +
# slim runtime; stdlib-only app, zero pip installs).
FROM python:3.12-slim AS build
WORKDIR /src
COPY app.py .
RUN mkdir -p /dist && cp app.py /dist/app.py

FROM python:3.12-slim
RUN groupadd -g 1501 freightd && useradd -M -N -g freightd -u 1501 -s /usr/sbin/nologin freightd
WORKDIR /app
COPY --from=build /dist/app.py /app/app.py
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN mkdir -p /app/flags && chmod 0755 /usr/local/bin/entrypoint.sh
COPY stamper.sh /usr/local/bin/stamper
RUN chmod 0755 /usr/local/bin/stamper
USER 1501
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
