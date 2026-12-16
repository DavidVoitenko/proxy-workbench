/* One guest-only UDP marker. Link directly to the pinned AArch64 musl
 * shared object in the ramdisk without a host sysroot or startup objects. */
extern int getppid(void);
extern int access(const char *, int);
extern long read(int, void *, unsigned long);
extern int memcmp(const void *, const void *, unsigned long);
extern int socket(int, int, int);
extern long sendto(int, const void *, unsigned long, int, const void *, unsigned int);
extern int *__errno_location(void);
extern _Noreturn void _exit(int);

enum { INET4 = 2, INET6 = 10, DATAGRAM = 2, PERMISSION_DENIED = 1 };
/* Linux arm64 sockaddr_in and sockaddr_in6, port 443 in network byte order.
 * Only 192.0.2.1 and 2001:db8::1 on the disposable guest's loopback. */
static const unsigned char v4[16] = {INET4, 0, 1, 187, 192, 0, 2, 1};
static const unsigned char v6[28] = {INET6, 0, 1, 187, 0, 0, 0, 0, 0x20, 1, 0x0d, 0xb8, [23] = 1};

_Noreturn void _start(void) {
    if (getppid() != 1 || access("/run/pwb/firewall-lab", 0) != 0)
        _exit(64);

    char marker[32];
    long n = read(0, marker, sizeof marker);
#define IS(s) (n == sizeof(s) - 1 && memcmp(marker, s, sizeof(s) - 1) == 0)
    int ipv4 = IS("udp_ip_before") || IS("udp_ip_after") ||
               IS("blocked_ip_udp_first") || IS("blocked_ip_udp_second");
    int ipv6 = IS("udp_ip6_before") || IS("udp_ip6_after") ||
               IS("blocked_ip6_udp_first") || IS("blocked_ip6_udp_second");
    if (!ipv4 && !ipv6)
        _exit(64);

    const unsigned char *address = ipv4 ? v4 : v6;
    int fd = socket(address[0], DATAGRAM, 0);
    if (fd < 0)
        _exit(65);
    long sent = sendto(fd, marker, n, 0, address, ipv4 ? sizeof v4 : sizeof v6);
    if (sent == n)
        _exit(0);
    if (sent == -1 && *__errno_location() == PERMISSION_DENIED)
        _exit(42);
    _exit(66);
}
