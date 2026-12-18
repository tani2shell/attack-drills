FROM python:3.12-slim AS stage
WORKDIR /stage/app
COPY app.py /stage/app/app.py
COPY entrypoint.sh /stage/app/entrypoint.sh
RUN chmod 0755 /stage/app/entrypoint.sh
RUN mkdir -p /stage/flags && chmod 0777 /stage/flags
FROM python:3.12-slim
RUN groupadd -g 1504 keelsond && useradd -u 1504 -g 1504 -M -s /usr/sbin/nologin keelsond
COPY --from=stage /stage/app /app
COPY --from=stage /stage/flags /app/flags
USER keelsond
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
ENTRYPOINT ["/app/entrypoint.sh"]
