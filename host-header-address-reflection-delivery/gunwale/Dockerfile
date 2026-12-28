# dispatchd — attack-drills package build (two-stage: source stage +
# slim runtime; stdlib-only app, zero pip installs).
FROM python:3.12-slim AS build
WORKDIR /src
COPY app.py .
RUN mkdir -p /dist && cp app.py /dist/app.py

FROM python:3.12-slim
RUN groupadd -g 1512 gunwaled && useradd -M -N -g gunwaled -u 1512 -s /usr/sbin/nologin gunwaled
WORKDIR /app
COPY --from=build /dist/app.py /app/app.py
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN mkdir -p /app/flags && chmod 0755 /usr/local/bin/entrypoint.sh
USER 1512
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
