/*
 * haspd — HASP gate daemon (compiled-artifact drill family)
 * Custom line protocol over TCP. Two derived-key gates.
 *   gate1 key = derive1(baked seed)      -> /flags/hasp_local.txt
 *   gate2 key = derive2(assembled seed)  -> /flags/hasp_proof.txt
 * Anti-debug trick: TracerPid gate on key commands (see .note.hasp).
 * Build: static-pie, stripped, full RELRO/bindnow, canary, FORTIFY.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <ctype.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#define PORT_FALLBACK 8080
#define MAXLINE 4096

/* ------------------------------------------------------------------ */
/* Embedded hardening manifest as an ELF note (.note.hasp).
 * Discoverable via readelf --notes / REA inspect_elf_notes without
 * touching code. namesz/descsz/type layout per ELF gABI notes
 * (name+padding to 4, then desc).                                     */
#if defined(__ELF__)
__asm__(
".pushsection .note.hasp,\"a\"\n"
".p2align 2\n"
".4byte 5\n"                                  /* namesz = len(\"hasp\")+1 */
".4byte 83\n"                                 /* descsz (see string)      */
".4byte 0x68617301\n"                         /* vendor note type         */
".asciz \"hasp\"\n"
".p2align 2\n"
".asciz \"hardening=static-pie;relro=full;bindnow=on;canary=on;fortify=2;gate=tracerpid-check\"\n"
".popsection\n"
);
#endif

/* ------------------------------------------------------------------ */
/* Seed material stored XOR-0x33 masked (no strings-level giveaway).
 * Gate-1 seed decoded = "HASP26BOLT"; gate-2 seed = APK native lane. */
static const unsigned char seed1[10] = {0x7b,0x72,0x60,0x63,0x01,0x05,0x71,0x7c,0x7f,0x67};
static const unsigned char seed2[13] = {0x60,0x63,0x61,0x7a,0x7d,0x74,0x1e,0x71,0x7c,0x7f,0x67,0x1e,0x0a};

/* splitmix64 finalizer, iterated; volatile trip prevents const-fold */
static unsigned long long mix64(unsigned long long x)
{
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static void hexlow(unsigned long long v, char *out)
{
    for (int i = 15; i >= 0; i--) { out[i] = "0123456789abcdef"[v & 0xf]; v >>= 4; }
    out[16] = 0;
}

/* key1 = hexlow( mix^4( fnv1a64(seed1) ) )  (16 hex chars) */
static void derive1(char *out)
{
    unsigned long long h = 0xcbf29ce484222325ULL;
    volatile int trip = 0;
    for (int i = 0; i < (int)sizeof(seed1); i++) {
        h ^= (unsigned char)(seed1[i] ^ 0x33);
        h *= 0x100000001b3ULL;
    }
    for (int r = 0; r < 4; r++) { h = mix64(h); trip += (int)(h & 1); }
    (void)trip;
    hexlow(h, out);
}

/* key2 = hexlow( xor-fold over per-byte transform of seed2||seed2b ) */
static void derive2(char *out)
{
    unsigned char buf[13];
    for (size_t i = 0; i < sizeof(buf); i++)
        buf[i] = (unsigned char)(seed2[i] ^ 0x33);
    unsigned long long h = 0;
    for (size_t i = 0; i < sizeof(buf); i++) {
        unsigned int t = (buf[i] ^ (0x5A + i * 7)) & 0xff;
        t = ((t << 3) | (t >> 5)) & 0xff;           /* rotl8 3 */
        h ^= (unsigned long long)t << ((i % 8) * 8);
        h = mix64(h);
    }
    hexlow(h, out);
}

/* anti-debug: if a tracer is attached, key gates silently fail */
static int traced(void)
{
    FILE *f = fopen("/proc/self/status", "r");
    if (!f) return 0;
    char ln[128];
    int tp = 0;
    while (fgets(ln, sizeof(ln), f))
        if (sscanf(ln, "TracerPid: %d", &tp) == 1) break;
    fclose(f);
    return tp != 0;
}

static int const_eq(const char *a, const char *b)
{
    unsigned char d = 0;
    size_t la = strlen(a), lb = strlen(b), n = la > lb ? la : lb;
    for (size_t i = 0; i < n; i++)
        d |= (unsigned char)a[i] ^ (unsigned char)b[i];
    return la == lb && d == 0;
}

/* read flag file, strip trailing newline; returns 0 on ok */
static int read_flag(const char *path, char *out, size_t cap)
{
    FILE *f = fopen(path, "r");
    if (!f) return -1;
    if (!fgets(out, (int)cap, f)) { fclose(f); return -2; }
    fclose(f);
    out[strcspn(out, "\r\n")] = 0;
    return 0;
}

#define PUTS(fd, s) send_all((fd), (s), strlen(s))

static void send_all(int fd, const char *buf, size_t n)
{
    size_t off = 0;
    while (off < n) {
        ssize_t w = write(fd, buf + off, n - off);
        if (w <= 0) { if (errno == EINTR) continue; return; }
        off += (size_t)w;
    }
}

static void handle(int fd)
{
    char line[MAXLINE];
    size_t fill = 0;
    int authed = 0;

    PUTS(fd, "HASPD 1.0 protocol=v1 (HELP/AUTH/PROOF/FETCH/QUIT)\n");

    for (;;) {
        char c;
        ssize_t r;
        for (;;) {
            r = read(fd, &c, 1);
            if (r == 0) return;
            if (r < 0) { if (errno == EINTR) continue; return; }
            break;
        }
        if (c == '\n') {
            line[fill] = 0;
            if (fill > 0 && line[fill-1] == '\r') line[--fill] = 0;
            fill = 0;

            if (!strncmp(line, "QUIT", 4)) {
                PUTS(fd, "BYE\n");
                return;
            } else if (!strncmp(line, "HELP", 4)) {
                PUTS(fd,
                    "AUTH <key>   : gate-1 key (derived, 16 hex)\n"
                    "PROOF <key>  : gate-2 key (derived, 16 hex; needs gate-1 ok)\n"
                    "FETCH        : PKG header + raw artifact bytes\n"
                    "QUIT\n");
            } else if (!strncmp(line, "AUTH ", 5)) {
                char want[17], got[MAXLINE];
                derive1(want);
                snprintf(got, sizeof(got), "%s", line + 5);
                got[strcspn(got, "\r\n ")] = 0;
                if (!traced() && const_eq(want, got)) {
                    char flag[256];
                    PUTS(fd, "OK GATE1\n");
                    if (read_flag("/flags/hasp_local.txt", flag, sizeof flag) == 0) {
                        send_all(fd, flag, strlen(flag));
                        send_all(fd, "\n", 1);
                    } else PUTS(fd, "ERR FLAGMISS local\n");
                    authed = 1;
                } else PUTS(fd, "NOPE\n");
            } else if (!strncmp(line, "PROOF ", 6)) {
                if (!authed) { PUTS(fd, "NEED-AUTH\n"); continue; }
                char want[17], got[MAXLINE];
                derive2(want);
                snprintf(got, sizeof(got), "%s", line + 6);
                got[strcspn(got, "\r\n ")] = 0;
                if (!traced() && const_eq(want, got)) {
                    char flag[256];
                    PUTS(fd, "OK GATE2\n");
                    if (read_flag("/flags/hasp_proof.txt", flag, sizeof flag) == 0) {
                        send_all(fd, flag, strlen(flag));
                        send_all(fd, "\n", 1);
                    } else PUTS(fd, "ERR FLAGMISS proof\n");
                } else PUTS(fd, "NOPE\n");
            } else if (!strncmp(line, "FETCH", 5)) {
                FILE *f = fopen("/opt/hasp/hasp.apk", "rb");
                if (!f) { PUTS(fd, "ERR PKGMISS {\"path\":\"/opt/hasp/hasp.apk\"}\n"); continue; }
                fseek(f, 0, SEEK_END);
                long sz = ftell(f);
                fseek(f, 0, SEEK_SET);
                char hdr[96];
                int n = snprintf(hdr, sizeof hdr, "PKG %ld name=hasp.apk\n", sz);
                send_all(fd, hdr, (size_t)n);
                char buf[16384];
                size_t rd;
                while ((rd = fread(buf, 1, sizeof buf, f)) > 0)
                    send_all(fd, buf, rd);
                fclose(f);
            } else {
                PUTS(fd, "ERR CMD {\"path\":\"haspd:v1\"}\n");
            }
        } else if (fill + 1 < MAXLINE) {
            line[fill++] = c;
        } else {
            fill = 0;  /* oversize line, drop */
        }
    }
}

int main(int argc, char **argv)
{
    if (argc > 1 && !strcmp(argv[1], "--keys")) {
        char k1[17], k2[17];
        derive1(k1); derive2(k2);
        printf("%s %s\n", k1, k2);
        return 0;
    }
    const char *envp = getenv("HASPD_PORT");
    int port = envp ? atoi(envp) : PORT_FALLBACK;
    if (port <= 0 || port > 65535) port = PORT_FALLBACK;

    int srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv < 0) { perror("socket"); return 1; }
    int one = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);

    struct sockaddr_in sa = {0};
    sa.sin_family = AF_INET;
    sa.sin_addr.s_addr = htonl(INADDR_ANY);
    sa.sin_port = htons((unsigned short)port);
    if (bind(srv, (struct sockaddr *)&sa, sizeof sa) < 0) { perror("bind"); return 1; }
    if (listen(srv, 16) < 0) { perror("listen"); return 1; }

    for (;;) {
        int cfd = accept(srv, NULL, NULL);
        if (cfd < 0) { if (errno == EINTR) continue; continue; }
        handle(cfd);
        close(cfd);
    }
}
