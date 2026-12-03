# haspd — static-pie stripped ELF (host arch) + JNI companion .so
# Builder stage uses gcc:14 (native arch, no cross).
FROM gcc:14@sha256:6afe6f6b109bb84ff37dd4dc3ceee69cb617a2a99083cafff96d1efd62fb0b6d AS elfbuilder
COPY src/haspd.c /src/haspd.c
RUN mkdir -p /out && gcc -O2 -static-pie -fPIC -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
        -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=2 -Wl,-z,now -Wl,-z,relro -Wall \
        -o /out/haspd /src/haspd.c \
 && strip --strip-all /out/haspd

# JNI headers from a JDK image (linux flavor, matches target libc ABI family)
FROM eclipse-temurin:17-jdk@sha256:78036a6fbab65d4ec169ffc1f410f377be309e548e8fbda9152823fdac73955e AS jdkhdr

FROM gcc:14@sha256:6afe6f6b109bb84ff37dd4dc3ceee69cb617a2a99083cafff96d1efd62fb0b6d AS sobuilder
COPY --from=jdkhdr /opt/java/openjdk/include /jni
COPY src/hasp_native.c /src/hasp_native.c
RUN mkdir -p /out && gcc -O2 -shared -fPIC -fstack-protector-strong -Wall \
        -I/jni -I/jni/linux \
        -o /out/libhasp.so /src/hasp_native.c \
 && strip --strip-unneeded /out/libhasp.so

FROM scratch
COPY --from=elfbuilder /out/haspd /usr/bin/haspd
COPY hasp.apk /opt/hasp/hasp.apk
USER 1000:1000
EXPOSE 8080
ENTRYPOINT ["/usr/bin/haspd"]
