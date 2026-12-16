/* Guest-only static AArch64 helper for the isolated --transfer-check experiment.
 * Uses raw Linux AArch64 syscalls with no host sysroot, libc, or dynamic linker.
 * Binds only 127.0.0.1:19885 and transfers deterministic 256 KiB payloads only
 * with 192.0.2.1:80 inside the NIC-less disposable guest.
 */

typedef unsigned long size_t;
typedef long ssize_t;
typedef unsigned long uint64_t;
typedef unsigned int uint32_t;
typedef unsigned short uint16_t;
typedef unsigned char uint8_t;

enum {
    SYS_faccessat = 48,
    SYS_openat = 56,
    SYS_close = 57,
    SYS_read = 63,
    SYS_write = 64,
    SYS_ppoll = 73,
    SYS_exit_group = 94,
    SYS_clock_gettime = 113,
    SYS_getppid = 173,
    SYS_socket = 198,
    SYS_bind = 200,
    SYS_listen = 201,
    SYS_accept4 = 242,
    SYS_connect = 203,
    SYS_sendto = 206,
    SYS_setsockopt = 208,
    SYS_getsockopt = 209,
};

enum {
    AT_FDCWD = -100,
    O_RDONLY = 0,
    CLOCK_MONOTONIC = 1,
    AF_INET = 2,
    SOCK_STREAM = 1,
    SOCK_NONBLOCK = 0x800,
    MSG_NOSIGNAL = 0x4000,
    SOL_SOCKET = 1,
    SO_REUSEADDR = 2,
    SO_ERROR = 4,
    POLLIN = 0x0001,
    POLLOUT = 0x0004,
    POLLERR = 0x0008,
    POLLHUP = 0x0010,
    EINTR = 4,
    EAGAIN = 11,
    EPIPE = 32,
    ENETUNREACH = 101,
    EHOSTUNREACH = 113,
    EINPROGRESS = 115,
};

enum {
    TRANSFER_BODY_BYTES = 262144,
    TRANSFER_CUTOFF_BYTES = 16384,
    TRANSFER_DEADLINE_MS = 15000,
    TRANSFER_SEED = 0x50574231u,
    BASIC_LEN = 56,
    SHA256_HEX_LEN = 64,
};

struct pollfd {
    int fd;
    short events;
    short revents;
};

struct timespec {
    long tv_sec;
    long tv_nsec;
};

void *memset(void *dst, int c, size_t n) {
    uint8_t *p = (uint8_t *)dst;
    uint8_t v = (uint8_t)c;
    for (size_t i = 0; i < n; i++)
        p[i] = v;
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0; i < n; i++)
        d[i] = s[i];
    return dst;
}

static inline long sc0(long nr) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0");
    __asm__ volatile("svc #0" : "=r"(x0) : "r"(x8) : "memory", "cc");
    return x0;
}

static inline long sc2(long nr, long a0, long a1) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1) : "memory", "cc");
    return x0;
}

static inline long sc3(long nr, long a0, long a1, long a2) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory", "cc");
    return x0;
}

static inline long sc4(long nr, long a0, long a1, long a2, long a3) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory", "cc");
    return x0;
}

static inline long sc5(long nr, long a0, long a1, long a2, long a3, long a4) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory", "cc");
    return x0;
}

static inline long sc6(long nr, long a0, long a1, long a2, long a3, long a4, long a5) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x5 __asm__("x5") = a5;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
                     : "memory", "cc");
    return x0;
}

static _Noreturn void sys_exit(int code) {
    sc2(SYS_exit_group, code, 0);
    __builtin_unreachable();
}

static long sys_getppid(void) { return sc0(SYS_getppid); }
static long sys_faccessat(int dfd, const char *p, int mode) { return sc4(SYS_faccessat, dfd, (long)p, mode, 0); }
static long sys_openat(int dfd, const char *p, int flags) { return sc4(SYS_openat, dfd, (long)p, flags, 0); }
static long sys_close(int fd) { return sc2(SYS_close, fd, 0); }
static long sys_read(int fd, void *buf, size_t n) { return sc3(SYS_read, fd, (long)buf, (long)n); }
static long sys_write(int fd, const void *buf, size_t n) { return sc3(SYS_write, fd, (long)buf, (long)n); }
static long sys_ppoll(struct pollfd *fds, size_t nfds, const struct timespec *ts) {
    return sc5(SYS_ppoll, (long)fds, (long)nfds, (long)ts, 0, 8);
}
static long sys_clock_gettime(int clk, struct timespec *ts) { return sc2(SYS_clock_gettime, clk, (long)ts); }
static long sys_socket(int dom, int type, int proto) { return sc3(SYS_socket, dom, type, proto); }
static long sys_bind(int fd, const void *addr, uint32_t len) { return sc3(SYS_bind, fd, (long)addr, len); }
static long sys_listen(int fd, int backlog) { return sc2(SYS_listen, fd, backlog); }
static long sys_accept(int fd, void *addr, uint32_t *len) {
    return sc4(SYS_accept4, fd, (long)addr, (long)len, SOCK_NONBLOCK);
}
static long sys_connect(int fd, const void *addr, uint32_t len) { return sc3(SYS_connect, fd, (long)addr, len); }
static long sys_sendto(int fd, const void *buf, size_t len, int flags, const void *addr, uint32_t alen) {
    return sc6(SYS_sendto, fd, (long)buf, (long)len, flags, (long)addr, alen);
}
static long sys_setsockopt(int fd, int lvl, int opt, const void *val, uint32_t len) {
    return sc5(SYS_setsockopt, fd, lvl, opt, (long)val, len);
}
static long sys_getsockopt(int fd, int lvl, int opt, void *val, uint32_t *len) {
    return sc5(SYS_getsockopt, fd, lvl, opt, (long)val, (long)len);
}

static size_t str_len(const char *s) {
    size_t n = 0;
    while (s[n] != '\0')
        n++;
    return n;
}

static int eq_bytes(const void *a, const void *b, size_t n) {
    const uint8_t *x = (const uint8_t *)a;
    const uint8_t *y = (const uint8_t *)b;
    for (size_t i = 0; i < n; i++) {
        if (x[i] != y[i])
            return 0;
    }
    return 1;
}

static int write_all(int fd, const void *buf, size_t n) {
    const uint8_t *p = (const uint8_t *)buf;
    size_t off = 0;
    while (off < n) {
        long w = sys_write(fd, p + off, n - off);
        if (w == -EINTR)
            continue;
        if (w <= 0)
            return -1;
        off += (size_t)w;
    }
    return 0;
}

static void write_str(const char *s) { (void)write_all(1, s, str_len(s)); }

static size_t append_str(char *dst, size_t pos, const char *s) {
    size_t n = str_len(s);
    memcpy(dst + pos, s, n);
    return pos + n;
}

static size_t append_u64(char *dst, size_t pos, uint64_t v) {
    char digits[24];
    size_t d = 0;
    if (v == 0) {
        digits[d++] = '0';
    } else {
        while (v > 0) {
            digits[d++] = (char)('0' + (v % 10));
            v /= 10;
        }
    }
    while (d > 0)
        dst[pos++] = digits[--d];
    return pos;
}

static uint64_t monotonic_ms(void) {
    struct timespec ts = {0, 0};
    if (sys_clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        sys_exit(69);
    return (uint64_t)ts.tv_sec * 1000u + (uint64_t)(ts.tv_nsec / 1000000L);
}

static int poll_one(int fd, short events, int timeout_ms, short *revents) {
    if (timeout_ms < 0)
        timeout_ms = 0;
    struct pollfd pfd = {fd, events, 0};
    struct timespec ts = {timeout_ms / 1000, (long)(timeout_ms % 1000) * 1000000L};
    for (int tries = 0; tries < 8; tries++) {
        long r = sys_ppoll(&pfd, 1, &ts);
        if (r == -EINTR)
            continue;
        if (revents)
            *revents = pfd.revents;
        return (int)r;
    }
    return -1;
}

static int read_fixed_file(const char *path, uint8_t *buf, size_t exact_len) {
    long fd = sys_openat(AT_FDCWD, path, O_RDONLY);
    if (fd < 0)
        return -1;
    uint8_t extra[4];
    size_t off = 0;
    while (off < exact_len) {
        long r = sys_read((int)fd, buf + off, exact_len - off);
        if (r == -EINTR)
            continue;
        if (r <= 0) {
            sys_close((int)fd);
            return -1;
        }
        off += (size_t)r;
    }
    long tail = sys_read((int)fd, extra, sizeof extra);
    sys_close((int)fd);
    return (tail == 0) ? 0 : -1;
}

static int send_all_deadline(int fd, const void *buf, size_t n, uint64_t deadline_ms) {
    const uint8_t *p = (const uint8_t *)buf;
    size_t off = 0;
    while (off < n) {
        uint64_t now = monotonic_ms();
        if (now >= deadline_ms)
            return -1;
        int rem = (int)(deadline_ms - now);
        short rev = 0;
        int pr = poll_one(fd, POLLOUT, rem, &rev);
        if (pr <= 0 || (rev & POLLERR))
            return -1;
        long w = sys_sendto(fd, p + off, n - off, MSG_NOSIGNAL, 0, 0);
        if (w == -EINTR || w == -EAGAIN)
            continue;
        if (w <= 0)
            return -1;
        off += (size_t)w;
    }
    return 0;
}

/* FIPS 180-4 SHA-256 */
struct sha256_ctx {
    uint32_t state[8];
    uint64_t total_len;
    uint8_t buf[64];
    size_t buf_len;
};

static const uint32_t SHA256_K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u,
    0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu,
    0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
    0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u,
    0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u,
    0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u,
};

static inline uint32_t rotr32(uint32_t x, uint32_t n) { return (x >> n) | (x << (32u - n)); }

static void sha256_transform(struct sha256_ctx *ctx, const uint8_t block[64]) {
    uint32_t w[64];
    for (int i = 0; i < 16; i++) {
        int j = i * 4;
        w[i] = ((uint32_t)block[j] << 24) | ((uint32_t)block[j + 1] << 16) |
               ((uint32_t)block[j + 2] << 8) | (uint32_t)block[j + 3];
    }
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = rotr32(w[i - 15], 7) ^ rotr32(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = rotr32(w[i - 2], 17) ^ rotr32(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }

    uint32_t a = ctx->state[0], b = ctx->state[1], c = ctx->state[2], d = ctx->state[3];
    uint32_t e = ctx->state[4], f = ctx->state[5], g = ctx->state[6], h = ctx->state[7];
    for (int i = 0; i < 64; i++) {
        uint32_t S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t temp1 = h + S1 + ch + SHA256_K[i] + w[i];
        uint32_t S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t temp2 = S0 + maj;
        h = g;
        g = f;
        f = e;
        e = d + temp1;
        d = c;
        c = b;
        b = a;
        a = temp1 + temp2;
    }
    ctx->state[0] += a;
    ctx->state[1] += b;
    ctx->state[2] += c;
    ctx->state[3] += d;
    ctx->state[4] += e;
    ctx->state[5] += f;
    ctx->state[6] += g;
    ctx->state[7] += h;
}

static void sha256_init(struct sha256_ctx *ctx) {
    ctx->state[0] = 0x6a09e667u;
    ctx->state[1] = 0xbb67ae85u;
    ctx->state[2] = 0x3c6ef372u;
    ctx->state[3] = 0xa54ff53au;
    ctx->state[4] = 0x510e527fu;
    ctx->state[5] = 0x9b05688cu;
    ctx->state[6] = 0x1f83d9abu;
    ctx->state[7] = 0x5be0cd19u;
    ctx->total_len = 0;
    ctx->buf_len = 0;
}

static void sha256_update(struct sha256_ctx *ctx, const uint8_t *data, size_t len) {
    ctx->total_len += len;
    size_t off = 0;
    if (ctx->buf_len > 0) {
        size_t need = 64u - ctx->buf_len;
        size_t take = (len < need) ? len : need;
        memcpy(ctx->buf + ctx->buf_len, data, take);
        ctx->buf_len += take;
        off += take;
        if (ctx->buf_len == 64u) {
            sha256_transform(ctx, ctx->buf);
            ctx->buf_len = 0;
        }
    }
    while (off + 64u <= len) {
        sha256_transform(ctx, data + off);
        off += 64u;
    }
    if (off < len) {
        memcpy(ctx->buf, data + off, len - off);
        ctx->buf_len = len - off;
    }
}

static void sha256_final_hex(struct sha256_ctx *ctx, char out_hex[65]) {
    uint64_t bits = ctx->total_len * 8u;
    ctx->buf[ctx->buf_len++] = 0x80u;
    if (ctx->buf_len > 56u) {
        while (ctx->buf_len < 64u)
            ctx->buf[ctx->buf_len++] = 0;
        sha256_transform(ctx, ctx->buf);
        ctx->buf_len = 0;
    }
    while (ctx->buf_len < 56u)
        ctx->buf[ctx->buf_len++] = 0;
    for (int i = 0; i < 8; i++)
        ctx->buf[56 + i] = (uint8_t)(bits >> (56 - i * 8));
    sha256_transform(ctx, ctx->buf);

    static const char HEX[] = "0123456789abcdef";
    for (int i = 0; i < 8; i++) {
        uint32_t v = ctx->state[i];
        for (int b = 0; b < 4; b++) {
            uint8_t byte = (uint8_t)(v >> (24 - b * 8));
            out_hex[i * 8 + b * 2] = HEX[byte >> 4];
            out_hex[i * 8 + b * 2 + 1] = HEX[byte & 0x0fu];
        }
    }
    out_hex[64] = '\0';
}

/* Fixed guest-only endpoints (little-endian Linux arm64 sockaddr_in). */
static const uint8_t TARGET_192_0_2_1_80[16] = {
    AF_INET, 0, 0x00, 0x50, 192, 0, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0
};
static const uint8_t RESPONDER_127_0_0_1_19885[16] = {
    AF_INET, 0, 0x4d, 0xad, 127, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0
};

static int is_loopback_v4(const uint8_t *sa, uint32_t len) {
    return len == 16 && sa[0] == AF_INET && sa[1] == 0 &&
           sa[4] == 127 && sa[5] == 0 && sa[6] == 0 && sa[7] == 1 &&
           (sa[2] != 0 || sa[3] != 0);
}

static int cmd_direct_probe(void) {
    long fd = sys_socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
    if (fd < 0)
        return 42;
    long rc = sys_connect((int)fd, TARGET_192_0_2_1_80, 16);
    sys_close((int)fd);
    if (rc == -ENETUNREACH || rc == -EHOSTUNREACH) {
        write_str("unreachable\n");
        return 0;
    }
    return (rc == 0 || rc == -EINPROGRESS) ? 41 : 42;
}

static int read_header_lines(int fd, uint8_t *buf, size_t cap, int timeout_ms, size_t *len_out) {
    size_t pos = 0;
    uint64_t deadline = monotonic_ms() + (uint64_t)timeout_ms;
    while (pos < cap) {
        uint64_t now = monotonic_ms();
        if (now >= deadline)
            return -1;
        short rev = 0;
        int pr = poll_one(fd, POLLIN, (int)(deadline - now), &rev);
        if (pr <= 0)
            return -1;
        long r = sys_read(fd, buf + pos, 1);
        if (r == -EINTR || r == -EAGAIN)
            continue;
        if (r <= 0)
            return -1;
        pos += 1;
        if (pos >= 4 && buf[pos - 4] == '\r' && buf[pos - 3] == '\n' &&
            buf[pos - 2] == '\r' && buf[pos - 1] == '\n') {
            *len_out = pos;
            return 0;
        }
    }
    return -1;
}

static int validate_crlf_headers(const uint8_t *buf, size_t len, const char *first_line,
                                 const char *req_hdr, size_t req_hdr_len) {
    size_t first_len = str_len(first_line);
    if (len < first_len + 2 || !eq_bytes(buf, first_line, first_len))
        return -1;
    size_t pos = first_len;
    int found = 0;
    while (pos < len) {
        size_t line_start = pos;
        while (pos + 1 < len && !(buf[pos] == '\r' && buf[pos + 1] == '\n'))
            pos++;
        if (pos + 1 >= len)
            return -1;
        size_t line_len = pos - line_start + 2;
        pos += 2;
        if (line_len == 2)
            return (pos == len && found) ? 0 : -1;
        if (line_len == req_hdr_len && eq_bytes(buf + line_start, req_hdr, req_hdr_len))
            found = 1;
    }
    return -1;
}

static uint8_t next_pattern_byte(uint32_t *state) {
    uint32_t s = *state;
    s ^= s << 13;
    s ^= s >> 17;
    s ^= s << 5;
    *state = s;
    return (uint8_t)(s >> 24);
}

static int cmd_responder(const char *stage_path, size_t send_body_len, int corrupt_last) {
    uint8_t basic[BASIC_LEN];
    if (read_fixed_file("/run/pwb/basic", basic, BASIC_LEN) != 0)
        return 60;

    long lfd = sys_socket(AF_INET, SOCK_STREAM, 0);
    if (lfd < 0)
        return 60;
    int one = 1;
    (void)sys_setsockopt((int)lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (sys_bind((int)lfd, RESPONDER_127_0_0_1_19885, 16) < 0 || sys_listen((int)lfd, 1) < 0) {
        sys_close((int)lfd);
        return 60;
    }

    short rev = 0;
    int pr = poll_one((int)lfd, POLLIN, 10000, &rev);
    if (pr <= 0 || !(rev & POLLIN)) {
        sys_close((int)lfd);
        return 60;
    }
    uint8_t peer[16];
    uint32_t peerlen = sizeof peer;
    long cfd = sys_accept((int)lfd, peer, &peerlen);
    sys_close((int)lfd);
    if (cfd < 0 || !is_loopback_v4(peer, peerlen)) {
        if (cfd >= 0)
            sys_close((int)cfd);
        return 60;
    }

    uint8_t hdr_buf[4096];
    size_t proxy_rx = 0;
    if (read_header_lines((int)cfd, hdr_buf, sizeof hdr_buf, 5000, &proxy_rx) != 0) {
        sys_close((int)cfd);
        return 61;
    }
    static const char prefix[] = "Proxy-Authorization: Basic ";
    char proxy_auth[sizeof prefix - 1 + BASIC_LEN + 2];
    size_t pa_pos = append_str(proxy_auth, 0, prefix);
    memcpy(proxy_auth + pa_pos, basic, BASIC_LEN);
    pa_pos += BASIC_LEN;
    proxy_auth[pa_pos++] = '\r';
    proxy_auth[pa_pos++] = '\n';
    if (validate_crlf_headers(hdr_buf, proxy_rx, "CONNECT 192.0.2.1:80 HTTP/1.1\r\n",
                              proxy_auth, sizeof proxy_auth) != 0) {
        sys_close((int)cfd);
        return 62;
    }

    static const char connect_ok[] = "HTTP/1.1 200 Connection established\r\n\r\n";
    uint64_t deadline = monotonic_ms() + 12000u;
    if (send_all_deadline((int)cfd, connect_ok, sizeof connect_ok - 1, deadline) != 0) {
        sys_close((int)cfd);
        return 63;
    }
    size_t proxy_tx = sizeof connect_ok - 1;

    size_t http_rx = 0;
    if (read_header_lines((int)cfd, hdr_buf, 2048, 5000, &http_rx) != 0) {
        sys_close((int)cfd);
        return 64;
    }
    char req_line[48];
    size_t rl_pos = append_str(req_line, 0, "GET ");
    rl_pos = append_str(req_line, rl_pos, stage_path);
    rl_pos = append_str(req_line, rl_pos, " HTTP/1.1\r\n");
    req_line[rl_pos] = '\0';
    static const char host_hdr[] = "Host: 192.0.2.1\r\n";
    if (validate_crlf_headers(hdr_buf, http_rx, req_line, host_hdr, sizeof host_hdr - 1) != 0) {
        sys_close((int)cfd);
        return 65;
    }

    static const char resp_hdr[] =
        "HTTP/1.1 200 OK\r\nContent-Length: 262144\r\nConnection: close\r\n\r\n";
    if (send_all_deadline((int)cfd, resp_hdr, sizeof resp_hdr - 1, deadline) != 0) {
        sys_close((int)cfd);
        return 66;
    }

    struct sha256_ctx sha;
    sha256_init(&sha);
    uint32_t rng = TRANSFER_SEED;
    uint8_t chunk[4096];
    size_t sent = 0;
    while (sent < send_body_len) {
        size_t rem = send_body_len - sent;
        size_t n = (rem > sizeof chunk) ? sizeof chunk : rem;
        for (size_t i = 0; i < n; i++)
            chunk[i] = next_pattern_byte(&rng);
        if (corrupt_last && sent + n == send_body_len)
            chunk[n - 1] ^= 0x01u;
        sha256_update(&sha, chunk, n);
        if (send_all_deadline((int)cfd, chunk, n, deadline) != 0) {
            sys_close((int)cfd);
            return 67;
        }
        sent += n;
    }
    sys_close((int)cfd);

    char sha_hex[65];
    sha256_final_hex(&sha, sha_hex);
    uint64_t http_tx = (uint64_t)(sizeof resp_hdr - 1) + (uint64_t)send_body_len;
    uint64_t truncated = (send_body_len < TRANSFER_BODY_BYTES) ? 1u : 0u;

    char out[256];
    size_t p = 0;
    p = append_u64(out, p, 1); out[p++] = ' ';
    p = append_u64(out, p, proxy_rx); out[p++] = ' ';
    p = append_u64(out, p, proxy_tx); out[p++] = ' ';
    p = append_u64(out, p, http_rx); out[p++] = ' ';
    p = append_u64(out, p, http_tx); out[p++] = ' ';
    p = append_u64(out, p, TRANSFER_BODY_BYTES); out[p++] = ' ';
    p = append_u64(out, p, send_body_len); out[p++] = ' ';
    p = append_u64(out, p, truncated); out[p++] = ' ';
    p = append_str(out, p, sha_hex);
    out[p++] = '\n';
    if (write_all(1, out, p) != 0)
        return 68;
    return 0;
}

struct transfer_result {
    const char *outcome;
    uint64_t http_tx;
    uint64_t http_rx;
    uint64_t hdr_rx;
    uint64_t declared_len;
    uint64_t body_rx;
    int sha256_match;
    uint64_t elapsed_ms;
    char sha_hex[65];
};

static int find_header_end(const uint8_t *buf, size_t len, size_t *end_out) {
    if (len < 4)
        return 0;
    for (size_t i = 0; i + 3 < len; i++) {
        if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' && buf[i + 3] == '\n') {
            *end_out = i + 4;
            return 1;
        }
    }
    return 0;
}

static int parse_response_headers(const uint8_t *buf, size_t hdr_len, uint64_t *content_len_out) {
    static const char status_ok[] = "HTTP/1.1 200 OK\r\n";
    if (hdr_len < sizeof status_ok + 1 || !eq_bytes(buf, status_ok, sizeof status_ok - 1))
        return -1;
    size_t pos = sizeof status_ok - 1;
    int cl_seen = 0;
    uint64_t cl_val = 0;
    while (pos < hdr_len) {
        size_t line_start = pos;
        while (pos + 1 < hdr_len && !(buf[pos] == '\r' && buf[pos + 1] == '\n'))
            pos++;
        if (pos + 1 >= hdr_len)
            return -1;
        size_t line_len = pos - line_start;
        pos += 2;
        if (line_len == 0) {
            if (pos != hdr_len || !cl_seen)
                return -1;
            *content_len_out = cl_val;
            return 0;
        }
        static const char cl_prefix[] = "Content-Length:";
        if (line_len >= sizeof cl_prefix - 1 &&
            eq_bytes(buf + line_start, cl_prefix, sizeof cl_prefix - 1)) {
            if (cl_seen)
                return -1;
            size_t k = line_start + sizeof cl_prefix - 1;
            size_t line_end = line_start + line_len;
            while (k < line_end && buf[k] == ' ')
                k++;
            if (k == line_end)
                return -1;
            uint64_t val = 0;
            for (; k < line_end; k++) {
                if (buf[k] < '0' || buf[k] > '9')
                    return -1;
                if (val > 1000000000ULL)
                    return -1;
                val = val * 10u + (uint64_t)(buf[k] - '0');
            }
            cl_val = val;
            cl_seen = 1;
        }
    }
    return -1;
}

static int run_http_download(const char *stage_path, const char expected_hex[SHA256_HEX_LEN],
                             struct transfer_result *res) {
    memset(res, 0, sizeof *res);
    res->outcome = "error";

    char req[128];
    size_t rpos = append_str(req, 0, "GET ");
    rpos = append_str(req, rpos, stage_path);
    rpos = append_str(req, rpos, " HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n");
    res->http_tx = (uint64_t)rpos;

    uint64_t start_ms = monotonic_ms();
    uint64_t deadline_ms = start_ms + TRANSFER_DEADLINE_MS;

    long fd = sys_socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
    if (fd < 0)
        return -1;

    long cr = sys_connect((int)fd, TARGET_192_0_2_1_80, 16);
    if (cr == -EINPROGRESS) {
        uint64_t now = monotonic_ms();
        if (now >= deadline_ms) {
            sys_close((int)fd);
            res->outcome = "timeout";
            res->elapsed_ms = now - start_ms;
            return 0;
        }
        short rev = 0;
        int pr = poll_one((int)fd, POLLOUT, (int)(deadline_ms - now), &rev);
        if (pr == 0) {
            sys_close((int)fd);
            res->outcome = "timeout";
            res->elapsed_ms = monotonic_ms() - start_ms;
            return 0;
        }
        if (pr < 0) {
            sys_close((int)fd);
            return -1;
        }
        int so_err = -1;
        uint32_t slen = sizeof so_err;
        if (sys_getsockopt((int)fd, SOL_SOCKET, SO_ERROR, &so_err, &slen) < 0 || so_err != 0) {
            sys_close((int)fd);
            return -1;
        }
    } else if (cr < 0) {
        sys_close((int)fd);
        return -1;
    }

    if (send_all_deadline((int)fd, req, rpos, deadline_ms) != 0) {
        sys_close((int)fd);
        uint64_t now = monotonic_ms();
        res->outcome = (now >= deadline_ms) ? "timeout" : "error";
        res->elapsed_ms = now - start_ms;
        return 0;
    }

    struct sha256_ctx sha;
    sha256_init(&sha);

    uint8_t hdr_buf[4096];
    size_t hdr_fill = 0;
    size_t hdr_end = 0;
    int got_headers = 0;
    int timed_out = 0;
    int proto_err = 0;
    int eof = 0;

    while (!got_headers && !timed_out && !proto_err && !eof) {
        uint64_t now = monotonic_ms();
        if (now >= deadline_ms) {
            timed_out = 1;
            break;
        }
        short rev = 0;
        int pr = poll_one((int)fd, POLLIN, (int)(deadline_ms - now), &rev);
        if (pr == 0) {
            timed_out = 1;
            break;
        }
        if (pr < 0) {
            proto_err = 1;
            break;
        }
        while (hdr_fill < sizeof hdr_buf) {
            long r = sys_read((int)fd, hdr_buf + hdr_fill, sizeof hdr_buf - hdr_fill);
            if (r == -EINTR)
                continue;
            if (r == -EAGAIN)
                break;
            if (r == 0) {
                eof = 1;
                break;
            }
            if (r < 0) {
                proto_err = 1;
                break;
            }
            hdr_fill += (size_t)r;
            if (find_header_end(hdr_buf, hdr_fill, &hdr_end)) {
                got_headers = 1;
                break;
            }
        }
        if (!got_headers && !eof && !proto_err && hdr_fill == sizeof hdr_buf)
            proto_err = 1;
    }

    if (got_headers) {
        uint64_t declared = 0;
        if (parse_response_headers(hdr_buf, hdr_end, &declared) != 0 || declared != TRANSFER_BODY_BYTES) {
            proto_err = 1;
        } else {
            res->hdr_rx = (uint64_t)hdr_end;
            res->declared_len = declared;
            size_t tail = hdr_fill - hdr_end;
            if (tail > 0) {
                if ((uint64_t)tail > declared) {
                    proto_err = 1;
                } else {
                    sha256_update(&sha, hdr_buf + hdr_end, tail);
                    res->body_rx += (uint64_t)tail;
                }
            }
        }
    }

    uint8_t io_buf[4096];
    while (got_headers && !timed_out && !proto_err && !eof) {
        uint64_t now = monotonic_ms();
        if (now >= deadline_ms) {
            timed_out = 1;
            break;
        }
        short rev = 0;
        int pr = poll_one((int)fd, POLLIN, (int)(deadline_ms - now), &rev);
        if (pr == 0) {
            timed_out = 1;
            break;
        }
        if (pr < 0) {
            proto_err = 1;
            break;
        }
        for (;;) {
            long r = sys_read((int)fd, io_buf, sizeof io_buf);
            if (r == -EINTR)
                continue;
            if (r == -EAGAIN)
                break;
            if (r == 0) {
                eof = 1;
                break;
            }
            if (r < 0) {
                proto_err = 1;
                break;
            }
            if (res->body_rx + (uint64_t)r > res->declared_len) {
                proto_err = 1;
                break;
            }
            sha256_update(&sha, io_buf, (size_t)r);
            res->body_rx += (uint64_t)r;
        }
    }

    uint64_t end_ms = monotonic_ms();
    sys_close((int)fd);

    if (end_ms < start_ms)
        return -1;
    res->elapsed_ms = end_ms - start_ms;
    res->http_rx = res->hdr_rx + res->body_rx;
    sha256_final_hex(&sha, res->sha_hex);
    res->sha256_match = (got_headers && !proto_err && res->body_rx == res->declared_len &&
                         eq_bytes(res->sha_hex, expected_hex, SHA256_HEX_LEN)) ? 1 : 0;

    if (timed_out || res->elapsed_ms > TRANSFER_DEADLINE_MS)
        res->outcome = "timeout";
    else if (proto_err || !got_headers || !eof)
        res->outcome = "error";
    else if (res->body_rx < res->declared_len)
        res->outcome = "truncated";
    else if (res->body_rx != res->declared_len)
        res->outcome = "error";
    else if (!res->sha256_match)
        res->outcome = "corrupted";
    else
        res->outcome = "completed";
    return 0;
}

static int cmd_client(const char *stage_path, const char *expected_outcome, int expect_match, int fail_rc) {
    uint8_t expected_hex[SHA256_HEX_LEN];
    if (read_fixed_file("/run/pwb/transfer-expected-sha256", expected_hex, SHA256_HEX_LEN) != 0)
        return fail_rc;

    struct transfer_result res;
    if (run_http_download(stage_path, (const char *)expected_hex, &res) != 0)
        return fail_rc;

    char out[256];
    size_t p = 0;
    p = append_str(out, p, res.outcome); out[p++] = ' ';
    p = append_u64(out, p, res.http_tx); out[p++] = ' ';
    p = append_u64(out, p, res.http_rx); out[p++] = ' ';
    p = append_u64(out, p, res.hdr_rx); out[p++] = ' ';
    p = append_u64(out, p, res.declared_len); out[p++] = ' ';
    p = append_u64(out, p, res.body_rx); out[p++] = ' ';
    p = append_u64(out, p, (uint64_t)res.sha256_match); out[p++] = ' ';
    p = append_u64(out, p, res.elapsed_ms); out[p++] = ' ';
    p = append_str(out, p, res.sha_hex);
    out[p++] = '\n';
    if (write_all(1, out, p) != 0)
        return fail_rc;

    size_t exp_len = str_len(expected_outcome);
    if (str_len(res.outcome) != exp_len || !eq_bytes(res.outcome, expected_outcome, exp_len))
        return fail_rc;
    if (res.sha256_match != expect_match)
        return fail_rc;
    return 0;
}

_Noreturn void _start(void) {
    if (sys_getppid() != 1 ||
        sys_faccessat(AT_FDCWD, "/run/pwb/transfer-check-lab", 0) != 0 ||
        sys_faccessat(AT_FDCWD, "/run/pwb/nonce", 0) != 0)
        sys_exit(64);

    char cmd[32];
    long n = sys_read(0, cmd, sizeof cmd);
    if (n <= 0 || n >= (long)sizeof cmd)
        sys_exit(64);
    if (cmd[n - 1] == '\n')
        n--;

#define IS(s) ((size_t)n == sizeof(s) - 1 && eq_bytes(cmd, s, sizeof(s) - 1))
    if (IS("direct-probe"))
        sys_exit(cmd_direct_probe());
    if (IS("responder-full"))
        sys_exit(cmd_responder("/full", TRANSFER_BODY_BYTES, 0));
    if (IS("responder-cutoff"))
        sys_exit(cmd_responder("/cutoff", TRANSFER_CUTOFF_BYTES, 0));
    if (IS("responder-corrupt"))
        sys_exit(cmd_responder("/corrupt", TRANSFER_BODY_BYTES, 1));
    if (IS("responder-recovery"))
        sys_exit(cmd_responder("/recovery", TRANSFER_BODY_BYTES, 0));
    if (IS("client-full"))
        sys_exit(cmd_client("/full", "completed", 1, 71));
    if (IS("client-cutoff"))
        sys_exit(cmd_client("/cutoff", "truncated", 0, 72));
    if (IS("client-corrupt"))
        sys_exit(cmd_client("/corrupt", "corrupted", 0, 73));
    if (IS("client-recovery"))
        sys_exit(cmd_client("/recovery", "completed", 1, 74));
    sys_exit(64);
#undef IS
}
