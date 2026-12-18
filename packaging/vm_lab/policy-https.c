/* Disposable Alpine guest only. A fixed HTTPS client and a one-shot,
 * non-forwarding HTTPS CONNECT responder with a second TLS layer inside. */
extern int getppid(void), access(const char *, int), open(const char *, int, ...);
extern long read(int, void *, unsigned long), write(int, const void *, unsigned long);
extern unsigned alarm(unsigned);
extern int socket(int, int, int), bind(int, const void *, unsigned), listen(int, int);
extern int accept(int, void *, void *), connect(int, const void *, unsigned);
extern char *strstr(const char *, const char *);
extern int strcmp(const char *, const char *);
extern _Noreturn void _exit(int);
typedef struct ssl_st SSL;
typedef struct ssl_ctx_st SSL_CTX;
typedef struct bio_st BIO;
extern const void *TLS_server_method(void), *TLS_client_method(void), *BIO_f_ssl(void);
extern BIO *BIO_new(const void *);
extern long BIO_ctrl(BIO *, int, long, void *);
extern SSL_CTX *SSL_CTX_new(const void *);
extern int SSL_CTX_use_certificate_file(SSL_CTX *, const char *, int);
extern int SSL_CTX_use_PrivateKey_file(SSL_CTX *, const char *, int);
extern int SSL_CTX_load_verify_locations(SSL_CTX *, const char *, const char *);
extern void SSL_CTX_set_verify(SSL_CTX *, int, void *);
extern SSL *SSL_new(SSL_CTX *);
extern void SSL_set_bio(SSL *, BIO *, BIO *);
extern int SSL_set_fd(SSL *, int), SSL_accept(SSL *), SSL_read(SSL *, void *, int);
extern int SSL_write(SSL *, const void *, int), SSL_shutdown(SSL *);
extern int SSL_connect(SSL *), SSL_set1_host(SSL *, const char *);
extern long SSL_ctrl(SSL *, int, long, void *);

#define REQUIRE(test) do { if (!(test)) _exit(__LINE__); } while (0)
#define HOST "api.example.test"
static const char get[] = "GET /ready HTTP/1.1\r\nHost: " HOST "\r\nConnection: close\r\n\r\n";
static char buffer[4096], response[256];

static void headers(SSL *ssl) {
    int used = 0;
    while (used < 4095) {
        int n = SSL_read(ssl, buffer + used, 4095 - used);
        REQUIRE(n > 0);
        used += n;
        buffer[used] = 0;
        if (strstr(buffer, "\r\n\r\n")) return;
    }
    _exit(70);
}

static SSL *server(const char *cert, const char *key) {
    SSL_CTX *ctx = SSL_CTX_new(TLS_server_method());
    REQUIRE(ctx && SSL_CTX_use_certificate_file(ctx, cert, 1) == 1 &&
            SSL_CTX_use_PrivateKey_file(ctx, key, 1) == 1);
    SSL *ssl = SSL_new(ctx);
    REQUIRE(ssl);
    return ssl;
}

static void respond(int fd, int size) {
    static const unsigned char addr[16] = {2, 0, 0x20, 0xfb, 93, 184, 214, 1};
    REQUIRE(!bind(fd, addr, sizeof addr) && !listen(fd, 1));
    int client = accept(fd, 0, 0);
    SSL *outer = server("exit.pem", "exit.key");
    REQUIRE(client >= 0 && SSL_set_fd(outer, client) == 1 && SSL_accept(outer) == 1);
    headers(outer);
    REQUIRE(strstr(buffer, "CONNECT " HOST ":443 HTTP/1.1\r\n") == buffer);
    REQUIRE(strstr(buffer, "\r\nProxy-Authorization: Basic dXNlcjpQUklWQVRF\r\n"));
    static const char ok[] = "HTTP/1.1 200 Connection established\r\n\r\n";
    REQUIRE(SSL_write(outer, ok, sizeof ok - 1) == sizeof ok - 1);
    /* BIO_C_SET_SSL associates the inner server with the accepted TLS stream.
     * There is no outbound connection from this responder. */
    BIO *transport = BIO_new(BIO_f_ssl());
    REQUIRE(transport && BIO_ctrl(transport, 109, 0, outer) == 1);
    SSL *inner = server("origin.pem", "origin.key");
    SSL_set_bio(inner, transport, transport);
    REQUIRE(SSL_accept(inner) == 1);
    headers(inner);
    REQUIRE(!strcmp(buffer, get));
    REQUIRE(SSL_write(inner, response, size) == size);
    SSL_shutdown(inner);
    SSL_shutdown(outer);
}

static void request(int fd, int size, int allow) {
    static const unsigned char addr[16] = {2, 0, 0x4d, 0xa8, 127, 0, 0, 1};
    REQUIRE(!connect(fd, addr, sizeof addr));
    int n = read(0, buffer, sizeof buffer);
    REQUIRE(n > 0 && write(fd, buffer, n) == n);
    for (int i = 0; i < 4095; i++) {
        REQUIRE(read(fd, buffer + i, 1) == 1);
        buffer[i + 1] = 0;
        if (strstr(buffer, "\r\n\r\n")) break;
    }
    REQUIRE(strstr(buffer, "\r\n\r\n"));
    if (!allow && strstr(buffer, "HTTP/1.1 502 ") == buffer) return;
    REQUIRE(strstr(buffer, "HTTP/1.1 200 ") == buffer);
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    REQUIRE(ctx && SSL_CTX_load_verify_locations(ctx, "lab.pem", 0) == 1);
    SSL_CTX_set_verify(ctx, 1, 0); /* SSL_VERIFY_PEER */
    SSL *ssl = SSL_new(ctx);
    REQUIRE(ssl && SSL_set_fd(ssl, fd) == 1 && SSL_set1_host(ssl, HOST) == 1);
    REQUIRE(SSL_ctrl(ssl, 55, 0, HOST) == 1); /* SSL_CTRL_SET_TLSEXT_HOSTNAME */
    /* An early CONNECT 200 does not establish that the route worked. */
    int result = SSL_connect(ssl);
    if (!allow) { REQUIRE(result != 1); return; }
    REQUIRE(result == 1 && SSL_write(ssl, get, sizeof get - 1) == sizeof get - 1);
    for (int used = 0; used < size; used += n) {
        n = SSL_read(ssl, buffer + used, size - used);
        REQUIRE(n > 0);
    }
    buffer[size] = 0;
    REQUIRE(!strcmp(buffer, response));
}

_Noreturn void _start(void) {
    char mode;
    REQUIRE(getppid() == 1 && !access("/run/pwb/policy-https", 0) && read(0, &mode, 1) == 1);
    alarm(20);
    int fd = socket(2, 1, 0);
    int size = read(open("response", 0), response, sizeof response);
    REQUIRE(fd >= 0 && size > 0 && size < (int)sizeof response);
    if (mode == 'P') respond(fd, size);
    else {
        REQUIRE(mode == 'Y' || mode == 'N');
        request(fd, size, mode == 'Y');
    }
    _exit(0);
}
