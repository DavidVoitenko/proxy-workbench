/* Identical, long-lived Linux ARM64 clients. No policy, address or executable
 * name is accepted from the caller. Each command makes the same TCP request. */
enum { ACCESS = 48, CLOSE = 57, READ = 63, WRITE = 64, EXIT_GROUP = 94, GETPPID = 173,
       SOCKET = 198, CONNECT = 203, GETSOCKNAME = 204, SENDTO = 206, SETSOCKOPT = 208,
       ECONNRESET = 104, ECONNREFUSED = 111, EPIPE = 32 };

static long call(long n, long a, long b, long c, long d, long e) {
    register long x8 __asm__("x8") = n;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = 0;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5) : "memory", "cc");
    return x0;
}
#define op(n,a,b,c) call(n,(long)(a),(long)(b),(long)(c),0,0)

static _Noreturn void done(int code) {
    op(EXIT_GROUP, code, 0, 0);
    __builtin_unreachable();
}

static void request(void) {
    static const unsigned char destination[16] = {2, 0, 0, 80, 192, 0, 2, 1};
    static const char query[] = "GET /P HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n";
    static const char expected[] = "HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\nP";
    static const long timeout[2] = {6, 0};
    unsigned char local[16];
    unsigned len = sizeof local;
    char data[128];
    long fd = op(SOCKET, 2, 1, 0);
    if (fd < 0 || call(SETSOCKOPT, fd, 1, 20, (long)timeout, sizeof timeout) ||
        call(SETSOCKOPT, fd, 1, 21, (long)timeout, sizeof timeout)) done(65);
    long result = op(CONNECT, fd, destination, sizeof destination);
    if (op(GETSOCKNAME, fd, local, &len) || len != 16) done(66);
    unsigned port = ((unsigned)local[2] << 8) | local[3];
    if (!port) done(67);
    int size = 0;
    if (result == 0) {
        result = call(SENDTO, fd, (long)query, sizeof query - 1, 0x4000, 0);
        if (result == sizeof query - 1) {
            do {
                result = op(READ, fd, data + size, sizeof data - size);
                if (result > 0) size += result;
            } while (result > 0 && size < (int)sizeof data);
        }
    }
    op(CLOSE, fd, 0, 0);
    if (result != 0 && result != -ECONNRESET && result != -ECONNREFUSED && result != -EPIPE) done(68);
    if (size) {
        if (size != sizeof expected - 1) done(69);
        for (int i = 0; i < size; i++) if (data[i] != expected[i]) done(70);
    }
    char out[9];
    int p = sizeof out;
    out[--p] = '\n';
    do { out[--p] = '0' + port % 10; port /= 10; } while (port);
    out[--p] = ' ';
    out[--p] = size ? '1' : '0';
    if (op(WRITE, 1, out + p, sizeof out - p) != (long)sizeof out - p) done(71);
}

_Noreturn void _start(void) {
    if (op(GETPPID, 0, 0, 0) != 1 || op(ACCESS, -100, "/run/pwb/process-check-lab", 0)) done(64);
    for (;;) {
        char command;
        if (op(READ, 0, &command, 1) != 1) done(72);
        if (command == 'Q') done(0);
        if (command != 'G') done(73);
        request();
    }
}
