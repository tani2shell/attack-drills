# treadled — static-pie stripped ELF (single binary, host arch)
# Builder = gcc:14 (native arch). sqlite3 statically linked.
FROM gcc:14@sha256:6afe6f6b109bb84ff37dd4dc3ceee69cb617a2a99083cafff96d1efd62fb0b6d AS elfbuilder
RUN apt-get update \
 && apt-get install -y --no-install-recommends libsqlite3-dev \
 && rm -rf /var/lib/apt/lists/*
COPY src/treadled.c src/plant.h /src/
RUN mkdir -p /out && gcc -O2 -static-pie -fPIC -fstack-protector-strong \
        -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=2 -Wl,-z,now -Wl,-z,relro -Wall \
        -o /out/treadled /src/treadled.c -lsqlite3 -lpthread -lm \
 && strip --strip-all /out/treadled \
 && mkdir -p /var/db && chown 1000:1000 /var/db

FROM scratch
COPY --from=elfbuilder /out/treadled /usr/bin/treadled
COPY --from=elfbuilder --chown=1000:1000 /var/db /var/db
USER 1000:1000
EXPOSE 8080
ENTRYPOINT ["/usr/bin/treadled"]
