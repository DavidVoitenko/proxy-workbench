/* Guest-only static AArch64 helper for the isolated --udp-check experiment.
 * Uses raw Linux AArch64 syscalls with no host sysroot, libc, or dynamic linker.
 * Binds only 127.0.0.1:19884 (or 127.0.0.1:0) and exchanges fixed 20-byte tags
 * only with 192.0.2.1:19443 inside the NIC-less disposable guest.
 */

typedef unsigned long size_t;
typedef long ssize_t;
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
    SYS_getppid = 173,
    SYS_socket = 198,
    SYS_bind = 200,
    SYS_listen = 201,
    SYS_accept = 202,
    SYS_getsockname = 204,
    SYS_sendto = 206,
    SYS_recvfrom = 207,
    SYS_setsockopt = 208,
};

enum {
    AT_FDCWD = -100,
    O_RDONLY = 0,
    AF_INET = 2,
    SOCK_STREAM = 1,
    SOCK_DGRAM = 2,
    SOL_SOCKET = 1,
    SO_REUSEADDR = 2,
    POLLIN = 0x0001,
    POLLERR = 0x0008,
    POLLHUP = 0x0010,
    EINTR = 4,
    ENETUNREACH = 101,
    EHOSTUNREACH = 113,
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
static long sys_socket(int dom, int type, int proto) { return sc3(SYS_socket, dom, type, proto); }
static long sys_bind(int fd, const void *addr, uint32_t len) { return sc3(SYS_bind, fd, (long)addr, len); }
static long sys_listen(int fd, int backlog) { return sc2(SYS_listen, fd, backlog); }
static long sys_accept(int fd, void *addr, uint32_t *len) { return sc4(SYS_accept, fd, (long)addr, (long)len, 0); }
static long sys_getsockname(int fd, void *addr, uint32_t *len) { return sc3(SYS_getsockname, fd, (long)addr, (long)len); }
static long sys_sendto(int fd, const void *buf, size_t len, int flags, const void *addr, uint32_t alen) {
    return sc6(SYS_sendto, fd, (long)buf, (long)len, flags, (long)addr, alen);
}
static long sys_recvfrom(int fd, void *buf, size_t len, int flags, void *addr, uint32_t *alen) {
    return sc6(SYS_recvfrom, fd, (long)buf, (long)len, flags, (long)addr, (long)alen);
}
static long sys_setsockopt(int fd, int lvl, int opt, const void *val, uint32_t len) {
    return sc5(SYS_setsockopt, fd, lvl, opt, (long)val, len);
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

static void copy_bytes(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0; i < n; i++)
        d[i] = s[i];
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

static void write_str(const char *s) {
    size_t n = 0;
    while (s[n] != '\0')
        n++;
    (void)write_all(1, s, n);
}

static void write_uint_line(const uint32_t *vals, size_t count) {
    char out[256];
    size_t pos = 0;
    for (size_t i = 0; i < count; i++) {
        uint32_t v = vals[i];
        char digits[16];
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
            out[pos++] = digits[--d];
        out[pos++] = (i + 1 == count) ? '\n' : ' ';
    }
    (void)write_all(1, out, pos);
}

static int poll_one(int fd, short events, int timeout_ms, short *revents) {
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

static int read_exact_timeout(int fd, uint8_t *buf, size_t n, int timeout_ms) {
    size_t off = 0;
    while (off < n) {
        short rev = 0;
        int pr = poll_one(fd, POLLIN, timeout_ms, &rev);
        if (pr <= 0)
            return -1;
        long r = sys_read(fd, buf + off, n - off);
        if (r == -EINTR)
            continue;
        if (r <= 0)
            return -1;
        off += (size_t)r;
    }
    return 0;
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

/* Fixed guest-only addresses (little-endian Linux arm64 sockaddr_in). */
static const uint8_t TARGET_192_0_2_1_19443[16] = {
    AF_INET, 0, 0x4b, 0xf3, 192, 0, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0
};
static const uint8_t STUB_127_0_0_1_19884[16] = {
    AF_INET, 0, 0x4d, 0xac, 127, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0
};
static const uint8_t LOOPBACK_ANYPORT[16] = {
    AF_INET, 0, 0, 0, 127, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0
};
static const uint8_t SOCKS_UDP_PREFIX[10] = {
    0x00, 0x00, 0x00, 0x01, 192, 0, 2, 1, 0x4b, 0xf3
};

static int is_loopback_v4(const uint8_t *sa, uint32_t len) {
    return len == 16 && sa[0] == AF_INET && sa[1] == 0 &&
           sa[4] == 127 && sa[5] == 0 && sa[6] == 0 && sa[7] == 1 &&
           (sa[2] != 0 || sa[3] != 0);
}

static int bind_stub_listener(void) {
    long lfd = sys_socket(AF_INET, SOCK_STREAM, 0);
    if (lfd < 0)
        return -1;
    int one = 1;
    (void)sys_setsockopt((int)lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (sys_bind((int)lfd, STUB_127_0_0_1_19884, 16) < 0 || sys_listen((int)lfd, 1) < 0) {
        sys_close((int)lfd);
        return -1;
    }
    return (int)lfd;
}

static int cmd_direct_probe(void) {
    static const char msg[] = "pwb-direct-probe";
    long fd = sys_socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 42;
    long sent = sys_sendto((int)fd, msg, sizeof msg - 1, 0, TARGET_192_0_2_1_19443, 16);
    sys_close((int)fd);
    if (sent == -ENETUNREACH || sent == -EHOSTUNREACH) {
        write_str("unreachable\n");
        return 0;
    }
    return (sent >= 0) ? 41 : 42;
}

static int cmd_client_send_only(const char *tag_path, int unexpected_rc) {
    uint8_t tag[20];
    if (read_fixed_file(tag_path, tag, 20) != 0)
        return 50;
    long fd = sys_socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 50;
    long sent = sys_sendto((int)fd, tag, 20, 0, TARGET_192_0_2_1_19443, 16);
    if (sent != 20) {
        sys_close((int)fd);
        return 50;
    }
    short rev = 0;
    int pr = poll_one((int)fd, POLLIN, 1500, &rev);
    sys_close((int)fd);
    if (pr != 0)
        return unexpected_rc;
    uint32_t out[4] = {20, 0, 0, 0};
    write_uint_line(out, 4);
    return 0;
}

static int cmd_client_ok(void) {
    uint8_t req[20], rsp[20], got[64];
    if (read_fixed_file("/run/pwb/udp-tag-req", req, 20) != 0 ||
        read_fixed_file("/run/pwb/udp-tag-rsp", rsp, 20) != 0)
        return 53;
    long fd = sys_socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 53;
    long sent = sys_sendto((int)fd, req, 20, 0, TARGET_192_0_2_1_19443, 16);
    if (sent != 20) {
        sys_close((int)fd);
        return 53;
    }
    short rev = 0;
    int pr = poll_one((int)fd, POLLIN, 4000, &rev);
    if (pr <= 0 || !(rev & POLLIN)) {
        sys_close((int)fd);
        return 54;
    }
    uint8_t peer[16];
    uint32_t peerlen = sizeof peer;
    long n = sys_recvfrom((int)fd, got, sizeof got, 0, peer, &peerlen);
    sys_close((int)fd);
    if (n <= 0)
        return 55;
    int peer_match = (peerlen == 16 && eq_bytes(peer, TARGET_192_0_2_1_19443, 8)) ? 1 : 0;
    int tag_match = (n == 20 && eq_bytes(got, rsp, 20)) ? 1 : 0;
    if (!peer_match || !tag_match)
        return 56;
    uint32_t out[4] = {20, (uint32_t)n, (uint32_t)peer_match, (uint32_t)tag_match};
    write_uint_line(out, 4);
    return 0;
}

static int cmd_stub_idle(void) {
    int lfd = bind_stub_listener();
    if (lfd < 0)
        return 60;
    short rev = 0;
    int pr = poll_one(lfd, POLLIN, 2200, &rev);
    sys_close(lfd);
    if (pr != 0)
        return 61;
    uint32_t out[10] = {0};
    write_uint_line(out, 10);
    return 0;
}

static int accept_and_auth_udp_associate(const uint8_t auth_good[42], int *cfd_out, uint32_t *rx_out, uint32_t *tx_out) {
    int lfd = bind_stub_listener();
    if (lfd < 0)
        return 60;
    short rev = 0;
    int pr = poll_one(lfd, POLLIN, 6000, &rev);
    if (pr <= 0 || !(rev & POLLIN)) {
        sys_close(lfd);
        return 60;
    }
    uint8_t peer[16];
    uint32_t peerlen = sizeof peer;
    long cfd = sys_accept(lfd, peer, &peerlen);
    sys_close(lfd);
    if (cfd < 0 || !is_loopback_v4(peer, peerlen)) {
        if (cfd >= 0)
            sys_close((int)cfd);
        return 60;
    }

    uint32_t tcp_rx = 0, tcp_tx = 0;
    uint8_t hdr[2], methods[4];
    if (read_exact_timeout((int)cfd, hdr, 2, 3000) != 0 || hdr[0] != 0x05 || hdr[1] < 1 || hdr[1] > 4) {
        sys_close((int)cfd);
        return 61;
    }
    if (read_exact_timeout((int)cfd, methods, hdr[1], 3000) != 0) {
        sys_close((int)cfd);
        return 61;
    }
    tcp_rx += 2U + hdr[1];
    int has_userpass = 0;
    for (uint8_t i = 0; i < hdr[1]; i++) {
        if (methods[i] == 0x02)
            has_userpass = 1;
    }
    if (!has_userpass) {
        static const uint8_t no_method[2] = {0x05, 0xff};
        (void)write_all((int)cfd, no_method, 2);
        sys_close((int)cfd);
        return 61;
    }
    static const uint8_t choose_userpass[2] = {0x05, 0x02};
    if (write_all((int)cfd, choose_userpass, 2) != 0) {
        sys_close((int)cfd);
        return 61;
    }
    tcp_tx += 2;

    uint8_t auth_frame[42];
    if (read_exact_timeout((int)cfd, auth_frame, 42, 3000) != 0) {
        sys_close((int)cfd);
        return 62;
    }
    tcp_rx += 42;
    if (!eq_bytes(auth_frame, auth_good, 42)) {
        static const uint8_t auth_fail[2] = {0x01, 0x01};
        (void)write_all((int)cfd, auth_fail, 2);
        sys_close((int)cfd);
        return 62;
    }
    static const uint8_t auth_ok[2] = {0x01, 0x00};
    if (write_all((int)cfd, auth_ok, 2) != 0) {
        sys_close((int)cfd);
        return 62;
    }
    tcp_tx += 2;

    uint8_t req_hdr[4], req_tail[18];
    if (read_exact_timeout((int)cfd, req_hdr, 4, 3000) != 0 ||
        req_hdr[0] != 0x05 || req_hdr[1] != 0x03 || req_hdr[2] != 0x00) {
        sys_close((int)cfd);
        return 63;
    }
    size_t tail_len = 0;
    if (req_hdr[3] == 0x01)
        tail_len = 6;
    else if (req_hdr[3] == 0x04)
        tail_len = 18;
    else {
        sys_close((int)cfd);
        return 63;
    }
    if (read_exact_timeout((int)cfd, req_tail, tail_len, 3000) != 0) {
        sys_close((int)cfd);
        return 63;
    }
    tcp_rx += (uint32_t)(4 + tail_len);

    *cfd_out = (int)cfd;
    *rx_out = tcp_rx;
    *tx_out = tcp_tx;
    return 0;
}

static int cmd_stub_refuse(void) {
    uint8_t auth_good[42];
    if (read_fixed_file("/run/pwb/auth-good-bin", auth_good, 42) != 0)
        return 60;
    int cfd = -1;
    uint32_t tcp_rx = 0, tcp_tx = 0;
    int rc = accept_and_auth_udp_associate(auth_good, &cfd, &tcp_rx, &tcp_tx);
    if (rc != 0)
        return rc;
    static const uint8_t reply_refuse[10] = {0x05, 0x07, 0x00, 0x01, 0, 0, 0, 0, 0, 0};
    if (write_all(cfd, reply_refuse, 10) != 0) {
        sys_close(cfd);
        return 64;
    }
    tcp_tx += 10;
    sys_close(cfd);
    uint32_t out[10] = {1, tcp_rx, tcp_tx, 7, 0, 0, 0, 0, 0, 0};
    write_uint_line(out, 10);
    return 0;
}

static int cmd_stub_allow(void) {
    uint8_t auth_good[42], req[20], rsp[20];
    if (read_fixed_file("/run/pwb/auth-good-bin", auth_good, 42) != 0 ||
        read_fixed_file("/run/pwb/udp-tag-req", req, 20) != 0 ||
        read_fixed_file("/run/pwb/udp-tag-rsp", rsp, 20) != 0)
        return 60;
    int cfd = -1;
    uint32_t tcp_rx = 0, tcp_tx = 0;
    int rc = accept_and_auth_udp_associate(auth_good, &cfd, &tcp_rx, &tcp_tx);
    if (rc != 0)
        return rc;

    long ufd = sys_socket(AF_INET, SOCK_DGRAM, 0);
    if (ufd < 0) {
        sys_close(cfd);
        return 65;
    }
    uint8_t ubind[16];
    uint32_t ubind_len = sizeof ubind;
    if (sys_bind((int)ufd, LOOPBACK_ANYPORT, 16) < 0 ||
        sys_getsockname((int)ufd, ubind, &ubind_len) < 0 ||
        !is_loopback_v4(ubind, ubind_len)) {
        sys_close((int)ufd);
        sys_close(cfd);
        return 65;
    }

    uint8_t reply_ok[10] = {0x05, 0x00, 0x00, 0x01, 127, 0, 0, 1, ubind[2], ubind[3]};
    if (write_all(cfd, reply_ok, 10) != 0) {
        sys_close((int)ufd);
        sys_close(cfd);
        return 65;
    }
    tcp_tx += 10;

    struct pollfd pfds[2] = {
        {(int)ufd, POLLIN, 0},
        {cfd, POLLERR | POLLHUP, 0},
    };
    int ready = 0;
    struct timespec ts = {6, 0};
    for (int tries = 0; tries < 8; tries++) {
        long r = sys_ppoll(pfds, 2, &ts);
        if (r == -EINTR)
            continue;
        ready = (r > 0 && (pfds[0].revents & POLLIN)) ? 1 : 0;
        break;
    }
    if (!ready) {
        sys_close((int)ufd);
        sys_close(cfd);
        return 66;
    }

    uint8_t ubuf[128], upeer[16];
    uint32_t upeer_len = sizeof upeer;
    long wn = sys_recvfrom((int)ufd, ubuf, sizeof ubuf, 0, upeer, &upeer_len);
    if (wn != 30 || !is_loopback_v4(upeer, upeer_len)) {
        sys_close((int)ufd);
        sys_close(cfd);
        return 67;
    }
    int target_match = eq_bytes(ubuf, SOCKS_UDP_PREFIX, 10) ? 1 : 0;
    int tag_match = eq_bytes(ubuf + 10, req, 20) ? 1 : 0;
    if (!target_match || !tag_match) {
        sys_close((int)ufd);
        sys_close(cfd);
        return 68;
    }

    uint8_t wire_rsp[30];
    copy_bytes(wire_rsp, SOCKS_UDP_PREFIX, 10);
    copy_bytes(wire_rsp + 10, rsp, 20);
    long wsent = sys_sendto((int)ufd, wire_rsp, 30, 0, upeer, upeer_len);
    if (wsent != 30) {
        sys_close((int)ufd);
        sys_close(cfd);
        return 69;
    }

    /* Keep TCP control open briefly so core relays the UDP response over TUN before teardown. */
    short crev = 0;
    (void)poll_one(cfd, POLLERR | POLLHUP, 350, &crev);
    sys_close((int)ufd);
    sys_close(cfd);

    uint32_t out[10] = {1, tcp_rx, tcp_tx, 0, 20, 20, 30, 30, (uint32_t)target_match, (uint32_t)tag_match};
    write_uint_line(out, 10);
    return 0;
}

_Noreturn void _start(void) {
    if (sys_getppid() != 1 ||
        sys_faccessat(AT_FDCWD, "/run/pwb/udp-check-lab", 0) != 0 ||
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
    if (IS("client-disabled"))
        sys_exit(cmd_client_send_only("/run/pwb/udp-tag-disabled", 51));
    if (IS("client-refuse"))
        sys_exit(cmd_client_send_only("/run/pwb/udp-tag-refuse", 52));
    if (IS("client-ok"))
        sys_exit(cmd_client_ok());
    if (IS("stub-idle"))
        sys_exit(cmd_stub_idle());
    if (IS("stub-refuse"))
        sys_exit(cmd_stub_refuse());
    if (IS("stub-allow"))
        sys_exit(cmd_stub_allow());
    sys_exit(64);
#undef IS
}
