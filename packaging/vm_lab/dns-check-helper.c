/* Guest-only static AArch64 helper for the isolated --dns-check experiment.
 * Uses raw Linux AArch64 syscalls with no host sysroot, libc, or dynamic linker.
 * Exchanges synthetic .invalid DNS packets only with 192.0.2.53:53 or [2001:db8::53]:53 (client)
 * and 127.0.0.1:19888 (stub) inside the NIC-less disposable guest.
 */

typedef unsigned long size_t;
typedef long ssize_t;
typedef unsigned int uint32_t;
typedef unsigned short uint16_t;
typedef unsigned char uint8_t;

enum {
    SYS_faccessat = 48,
    SYS_close = 57,
    SYS_read = 63,
    SYS_write = 64,
    SYS_ppoll = 73,
    SYS_exit_group = 94,
    SYS_getppid = 173,
    SYS_socket = 198,
    SYS_bind = 200,
    SYS_sendto = 206,
    SYS_recvfrom = 207,
    SYS_setsockopt = 208,
};

enum {
    AT_FDCWD = -100,
    AF_INET = 2,
    AF_INET6 = 10,
    SOCK_DGRAM = 2,
    SOL_SOCKET = 1,
    SO_REUSEADDR = 2,
    POLLIN = 0x0001,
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
static long sys_close(int fd) { return sc2(SYS_close, fd, 0); }
static long sys_read(int fd, void *buf, size_t n) { return sc3(SYS_read, fd, (long)buf, (long)n); }
static long sys_write(int fd, const void *buf, size_t n) { return sc3(SYS_write, fd, (long)buf, (long)n); }
static long sys_ppoll(struct pollfd *fds, size_t nfds, const struct timespec *ts) {
    return sc5(SYS_ppoll, (long)fds, (long)nfds, (long)ts, 0, 8);
}
static long sys_socket(int dom, int type, int proto) { return sc3(SYS_socket, dom, type, proto); }
static long sys_bind(int fd, const void *addr, uint32_t len) { return sc3(SYS_bind, fd, (long)addr, len); }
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

static uint16_t read_u16be(const uint8_t *p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

/* Fixed guest-only addresses (little-endian Linux arm64 sockaddr_in). */
static const uint8_t TARGET_DNS_192_0_2_53[16] = {
    AF_INET, 0, 0x00, 0x35, 192, 0, 2, 53, 0, 0, 0, 0, 0, 0, 0, 0
};
/* sockaddr_in6 with no flow label or interface scope. */
static const uint8_t TARGET_DNS_V6[28] = {
    AF_INET6, 0, 0, 53, 0, 0, 0, 0,
    0x20, 0x01, 0x0d, 0xb8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x53,
    0, 0, 0, 0
};
static int use_v6;

static long send_question(long fd, const uint8_t *query, size_t len) {
    return sys_sendto((int)fd, query, len, 0,
                      use_v6 ? TARGET_DNS_V6 : TARGET_DNS_192_0_2_53,
                      use_v6 ? sizeof TARGET_DNS_V6 : sizeof TARGET_DNS_192_0_2_53);
}

static int is_target(const uint8_t *peer, uint32_t len) {
    if (use_v6)
        return len == sizeof TARGET_DNS_V6 && eq_bytes(peer, TARGET_DNS_V6, 4)
               && eq_bytes(peer + 8, TARGET_DNS_V6 + 8, 20);
    return len == sizeof TARGET_DNS_192_0_2_53 && eq_bytes(peer, TARGET_DNS_192_0_2_53, 8);
}

static const uint8_t STUB_DNS_127_0_0_1_19888[16] = {
    AF_INET, 0, 0x4d, 0xb0, 127, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0
};

/* Synthetic .invalid wire QNAMEs and RFC 5737 TEST-NET-2 IPv4 addresses. */
static const uint8_t QNAME_BEFORE[24] = "\006before\003dns\003pwb\007invalid";
static const uint8_t QNAME_CHILD[] = "\005child\006before\003dns\003pwb\007invalid";
static const uint8_t QNAME_DOWN[22] = "\004down\003dns\003pwb\007invalid";
static const uint8_t QNAME_WRONG[23] = "\005wrong\003dns\003pwb\007invalid";
static const uint8_t QNAME_RESTORE[25] = "\007restore\003dns\003pwb\007invalid";

static const uint8_t IP_EXPECTED_BEFORE[4] = {198, 51, 100, 53};
static const uint8_t IP_WRONG_ANSWER[4] = {198, 51, 100, 99};
static const uint8_t IP_EXPECTED_RESTORE[4] = {198, 51, 100, 54};

static int is_loopback_v4(const uint8_t *sa, uint32_t len) {
    return len == 16 && sa[0] == AF_INET && sa[1] == 0 &&
           sa[4] == 127 && sa[5] == 0 && sa[6] == 0 && sa[7] == 1 &&
           (sa[2] != 0 || sa[3] != 0);
}

static uint8_t lower_ascii(uint8_t c) {
    if (c >= 'A' && c <= 'Z')
        return (uint8_t)(c + ('a' - 'A'));
    return c;
}

/* Case-insensitive comparison of an uncompressed wire QNAME against expected wire QNAME. */
static int match_wire_qname(const uint8_t *pkt, size_t pkt_len, size_t offset,
                            const uint8_t *expected, size_t expected_len) {
    if (expected_len == 0 || offset + expected_len > pkt_len)
        return 0;
    size_t pos = 0;
    while (pos < expected_len) {
        uint8_t len = pkt[offset + pos];
        uint8_t elen = expected[pos];
        if (len != elen || len >= 64)
            return 0;
        pos++;
        if (len == 0)
            return pos == expected_len;
        if (pos + len > expected_len)
            return 0;
        for (uint8_t i = 0; i < len; i++) {
            if (lower_ascii(pkt[offset + pos + i]) != lower_ascii(expected[pos + i]))
                return 0;
        }
        pos += len;
    }
    return 0;
}

/* Safely skip a DNS wire name (labels or compression pointer) with bounds checking. */
static int skip_dns_name(const uint8_t *pkt, size_t pkt_len, size_t offset, size_t *next_offset) {
    size_t cur = offset;
    size_t hops = 0;
    int jumped = 0;
    size_t end_pos = 0;
    while (cur < pkt_len && hops < pkt_len) {
        uint8_t tag = pkt[cur];
        if (tag == 0) {
            if (!jumped)
                end_pos = cur + 1;
            *next_offset = end_pos;
            return 0;
        }
        if ((tag & 0xc0U) == 0xc0U) {
            if (cur + 1 >= pkt_len)
                return -1;
            uint16_t ptr = (uint16_t)(((uint16_t)(tag & 0x3fU) << 8) | pkt[cur + 1]);
            if (ptr >= pkt_len)
                return -1;
            if (!jumped) {
                end_pos = cur + 2;
                jumped = 1;
            }
            cur = ptr;
            hops++;
            continue;
        }
        if (tag >= 64)
            return -1;
        if (cur + 1 + tag >= pkt_len)
            return -1;
        cur += 1 + tag;
        hops++;
    }
    return -1;
}

static size_t build_dns_query(uint8_t *out, uint16_t txid, const uint8_t *qname, size_t qname_len) {
    out[0] = (uint8_t)(txid >> 8);
    out[1] = (uint8_t)(txid & 0xff);
    out[2] = 0x01; /* RD=1 */
    out[3] = 0x00;
    out[4] = 0x00;
    out[5] = 0x01; /* QDCOUNT=1 */
    out[6] = 0x00;
    out[7] = 0x00; /* ANCOUNT=0 */
    out[8] = 0x00;
    out[9] = 0x00; /* NSCOUNT=0 */
    out[10] = 0x00;
    out[11] = 0x00; /* ARCOUNT=0 */
    copy_bytes(out + 12, qname, qname_len);
    size_t tail = 12 + qname_len;
    out[tail] = 0x00;
    out[tail + 1] = 0x01; /* QTYPE=A */
    out[tail + 2] = 0x00;
    out[tail + 3] = 0x01; /* QCLASS=IN */
    return tail + 4;
}

static int cmd_direct_probe(void) {
    uint8_t pkt[64];
    size_t len = build_dns_query(pkt, 0x5051, QNAME_BEFORE, sizeof QNAME_BEFORE);
    long fd = sys_socket(use_v6 ? AF_INET6 : AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 42;
    long sent = send_question(fd, pkt, len);
    sys_close((int)fd);
    if (sent == -ENETUNREACH || sent == -EHOSTUNREACH) {
        write_str("unreachable\n");
        return 0;
    }
    return (sent >= 0) ? 41 : 42;
}

static int run_stub(const uint8_t *qname, size_t qname_len, const uint8_t answer_ip[4]) {
    long ufd = sys_socket(AF_INET, SOCK_DGRAM, 0);
    if (ufd < 0)
        return 60;
    int one = 1;
    (void)sys_setsockopt((int)ufd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (sys_bind((int)ufd, STUB_DNS_127_0_0_1_19888, 16) < 0) {
        sys_close((int)ufd);
        return 60;
    }
    short rev = 0;
    int pr = poll_one((int)ufd, POLLIN, 6000, &rev);
    if (pr <= 0 || !(rev & POLLIN)) {
        sys_close((int)ufd);
        return 61;
    }
    uint8_t req[512], peer[16];
    uint32_t peer_len = sizeof peer;
    long n = sys_recvfrom((int)ufd, req, sizeof req, 0, peer, &peer_len);
    size_t min_len = 12 + qname_len + 4;
    if (n < (long)min_len || n > 512 || !is_loopback_v4(peer, peer_len)) {
        sys_close((int)ufd);
        return 62;
    }
    /* Require standard query (QR=0, OPCODE=0), QDCOUNT=1, ANCOUNT=0, NSCOUNT=0, ARCOUNT<=1. */
    if ((req[2] & 0xf8U) != 0 ||
        read_u16be(req + 4) != 1 ||
        read_u16be(req + 6) != 0 ||
        read_u16be(req + 8) != 0 ||
        read_u16be(req + 10) > 1) {
        sys_close((int)ufd);
        return 63;
    }
    if (!match_wire_qname(req, (size_t)n, 12, qname, qname_len) ||
        read_u16be(req + 12 + qname_len) != 1 ||
        read_u16be(req + 12 + qname_len + 2) != 1) {
        sys_close((int)ufd);
        return 64;
    }

    uint8_t rsp[128];
    size_t q_bytes = qname_len + 4;
    size_t rsp_len = 12 + q_bytes + 16;
    if (rsp_len > sizeof rsp) {
        sys_close((int)ufd);
        return 65;
    }
    rsp[0] = req[0];
    rsp[1] = req[1];
    rsp[2] = 0x81; /* QR=1, RD=1 */
    rsp[3] = 0x80; /* RA=1, RCODE=0 */
    rsp[4] = 0x00;
    rsp[5] = 0x01; /* QDCOUNT=1 */
    rsp[6] = 0x00;
    rsp[7] = 0x01; /* ANCOUNT=1 */
    rsp[8] = 0x00;
    rsp[9] = 0x00; /* NSCOUNT=0 */
    rsp[10] = 0x00;
    rsp[11] = 0x00; /* ARCOUNT=0 */
    copy_bytes(rsp + 12, req + 12, q_bytes);

    size_t aoff = 12 + q_bytes;
    rsp[aoff + 0] = 0xc0;
    rsp[aoff + 1] = 0x0c; /* Pointer to offset 12 */
    rsp[aoff + 2] = 0x00;
    rsp[aoff + 3] = 0x01; /* TYPE=A */
    rsp[aoff + 4] = 0x00;
    rsp[aoff + 5] = 0x01; /* CLASS=IN */
    rsp[aoff + 6] = 0x00;
    rsp[aoff + 7] = 0x00;
    rsp[aoff + 8] = 0x00;
    rsp[aoff + 9] = 0x00; /* TTL=0 */
    rsp[aoff + 10] = 0x00;
    rsp[aoff + 11] = 0x04; /* RDLENGTH=4 */
    copy_bytes(rsp + aoff + 12, answer_ip, 4);

    long sent = sys_sendto((int)ufd, rsp, rsp_len, 0, peer, peer_len);
    sys_close((int)ufd);
    if (sent != (long)rsp_len)
        return 66;

    uint32_t out[4] = {1, (uint32_t)n, (uint32_t)rsp_len, 1};
    write_uint_line(out, 4);
    return 0;
}

static int parse_dns_reply(const uint8_t *buf, size_t len, uint16_t expected_txid,
                           const uint8_t *expected_qname, size_t qname_len,
                           const uint8_t expected_ip[4], const uint8_t *wrong_ip,
                           uint32_t *rcode_out, uint32_t *ancount_out,
                           uint32_t *amatch_out, uint32_t *wmatch_out) {
    if (len < 12)
        return -1;
    if (read_u16be(buf) != expected_txid)
        return -1;
    if ((buf[2] & 0x80U) == 0)
        return -1;
    if (read_u16be(buf + 4) != 1)
        return -1;
    uint16_t ancount = read_u16be(buf + 6);
    uint8_t rcode = (uint8_t)(buf[3] & 0x0fU);
    if (!match_wire_qname(buf, len, 12, expected_qname, qname_len))
        return -1;
    size_t qtail = 12 + qname_len;
    if (qtail + 4 > len || read_u16be(buf + qtail) != 1 || read_u16be(buf + qtail + 2) != 1)
        return -1;

    size_t pos = qtail + 4;
    uint32_t amatch = 0;
    uint32_t wmatch = 0;
    for (uint16_t i = 0; i < ancount; i++) {
        size_t next = 0;
        if (skip_dns_name(buf, len, pos, &next) != 0)
            return -1;
        if (next + 10 > len)
            return -1;
        uint16_t rtype = read_u16be(buf + next);
        uint16_t rclass = read_u16be(buf + next + 2);
        uint16_t rdlen = read_u16be(buf + next + 8);
        size_t rdata = next + 10;
        if (rdata + rdlen > len)
            return -1;
        if (rtype == 1 && rclass == 1 && rdlen == 4) {
            if (eq_bytes(buf + rdata, expected_ip, 4))
                amatch = 1;
            if (wrong_ip && eq_bytes(buf + rdata, wrong_ip, 4))
                wmatch = 1;
        }
        pos = rdata + rdlen;
    }

    *rcode_out = rcode;
    *ancount_out = ancount;
    *amatch_out = amatch;
    *wmatch_out = wmatch;
    return 0;
}

static int run_client_answer(uint16_t txid, const uint8_t *qname, size_t qname_len,
                             const uint8_t expected_ip[4], const uint8_t *wrong_ip,
                             int expect_wrong) {
    uint8_t query[64], rsp[512], peer[28];
    size_t qlen = build_dns_query(query, txid, qname, qname_len);
    long fd = sys_socket(use_v6 ? AF_INET6 : AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 50;
    long sent = send_question(fd, query, qlen);
    if (sent != (long)qlen) {
        sys_close((int)fd);
        return 50;
    }
    short rev = 0;
    int pr = poll_one((int)fd, POLLIN, 4000, &rev);
    if (pr <= 0 || !(rev & POLLIN)) {
        sys_close((int)fd);
        return 51;
    }
    uint32_t peer_len = sizeof peer;
    long n = sys_recvfrom((int)fd, rsp, sizeof rsp, 0, peer, &peer_len);
    sys_close((int)fd);
    if (n < 12)
        return 52;
    if (!is_target(peer, peer_len))
        return 53;

    /* The isolated SOCKS5h experiment expects one synthetic A record.
     * Its alias is allocated by the core, not known to the client up front. */
    int alias = !expected_ip;
    if (alias) {
        if (read_u16be(rsp + 8) || read_u16be(rsp + 10) || rsp[n-4] != 198 || rsp[n-3] != 19)
            return 58;
        expected_ip = rsp + n - 4;
    }
    uint32_t rcode = 0, ancount = 0, amatch = 0, wmatch = 0;
    if (parse_dns_reply(rsp, (size_t)n, txid, qname, qname_len, expected_ip, wrong_ip,
                        &rcode, &ancount, &amatch, &wmatch) != 0)
        return 54;
    if (rcode != 0 || ancount != 1)
        return 55;
    if (expect_wrong) {
        if (amatch != 0 || wmatch != 1)
            return 56;
    } else {
        if (amatch != 1 || wmatch != 0)
            return 56;
    }

    if (alias) {
        uint32_t octets[2] = {expected_ip[2], expected_ip[3]};
        write_uint_line(octets, 2);
        return 0;
    }
    uint32_t out[9] = {(uint32_t)qlen, (uint32_t)n, 1, 1, 1, rcode, ancount, amatch, wmatch};
    write_uint_line(out, 9);
    return 0;
}

static int cmd_client_down(const uint8_t *name, size_t length) {
    uint8_t query[64], rsp[512], peer[28];
    size_t qlen = build_dns_query(query, 0x5052, name, length);
    long fd = sys_socket(use_v6 ? AF_INET6 : AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 50;
    long sent = send_question(fd, query, qlen);
    if (sent != (long)qlen) {
        sys_close((int)fd);
        return 50;
    }
    short rev = 0;
    int pr = poll_one((int)fd, POLLIN, 3000, &rev);
    if (pr < 0) {
        sys_close((int)fd);
        return 51;
    }
    if (pr == 0) {
        sys_close((int)fd);
        uint32_t out[9] = {(uint32_t)qlen, 0, 0, 0, 0, 255, 0, 0, 0};
        write_uint_line(out, 9);
        return 0;
    }
    uint32_t peer_len = sizeof peer;
    long n = sys_recvfrom((int)fd, rsp, sizeof rsp, 0, peer, &peer_len);
    sys_close((int)fd);
    if (n < 12)
        return 52;
    if (!is_target(peer, peer_len))
        return 53;

    uint32_t rcode = 0, ancount = 0, amatch = 0, wmatch = 0;
    if (parse_dns_reply(rsp, (size_t)n, 0x5052, name, length,
                        IP_EXPECTED_BEFORE, 0, &rcode, &ancount, &amatch, &wmatch) != 0)
        return 54;
    if ((rcode != 2 && rcode != 5) || ancount != 0)
        return 57;

    uint32_t out[9] = {(uint32_t)qlen, (uint32_t)n, 1, 1, 1, rcode, ancount, 0, 0};
    write_uint_line(out, 9);
    return 0;
}

/* A DNS datagram to the sole configured upstream fails the SOCKS5h run. */
static int watch_upstream(void) {
    long fd = sys_socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0 || sys_bind((int)fd, STUB_DNS_127_0_0_1_19888, 16) < 0)
        return 60;
    for (int i = 0; i < 1200; i++) {
        if (poll_one((int)fd, POLLIN, 50, 0) != 0)
            return 61;
        if (sys_faccessat(AT_FDCWD, "/run/pwb/watch-stop", 0) == 0)
            return 0;
    }
    return 62;
}

_Noreturn void _start(void) {
    int socks = sys_faccessat(AT_FDCWD, "/run/pwb/socks-check-lab", 0) == 0;
    if (sys_getppid() != 1 ||
        (!socks && sys_faccessat(AT_FDCWD, "/run/pwb/dns-check-lab", 0) != 0) ||
        sys_faccessat(AT_FDCWD, "/run/pwb/nonce", 0) != 0)
        sys_exit(64);

    use_v6 = !socks && sys_faccessat(AT_FDCWD, "/run/pwb/dot6-target", 0) == 0;
    char cmd[32];
    long n = sys_read(0, cmd, sizeof cmd);
    if (n <= 0 || n >= (long)sizeof cmd)
        sys_exit(64);
    if (cmd[n - 1] == '\n')
        n--;

#define IS(s) ((size_t)n == sizeof(s) - 1 && eq_bytes(cmd, s, sizeof(s) - 1))
    if (IS("direct-probe"))
        sys_exit(cmd_direct_probe());
    if (socks) {
        if (IS("watch"))
            sys_exit(watch_upstream());
        if (sys_faccessat(AT_FDCWD, "/run/pwb/policy-check-lab", 0) == 0) {
            if (IS("explicit"))
                sys_exit(run_client_answer(0x5052, QNAME_DOWN, sizeof QNAME_DOWN, 0, 0, 0));
            if (IS("child"))
                sys_exit(run_client_answer(0x5053, QNAME_CHILD, sizeof QNAME_CHILD, 0, 0, 0));
        }
        if (IS("alias"))
            sys_exit(run_client_answer(0x5051, QNAME_BEFORE, sizeof QNAME_BEFORE, 0, 0, 0));
        sys_exit(64);
    }
    if (IS("stub-before"))
        sys_exit(run_stub(QNAME_BEFORE, sizeof QNAME_BEFORE, IP_EXPECTED_BEFORE));
    if (IS("stub-wrong"))
        sys_exit(run_stub(QNAME_WRONG, sizeof QNAME_WRONG, IP_WRONG_ANSWER));
    if (IS("stub-restore"))
        sys_exit(run_stub(QNAME_RESTORE, sizeof QNAME_RESTORE, IP_EXPECTED_RESTORE));
    if (IS("client-before"))
        sys_exit(run_client_answer(0x5051, QNAME_BEFORE, sizeof QNAME_BEFORE, IP_EXPECTED_BEFORE, 0, 0));
    if (IS("client-down"))
        sys_exit(cmd_client_down(QNAME_DOWN, sizeof QNAME_DOWN));
    if (IS("client-foreign"))
        sys_exit(cmd_client_down(QNAME_WRONG, sizeof QNAME_WRONG));
    if (IS("client-wrong"))
        sys_exit(run_client_answer(0x5053, QNAME_WRONG, sizeof QNAME_WRONG,
                                   IP_EXPECTED_BEFORE, IP_WRONG_ANSWER, 1));
    if (IS("client-restore"))
        sys_exit(run_client_answer(0x5054, QNAME_RESTORE, sizeof QNAME_RESTORE, IP_EXPECTED_RESTORE, 0, 0));
    sys_exit(64);
#undef IS
}
