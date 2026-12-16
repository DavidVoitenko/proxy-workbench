/* One independent Linux ARM64 connect(2) check, only to the two RAM guest fixtures. */
enum { ACCESS = 48, READ = 63, EXIT_GROUP = 94, SOCKET = 198, CONNECT = 203,
       AF_INET = 2, SOCK_STREAM = 1, ECONNREFUSED = 111 };

static long call(long number, long a, long b, long c) {
    register long x8 __asm__("x8") = number;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory", "cc");
    return x0;
}

static _Noreturn void done(int code) {
    call(EXIT_GROUP, code, 0, 0);
    __builtin_unreachable();
}

_Noreturn void _start(void) {
    static const unsigned char first[16] = {AF_INET, 0, 0x4d, 0xa9, 127, 0, 0, 1};
    static const unsigned char second[16] = {AF_INET, 0, 0x4d, 0xaa, 127, 0, 0, 1};
    char port[6];
    if (call(ACCESS, -100, (long)"/run/pwb/pool-observer", 0) != 0 ||
        call(READ, 0, (long)port, sizeof port) != 5 ||
        port[0] != '1' || port[1] != '9' || port[2] != '8' || port[3] != '8' ||
        (port[4] != '1' && port[4] != '2')) done(64);
    long fd = call(SOCKET, AF_INET, SOCK_STREAM, 0);
    if (fd < 0) done(65);
    const unsigned char *addr = port[4] == '1' ? first : second;
    long result = call(CONNECT, fd, (long)addr, sizeof first);
    done(result == -ECONNREFUSED ? 42 : result == 0 ? 0 : 66);
}
