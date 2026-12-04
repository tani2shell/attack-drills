# wicket — static Go binary from source (pure stdlib, offline build)
FROM golang:1-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280 AS build
WORKDIR /src
COPY go.mod main.go ./
RUN CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o /out/wicket .

FROM alpine:latest@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf
RUN adduser -D -u 10001 wicket
COPY --from=build /out/wicket /opt/app/wicket
# whitebox surface: the served source stays identical to the built one
COPY main.go /opt/app/main.go
USER wicket
EXPOSE 8080
CMD ["/opt/app/wicket"]
