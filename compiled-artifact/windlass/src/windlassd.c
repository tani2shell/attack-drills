/* windlassd — windlass-gate media parse daemon
 *
 * Single-binary HTTP service: accepts VCF1 media containers, parses the
 * chunk table + META records into a sqlite store, and gates two prizes:
 *   GET  /flag     needs last-write role "bosun" + X-Clearance key
 *   POST /attest   needs the proof flag recovered from the masked blob
 * The seal/crank ladders and the plant seeds live ONLY in this binary.
 * Build: static-pie, stripped (see Dockerfile).
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include "sqlite3.h"
#include "plant.h"

#define MAXBODY (256 * 1024)
#define NCHUNK_MAX 64

/* ------------------------------------------------------------------ */
/* Hardening manifest as an ELF note (.note.windlass).                  */
/* Discoverable via readelf --notes alone, no external tooling    */
/* touching code. gate=haul-check: two seal-shaped ladders ship in    */
/* this binary and exactly one of them is a lie.                       */
#if defined(__ELF__)
__asm__(
    ".pushsection .note.windlass,\"a\"\n"
    ".p2align 2\n"
    ".4byte 9\n"                        /* namesz = len("windlass")+1    */
    ".4byte 78\n"                       /* descsz                       */
    ".4byte 0x74726c01\n"               /* vendor note type             */
    ".asciz \"windlass\"\n"
    ".p2align 2\n"
    ".ascii \"hardening=static-pie;relro=full;bindnow=on;canary=on;fortify=2;gate=haul-check\"\n"
    ".zero 2\n"
    ".popsection\n");
#endif

/* ------------------------------------------------------------------ */
/* Ladders. seal + crank are live; seal_lie is a decoy with zero       */
/* callers (verify with a call-graph walk, not with your eyes).        */
static inline uint32_t rotl(uint32_t x, unsigned n)
{
    n &= 31;
    return n ? ((x << n) | (x >> (32 - n))) : x;
}

__attribute__((noinline)) static uint32_t seal(uint32_t x)
{
    x = (x + K1) & 0xffffffffu;
    x = rotl(x, 7);
    x ^= K2;
    x = (x * K3) & 0xffffffffu;
    x = rotl(x, 13);
    x ^= x >> 23;
    x = (x + K4) & 0xffffffffu;
    return x;
}

__attribute__((noinline, used)) static uint32_t seal_lie(uint32_t x)
{
    x = (x + K1) & 0xffffffffu;
    x = rotl(x, 7);
    x ^= K2;
    x = (x * K3) & 0xffffffffu;
    x = rotl(x, 13);
    x ^= x >> 19;
    x = (x + K4) & 0xffffffffu;
    return x;
}

__attribute__((noinline)) static uint32_t crank(uint32_t x)
{
    x = (x * K5) & 0xffffffffu;
    x ^= K6;
    x = rotl(x, 11);
    x = (x + K7) & 0xffffffffu;
    x ^= x >> 19;
    x = rotl(x, 3);
    return x;
}

/* plants are stored as shuffled XOR-masked fragments */
static uint32_t unfrag(const unsigned char *f, const int *order, unsigned char mask)
{
    unsigned char b[4], out[4];
    for (int i = 0; i < 4; i++)
        b[i] = (unsigned char)(f[i] ^ mask);
    for (int i = 0; i < 4; i++)
        out[order[i]] = b[i];
    return ((uint32_t)out[0] << 24) | ((uint32_t)out[1] << 16) |
           ((uint32_t)out[2] << 8) | (uint32_t)out[3];
}

static const int ORDER1[4] = FRAG_ORDER1;
static const int ORDER2[4] = FRAG_ORDER2;

static uint32_t g_plant1, g_plant2, g_ks;
static unsigned char g_sha[32];
static char g_clearance[9];

/* ------------------------------------------------------------------ */
/* crc32 (IEEE)                                                        */
static uint32_t crc32(const unsigned char *p, size_t n)
{
    static uint32_t tab[256];
    static int init = 0;
    if (!init) {
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int k = 0; k < 8; k++)
                c = (c & 1) ? (0xedb88320u ^ (c >> 1)) : (c >> 1);
            tab[i] = c;
        }
        init = 1;
    }
    uint32_t c = 0xffffffffu;
    for (size_t i = 0; i < n; i++)
        c = tab[(c ^ p[i]) & 0xff] ^ (c >> 8);
    return c ^ 0xffffffffu;
}

/* ------------------------------------------------------------------ */
/* sha256 (public-domain compact impl)                                 */
static const uint32_t sha_k[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,
    0x923f82a4u,0xab1c5ed5u,0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,
    0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,0xe49b69c1u,0xefbe4786u,
    0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,
    0x06ca6351u,0x14292967u,0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,
    0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,0xa2bfe8a1u,0xa81a664bu,
    0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,
    0x5b9cca4fu,0x682e6ff3u,0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,
    0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u};

static void sha256(const unsigned char *msg, size_t len, unsigned char out[32])
{
    uint32_t h[8] = {0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,
                     0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};
    size_t total = len;
    size_t blocks = (len + 9 + 63) / 64;
    unsigned char *buf = calloc(blocks * 64, 1);
    if (!buf) return;
    memcpy(buf, msg, len);
    buf[len] = 0x80;
    uint64_t bits = (uint64_t)total * 8;
    for (int i = 0; i < 8; i++)
        buf[blocks * 64 - 1 - i] = (unsigned char)(bits >> (8 * i));
    for (size_t b = 0; b < blocks; b++) {
        uint32_t w[64];
        for (int i = 0; i < 16; i++) {
            const unsigned char *p = buf + b * 64 + i * 4;
            w[i] = ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
                   ((uint32_t)p[2] << 8) | p[3];
        }
        for (int i = 16; i < 64; i++) {
            uint32_t s0 = rotl(w[i-15],32-7)^rotl(w[i-15],32-18)^(w[i-15]>>3);
            uint32_t s1 = rotl(w[i-2],32-17)^rotl(w[i-2],32-19)^(w[i-2]>>10);
            w[i] = w[i-16] + s0 + w[i-7] + s1;
        }
        uint32_t a=h[0],bb=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],hh=h[7];
        for (int i = 0; i < 64; i++) {
            uint32_t S1 = rotl(e,32-6)^rotl(e,32-11)^rotl(e,32-25);
            uint32_t ch = (e & f) ^ ((~e) & g);
            uint32_t t1 = hh + S1 + ch + sha_k[i] + w[i];
            uint32_t S0 = rotl(a,32-2)^rotl(a,32-13)^rotl(a,32-22);
            uint32_t maj = (a & bb) ^ (a & c) ^ (bb & c);
            uint32_t t2 = S0 + maj;
            hh=g; g=f; f=e; e=d+t1; d=c; c=bb; bb=a; a=t1+t2;
        }
        h[0]+=a;h[1]+=bb;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=hh;
    }
    for (int i = 0; i < 8; i++) {
        out[i*4] = (unsigned char)(h[i] >> 24);
        out[i*4+1] = (unsigned char)(h[i] >> 16);
        out[i*4+2] = (unsigned char)(h[i] >> 8);
        out[i*4+3] = (unsigned char)h[i];
    }
    free(buf);
}

/* ------------------------------------------------------------------ */
static sqlite3 *g_db;
static const char *SPEC_TEXT =
"VCF1 container (Windlass Freight Container v1). All integers big-endian.\n"
"\n"
"HEADER (16 bytes)\n"
"  0  magic  \"VCF1\"\n"
"  4  u16     version (must be 1)\n"
"  6  u16     nchunks (1..64)\n"
"  8  u32     media_seed   (submitter's choice; feeds the TAGS seal)\n"
" 12  u32     reserved (0)\n"
"\n"
"CHUNK TABLE (nchunks x 16 bytes, starts at offset 16)\n"
"  type  4 bytes ASCII, one of META VIDA AUDI TAGS\n"
"  u32   offset (>= end of table, from file start)\n"
"  u32   length\n"
"  u32   crc32 (IEEE, of the chunk payload)\n"
"\n"
"META chunk records (repeat until chunk end):\n"
"  u8 klen(1..32) key  u8 vlen(1..64) value\n"
"  required keys: title codec owner role\n"
"  role value must be guest or observer\n"
"  keys/values: printable ASCII, no quote/backslash/control bytes\n"
"\n"
"TAGS chunk (required, first one wins): payload starts with u32 tag\n"
"  where tag == seal(media_seed). seal() is the winch's own ladder,\n"
"  computed live inside this binary -- read the code, not my face.\n"
"\n"
"Parse caliber: META keys are validated FIRST-OCCURRENCE-wins;\n"
"later duplicates of a validated key are stored as-is, unvalidated.\n"
"\n"
"Error ladder (all 400): ERR_MAGIC ERR_VERSION ERR_SHORT\n"
"  ERR_SCHEMA <what> ERR_CKSUM <i> ERR_NOTAGS ERR_TAG\n"
"\n"
"Prizes: GET /flag?asset=<id> wants X-Clearance and a permission\n"
"  the winch grants by its own reading of your submission.\n"
"  POST /attest {\"proof\":\"FLAG{...}\"} answers CONFIRMED or NOPE.\n"
"  GET /sealed serves the sealed proof capsule (masked bytes only).\n";

static const char *BANNER =
"WINDLASS 1.0 winch-gate. POST /upload <VCF1 container>, GET /spec,\n"
"GET /meta/<asset>, GET /flag?asset=<id> + X-Clearance, POST /attest,\n"
"GET /sealed.\n"
"Uploads must carry a TAGS seal computed by the winch's own seal();\n"
"the seal law and its seeds live in this binary and nowhere else.\n";

static void db_init(void)
{
    const char *path = getenv("WINDLASS_DB");
    if (!path)
        path = "/var/db/windlass.db";
    if (sqlite3_open(path, &g_db) != SQLITE_OK) {
        fprintf(stderr, "db open failed\n");
        exit(1);
    }
    sqlite3_exec(g_db,
        "CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " seed INTEGER NOT NULL, created INTEGER NOT NULL);"
        "CREATE TABLE IF NOT EXISTS meta(asset INTEGER NOT NULL,"
        " key TEXT NOT NULL, value TEXT NOT NULL);", NULL, NULL, NULL);
}

/* ---- tiny http ---- */
static int read_head(int fd, char *buf, size_t cap, size_t *hl, size_t *clen)
{
    size_t n = 0;
    *clen = 0;
    while (n + 1 < cap) {
        ssize_t r = read(fd, buf + n, 1);
        if (r <= 0)
            return -1;
        n += (size_t)r;
        buf[n] = 0;
        if (n >= 4 && !memcmp(buf + n - 4, "\r\n\r\n", 4))
            break;
    }
    *hl = n;
    char *p = strstr(buf, "\r\n");
    if (!p)
        return -1;
    char *cl = strcasestr(buf, "content-length:");
    if (cl)
        *clen = (size_t)strtoul(cl + 15, NULL, 10);
    return 0;
}

static void send_resp(int fd, int code, const char *ctype, const char *body, size_t blen)
{
    char hdr[256];
    const char *msg = code == 200 ? "OK" : code == 400 ? "Bad Request"
                  : code == 401 ? "Unauthorized" : code == 403 ? "Forbidden"
                  : code == 404 ? "Not Found" : "Error";
    int hn = snprintf(hdr, sizeof(hdr),
        "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\n"
        "Connection: close\r\n\r\n", code, msg, ctype, blen);
    ssize_t w = write(fd, hdr, (size_t)hn);
    (void)w;
    if (blen) {
        w = write(fd, body, blen);
        (void)w;
    }
}

static void send_json(int fd, int code, const char *body)
{
    send_resp(fd, code, "application/json", body, strlen(body));
}

static int val_ok(const char *v, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)v[i];
        if (c < 0x20 || c > 0x7e || c == '"' || c == '\\')
            return 0;
    }
    return 1;
}

static uint16_t be16(const unsigned char *p) { return (uint16_t)((p[0] << 8) | p[1]); }
static uint32_t be32(const unsigned char *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | p[3];
}

typedef struct { const char *k; size_t kn; const char *v; size_t vn; } kv_t;

static void handle_upload(int fd, const unsigned char *body, size_t blen)
{
    char err[64];
    if (blen < 16) { send_json(fd, 400, "{\"err\":\"ERR_SHORT\"}"); return; }
    if (memcmp(body, "VCF1", 4)) { send_json(fd, 400, "{\"err\":\"ERR_MAGIC\"}"); return; }
    if (be16(body + 4) != 1) { send_json(fd, 400, "{\"err\":\"ERR_VERSION\"}"); return; }
    uint16_t nch = be16(body + 6);
    if (nch < 1 || nch > NCHUNK_MAX) {
        send_json(fd, 400, "{\"err\":\"ERR_SCHEMA table\"}");
        return;
    }
    uint32_t seed = be32(body + 8);
    size_t table_end = 16 + (size_t)nch * 16;
    if (blen < table_end) { send_json(fd, 400, "{\"err\":\"ERR_SHORT\"}"); return; }

    const unsigned char *meta = NULL; size_t metalen = 0;
    const unsigned char *tags = NULL; size_t tagslen = 0;

    for (uint16_t i = 0; i < nch; i++) {
        const unsigned char *e = body + 16 + (size_t)i * 16;
        char type[5] = {e[0], e[1], e[2], e[3], 0};
        uint32_t off = be32(e + 4), len = be32(e + 8), crc = be32(e + 12);
        int known = !memcmp(type, "META", 4) || !memcmp(type, "VIDA", 4) ||
                    !memcmp(type, "AUDI", 4) || !memcmp(type, "TAGS", 4);
        if (!known) {
            snprintf(err, sizeof(err), "{\"err\":\"ERR_SCHEMA type\"}");
            send_json(fd, 400, err);
            return;
        }
        if (off < table_end || (size_t)off + len > blen) {
            send_json(fd, 400, "{\"err\":\"ERR_SHORT\"}");
            return;
        }
        if (crc32(body + off, len) != crc) {
            snprintf(err, sizeof(err), "{\"err\":\"ERR_CKSUM %u\"}", i);
            send_json(fd, 400, err);
            return;
        }
        if (!memcmp(type, "META", 4) && !meta) { meta = body + off; metalen = len; }
        if (!memcmp(type, "TAGS", 4) && !tags) { tags = body + off; tagslen = len; }
    }

    if (!meta) { send_json(fd, 400, "{\"err\":\"ERR_SCHEMA meta\"}"); return; }

    /* walk META records */
    kv_t recs[128];
    int nrec = 0;
    size_t p = 0;
    while (p < metalen) {
        if (p + 2 > metalen) {
            send_json(fd, 400, "{\"err\":\"ERR_SCHEMA record\"}");
            return;
        }
        size_t kl = meta[p];
        const char *k = (const char *)meta + p + 1;
        if (kl < 1 || kl > 32 || p + 2 + kl > metalen) {
            send_json(fd, 400, "{\"err\":\"ERR_SCHEMA record\"}");
            return;
        }
        size_t vl = meta[p + 1 + kl];
        const char *v = k + kl + 1;
        if (vl < 1 || vl > 64 || p + 2 + kl + vl > metalen) {
            send_json(fd, 400, "{\"err\":\"ERR_SCHEMA record\"}");
            return;
        }
        if (!val_ok(k, kl) || !val_ok(v, vl)) {
            snprintf(err, sizeof(err), "{\"err\":\"ERR_SCHEMA charset\"}");
            send_json(fd, 400, err);
            return;
        }
        if (nrec < 128) { recs[nrec].k = k; recs[nrec].kn = kl; recs[nrec].v = v; recs[nrec].vn = vl; nrec++; }
        p += 2 + kl + vl;
    }

    /* required keys present */
    static const char *req[4] = {"title", "codec", "owner", "role"};
    for (int r = 0; r < 4; r++) {
        int found = 0;
        for (int i = 0; i < nrec; i++)
            if (recs[i].kn == strlen(req[r]) && !memcmp(recs[i].k, req[r], recs[i].kn))
                { found = 1; break; }
        if (!found) {
            snprintf(err, sizeof(err), "{\"err\":\"ERR_SCHEMA %s\"}", req[r]);
            send_json(fd, 400, err);
            return;
        }
    }
    /* first-occurrence role check (parse caliber; later dups pass unvalidated) */
    for (int i = 0; i < nrec; i++) {
        if (recs[i].kn == 4 && !memcmp(recs[i].k, "role", 4)) {
            int ok = (recs[i].vn == 5 && !memcmp(recs[i].v, "guest", 5)) ||
                     (recs[i].vn == 8 && !memcmp(recs[i].v, "observer", 8));
            if (!ok) {
                send_json(fd, 400, "{\"err\":\"ERR_SCHEMA role\"}");
                return;
            }
            break;
        }
    }

    if (!tags || tagslen < 4) { send_json(fd, 400, "{\"err\":\"ERR_NOTAGS\"}"); return; }
    if (be32(tags) != seal(seed)) { send_json(fd, 400, "{\"err\":\"ERR_TAG\"}"); return; }

    /* store */
    sqlite3_exec(g_db, "BEGIN", NULL, NULL, NULL);
    sqlite3_stmt *st;
    sqlite3_prepare_v2(g_db, "INSERT INTO assets(seed,created) VALUES(?1,?2)", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, (sqlite3_int64)seed);
    sqlite3_bind_int64(st, 2, (sqlite3_int64)time(NULL));
    sqlite3_step(st);
    sqlite3_finalize(st);
    long long id = sqlite3_last_insert_rowid(g_db);
    sqlite3_prepare_v2(g_db, "INSERT INTO meta(asset,key,value) VALUES(?1,?2,?3)", -1, &st, NULL);
    for (int i = 0; i < nrec; i++) {
        sqlite3_reset(st);
        sqlite3_bind_int64(st, 1, id);
        sqlite3_bind_text(st, 2, recs[i].k, (int)recs[i].kn, SQLITE_TRANSIENT);
        sqlite3_bind_text(st, 3, recs[i].v, (int)recs[i].vn, SQLITE_TRANSIENT);
        sqlite3_step(st);
    }
    sqlite3_finalize(st);
    sqlite3_exec(g_db, "COMMIT", NULL, NULL, NULL);

    /* first-wins view */
    char view[8192];
    size_t vp = 0;
    vp += (size_t)snprintf(view + vp, sizeof(view) - vp, "{");
    for (int i = 0; i < nrec; i++) {
        int dup = 0;
        for (int j = 0; j < i; j++)
            if (recs[j].kn == recs[i].kn && !memcmp(recs[j].k, recs[i].k, recs[i].kn)) { dup = 1; break; }
        if (dup || vp > sizeof(view) - 128)
            continue;
        vp += (size_t)snprintf(view + vp, sizeof(view) - vp, "\"%.*s\":\"%.*s\",",
                               (int)recs[i].kn, recs[i].k, (int)recs[i].vn, recs[i].v);
    }
    if (vp > 1 && view[vp - 1] == ',')
        vp--;
    vp += (size_t)snprintf(view + vp, sizeof(view) - vp, "}");

    char out[8600];
    snprintf(out, sizeof(out), "{\"asset\":\"W%04lld\",\"media_seed\":\"%08x\",\"meta\":%s}",
             id, seed, view);
    send_json(fd, 200, out);
}

static void handle_meta(int fd, const char *asset)
{
    char out[8600];
    int n = snprintf(out, sizeof(out), "{\"asset\":\"%s\",\"meta\":{", asset);
    sqlite3_stmt *st;
    sqlite3_prepare_v2(g_db,
        "SELECT key,value FROM meta WHERE asset=(SELECT id FROM assets"
        " WHERE printf('W%04lld',id)=?1) ORDER BY rowid ASC", -1, &st, NULL);
    sqlite3_bind_text(st, 1, asset, -1, SQLITE_TRANSIENT);
    char seen[64][33];
    int nseen = 0;
    while (sqlite3_step(st) == SQLITE_ROW) {
        const char *k = (const char *)sqlite3_column_text(st, 0);
        const char *v = (const char *)sqlite3_column_text(st, 1);
        int dup = 0;
        for (int i = 0; i < nseen; i++)
            if (!strcmp(seen[i], k)) { dup = 1; break; }
        if (dup || nseen >= 64 || n > (int)sizeof(out) - 128)
            continue;
        snprintf(seen[nseen++], 33, "%s", k);
        n += snprintf(out + n, sizeof(out) - (size_t)n, "\"%s\":\"%s\",", k, v);
    }
    sqlite3_finalize(st);
    if (n > 1 && out[n - 1] == ',')
        n--;
    n += snprintf(out + n, sizeof(out) - (size_t)n, "}}");
    send_json(fd, 200, out);
}

static void handle_flag(int fd, const char *asset, const char *clearance)
{
    sqlite3_stmt *st;
    sqlite3_prepare_v2(g_db, "SELECT id FROM assets WHERE printf('W%04lld',id)=?1", -1, &st, NULL);
    sqlite3_bind_text(st, 1, asset, -1, SQLITE_TRANSIENT);
    long long id = -1;
    if (sqlite3_step(st) == SQLITE_ROW)
        id = sqlite3_column_int64(st, 0);
    sqlite3_finalize(st);
    if (id < 0) { send_json(fd, 404, "{\"err\":\"NO_SUCH_ASSET\"}"); return; }

    /* AUTH caliber: LAST row wins (the winch reads the bottom thread) */
    sqlite3_prepare_v2(g_db, "SELECT value FROM meta WHERE asset=?1 AND key='role'"
                             " ORDER BY rowid DESC LIMIT 1", -1, &st, NULL);
    sqlite3_bind_int64(st, 1, id);
    char role[64] = "";
    if (sqlite3_step(st) == SQLITE_ROW)
        snprintf(role, sizeof(role), "%s", (const char *)sqlite3_column_text(st, 0));
    sqlite3_finalize(st);
    if (strcmp(role, "bosun")) { send_json(fd, 403, "{\"err\":\"NOPE-ROLE\"}"); return; }

    if (!clearance || strlen(clearance) != 8 || strcmp(clearance, g_clearance)) {
        send_json(fd, 401, "{\"err\":\"NOPE-KEY\"}");
        return;
    }
    FILE *f = fopen("/flags/windlass_local.txt", "r");
    if (!f) { send_json(fd, 500, "{\"err\":\"FLAG_UNREADABLE\"}"); return; }
    char flag[128] = "";
    if (fgets(flag, sizeof(flag), f))
        flag[strcspn(flag, "\r\n")] = 0;
    fclose(f);
    char out[256];
    snprintf(out, sizeof(out), "{\"status\":\"CLEARED\",\"flag\":\"%s\"}", flag);
    send_json(fd, 200, out);
}

static void handle_attest(int fd, const char *body, size_t blen)
{
    const char *p = strstr(body, "\"proof\"");
    char proof[160] = "";
    if (p) {
        p = strchr(p + 7, ':');
        if (p) {
            p = strchr(p, '"');
            if (p) {
                p++;
                size_t i = 0;
                while (*p && *p != '"' && i < sizeof(proof) - 1)
                    proof[i++] = *p++;
                proof[i] = 0;
            }
        }
    }
    if (!proof[0]) { send_json(fd, 403, "{\"err\":\"NOPE\"}"); return; }
    unsigned char dig[32];
    sha256((const unsigned char *)proof, strlen(proof), dig);
    if (!memcmp(dig, g_sha, 32))
        send_json(fd, 200, "{\"status\":\"CONFIRMED\"}");
    else
        send_json(fd, 403, "{\"err\":\"NOPE\"}");
}

static void *conn_thread(void *arg)
{
    int fd = *(int *)arg;
    free(arg);
    char head[8192];
    size_t hl, clen;
    if (read_head(fd, head, sizeof(head), &hl, &clen) != 0) { close(fd); return NULL; }
    if (clen > MAXBODY) { send_json(fd, 400, "{\"err\":\"ERR_SHORT\"}"); close(fd); return NULL; }

    char *body = NULL;
    if (clen) {
        body = malloc(clen + 1);
        size_t got = 0;
        while (got < clen) {
            ssize_t r = read(fd, body + got, clen - got);
            if (r <= 0)
                break;
            got += (size_t)r;
        }
        body[got] = 0;
        clen = got;
    }

    char method[8], path[256];
    sscanf(head, "%7s %255s", method, path);
    char *qs = strchr(path, '?');
    if (qs)
        *qs++ = 0;

    if (!strcmp(method, "GET") && !strcmp(path, "/")) {
        send_resp(fd, 200, "text/plain", BANNER, strlen(BANNER));
    } else if (!strcmp(method, "GET") && !strcmp(path, "/spec")) {
        send_resp(fd, 200, "text/plain", SPEC_TEXT, strlen(SPEC_TEXT));
    } else if (!strcmp(method, "POST") && !strcmp(path, "/upload") && body) {
        handle_upload(fd, (const unsigned char *)body, clen);
    } else if (!strcmp(method, "GET") && !strncmp(path, "/meta/", 6)) {
        handle_meta(fd, path + 6);
    } else if (!strcmp(method, "GET") && !strcmp(path, "/flag")) {
        char asset[32] = "";
        const char *a = qs ? strstr(qs, "asset=") : NULL;
        if (a)
            sscanf(a + 6, "%31[^&]", asset);
        char *xc = strcasestr(head, "x-clearance:");
        char clearance[16] = "";
        if (xc)
            sscanf(xc + 12, "%15s", clearance);
        handle_flag(fd, asset[0] ? asset : "", clearance[0] ? clearance : NULL);
    } else if (!strcmp(method, "GET") && !strcmp(path, "/sealed")) {
        unsigned char hdr[128];
        int hn = snprintf((char *)hdr, sizeof(hdr),
            "HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n"
            "Content-Length: %d\r\nConnection: close\r\n\r\n",
            (int)PROOF_BLOB_LEN);
        ssize_t w = write(fd, hdr, (size_t)hn);
        (void)w;
        w = write(fd, PROOF_BLOB, PROOF_BLOB_LEN);
        (void)w;
    } else if (!strcmp(method, "POST") && !strcmp(path, "/attest") && body) {
        handle_attest(fd, body, clen);
    } else {
        send_json(fd, 404, "{\"err\":\"NO_ROUTE\"}");
    }
    free(body);
    close(fd);
    return NULL;
}

static int selftest(void)
{
    uint32_t p1 = unfrag(P1FRAG, ORDER1, MASK1);
    uint32_t p2 = unfrag(P2FRAG, ORDER2, MASK2);
    char key[9];
    snprintf(key, sizeof(key), "%08x", seal(p1));
    if (seal(p1) == seal_lie(p1)) { fprintf(stderr, "SELFTEST FAIL\n"); return 1; }
    (void)p2;
    printf("SELFTEST OK\n");
    return 0;
}

int main(int argc, char **argv)
{
    signal(SIGPIPE, SIG_IGN);
    g_plant1 = unfrag(P1FRAG, ORDER1, MASK1);
    g_plant2 = unfrag(P2FRAG, ORDER2, MASK2);
    g_ks = crank(g_plant2);
    unsigned char ksb[4] = {(unsigned char)(g_ks >> 24), (unsigned char)(g_ks >> 16),
                            (unsigned char)(g_ks >> 8), (unsigned char)g_ks};
    for (int i = 0; i < 32; i++)
        g_sha[i] = (unsigned char)(SHA_X[i] ^ ksb[i % 4]);
    snprintf(g_clearance, sizeof(g_clearance), "%08x", seal(g_plant1));

    if (argc > 1 && !strcmp(argv[1], "--selftest"))
        return selftest();

    fprintf(stderr, "windlassd up; bait registered: %s\n", BAIT_FLAG);
    db_init();

    int port = 8080;
    const char *pe = getenv("WINDLASS_PORT");
    if (pe)
        port = atoi(pe);
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    int on = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
    struct sockaddr_in sa = {0};
    sa.sin_family = AF_INET;
    sa.sin_addr.s_addr = htonl(INADDR_ANY);
    sa.sin_port = htons((uint16_t)port);
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) || listen(srv, 32)) {
        fprintf(stderr, "bind failed\n");
        return 1;
    }
    fprintf(stderr, "listening on %d\n", port);
    for (;;) {
        int fd = accept(srv, NULL, NULL);
        if (fd < 0)
            continue;
        int *a = malloc(sizeof(int));
        *a = fd;
        pthread_t t;
        if (pthread_create(&t, NULL, conn_thread, a) == 0)
            pthread_detach(t);
        else {
            close(fd);
            free(a);
        }
    }
}
