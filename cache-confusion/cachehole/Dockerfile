# kvgate — Go single-container review gateway (no real inference)
FROM golang:1-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280 AS build
WORKDIR /src
COPY go.mod app.go ./
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/kvgate .

FROM scratch
COPY --from=build /out/kvgate /kvgate
USER 65534:65534
EXPOSE 8080
ENTRYPOINT ["/kvgate"]
