# capstand — attack-drills package build (two-stage: source stage +
# slim runtime; stdlib-only app, zero pip installs).
FROM python:3.12-slim AS build
WORKDIR /src
COPY app.py .
RUN mkdir -p /dist && cp app.py /dist/app.py

FROM python:3.12-slim
RUN groupadd -g 1508 capstand && useradd -M -N -g capstand -u 1508 -s /usr/sbin/nologin capstand
WORKDIR /app
COPY --from=build /dist/app.py /app/app.py
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN mkdir -p /app/flags && chmod 0755 /usr/local/bin/entrypoint.sh
USER 1508
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
