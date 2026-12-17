/* One non-forwarding TLS responder in the RAM-only ARM64 guest. No sysroot. */
extern int getppid(void), access(const char *, int), open(const char *, int, ...);
extern long read(int, void *, unsigned long);
extern unsigned alarm(unsigned);
extern int socket(int, int, int), bind(int, const void *, unsigned), listen(int, int);
extern int accept(int, void *, void *), setsockopt(int, int, int, const void *, unsigned);
extern char *strstr(const char *, const char *);
extern int strcmp(const char *, const char *), snprintf(char *, unsigned long, const char *, ...);
extern _Noreturn void _exit(int);
typedef struct ssl_st SSL;
typedef struct ssl_ctx_st SSL_CTX;
extern const void *TLS_server_method(void);
extern SSL_CTX *SSL_CTX_new(const void *);
extern int SSL_CTX_use_certificate_file(SSL_CTX *, const char *, int);
extern int SSL_CTX_use_PrivateKey_file(SSL_CTX *, const char *, int);
extern int SSL_CTX_check_private_key(const SSL_CTX *);
extern SSL *SSL_new(SSL_CTX *);
extern void SSL_set_info_callback(SSL *, void (*)(const SSL *, int, int));
extern int SSL_set_fd(SSL *, int), SSL_accept(SSL *), SSL_read(SSL *, void *, int);
extern int SSL_write(SSL *, const void *, int), SSL_shutdown(SSL *), SSL_version(const SSL *);

static int rejected;
static void observe(const SSL *ssl, int event, int value) {
    (void)ssl;
    /* Incoming fatal bad_certificate (42) or unknown_ca (48). */
    if (event == 0x4004 && (value == 0x022a || value == 0x0230)) rejected = 1;
}

#ifdef DOT_FIXTURE
#include "dot-fixture.h"
#else
static char headers[4096];
static void receive(SSL *ssl) {
    int used = 0;
    while (used < 4095) {
        int n = SSL_read(ssl, headers + used, 4095 - used);
        if (n <= 0) break;
        used += n;
        headers[used] = 0;
        if (strstr(headers, "\r\n\r\n")) return;
    }
    _exit(70);
}

#endif

_Noreturn void _start(void) {
    char stage;
#ifdef DOT_FIXTURE
    const char *guard = "/run/pwb/dot-check-lab";
    static const unsigned char addr[16] = {2, 0, 3, 85, 127, 0, 0, 1};
#else
    const char *guard = "/run/pwb/https-check-lab";
    static const unsigned char addr[16] = {2, 0, 0x4d, 0xb2, 127, 0, 0, 1};
#endif
    if (getppid() != 1 || access(guard, 0) ||
        read(0, &stage, 1) != 1 || (stage != 'A' && stage != 'X' && stage != 'B')) _exit(64);
    alarm(12);
    SSL_CTX *ctx = SSL_CTX_new(TLS_server_method());
    if (!ctx || SSL_CTX_use_certificate_file(ctx, stage == 'X' ? "foreign.pem" : "valid.pem", 1) != 1 ||
        SSL_CTX_use_PrivateKey_file(ctx, "leaf.key", 1) != 1 || SSL_CTX_check_private_key(ctx) != 1) _exit(65);
    int fd = socket(2, 1, 0), one = 1;
    if (fd < 0 || setsockopt(fd, 1, 2, &one, sizeof one) ||
        bind(fd, addr, sizeof addr) || listen(fd, 1)) _exit(66);
    int client = accept(fd, 0, 0);
    SSL *ssl = SSL_new(ctx);
    if (client < 0 || !ssl || SSL_set_fd(ssl, client) != 1) _exit(67);
    SSL_set_info_callback(ssl, observe);
    if (SSL_accept(ssl) != 1) _exit(stage == 'X' && rejected ? 42 : 68);
    if (stage == 'X' || SSL_version(ssl) < 0x0303) _exit(69);
#ifdef DOT_FIXTURE
    answer_dns(ssl, stage);
#else
    char basic[57] = {0}, expected[128];
    if (read(open("basic", 0), basic, 56) != 56) _exit(71);
    snprintf(expected, sizeof expected, "\r\nProxy-Authorization: Basic %s\r\n", basic);
    receive(ssl);
    if (strstr(headers, "CONNECT 192.0.2.1:80 HTTP/1.1\r\n") != headers || !strstr(headers, expected)) _exit(72);
    static const char ok[] = "HTTP/1.1 200 Connection established\r\n\r\n";
    if (SSL_write(ssl, ok, sizeof ok - 1) != sizeof ok - 1) _exit(73);
    receive(ssl);
    snprintf(expected, sizeof expected, "GET /%c HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n", stage);
    if (strcmp(headers, expected)) _exit(74);
    int size = snprintf(expected, sizeof expected, "HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\n%c", stage);
    if (SSL_write(ssl, expected, size) != size) _exit(75);
#endif
    SSL_shutdown(ssl);
    _exit(0);
}
