/* One guest-only, read-only rtnetlink subscription. Linux ARM64 / musl. */
extern int socket(int, int, int);
extern int bind(int, const void *, unsigned);
extern long recvfrom(int, void *, unsigned long, int, void *, unsigned *);
extern int access(const char *, int);
extern unsigned if_nametoindex(const char *);
extern unsigned alarm(unsigned);
extern long write(int, const void *, unsigned long);
extern _Noreturn void _exit(int);

enum { AF_NETLINK = 16, SOCK_RAW = 3, RTMGRP_LINK = 1, MSG_TRUNC = 32,
       RTM_NEWLINK = 16, RTM_DELLINK = 17, NLMSG_ERROR = 2, NLMSG_OVERRUN = 4, IFF_UP = 1 };
struct nladdr { unsigned short family, pad; unsigned pid, groups; };
struct header { unsigned len; unsigned short type, flags; unsigned seq, pid; };
struct link { unsigned char family, pad; unsigned short type; int index; unsigned flags, change; };

_Noreturn void _start(void) {
    if (access("/run/pwb/link-supervisor", 0) || access("/run/pwb/nonce", 0)) _exit(64);
    alarm(120);
    int fd = socket(AF_NETLINK, SOCK_RAW, 0);
    struct nladdr local = {AF_NETLINK, 0, 0, RTMGRP_LINK};
    if (fd < 0 || bind(fd, &local, sizeof local)) _exit(65);
    unsigned target = if_nametoindex("pwbtest0");
    if (!target || write(1, "armed\n", 6) != 6) _exit(66);
    static unsigned char buffer[65536] __attribute__((aligned(8)));
    int down = 0;
    for (;;) {
        struct nladdr sender;
        unsigned len = sizeof sender;
        long n = recvfrom(fd, buffer, sizeof buffer, MSG_TRUNC, &sender, &len);
        if (n <= 0 || n > (long)sizeof buffer || len != sizeof sender ||
            sender.family != AF_NETLINK || sender.pid != 0) _exit(67);
        for (long offset = 0; offset < n;) {
            if (n - offset < (long)sizeof(struct header)) _exit(68);
            struct header *h = (void *)(buffer + offset);
            if (h->len < sizeof *h || h->len > n - offset ||
                h->type == NLMSG_ERROR || h->type == NLMSG_OVERRUN) _exit(69);
            offset += (h->len + 3u) & ~3u;
            if (h->type != RTM_NEWLINK && h->type != RTM_DELLINK) continue;
            if (h->len < sizeof *h + sizeof(struct link)) _exit(70);
            struct link *link = (void *)(h + 1);
            if ((unsigned)link->index != target) continue;
            if (h->type == RTM_DELLINK) _exit(71);
            if (!(link->flags & IFF_UP)) {
                if (!down && write(1, "down\n", 5) != 5) _exit(72);
                down = 1;
            } else if (down) {
                if (if_nametoindex("pwbtest0") != target || write(1, "up\n", 3) != 3) _exit(73);
                _exit(0);
            }
        }
    }
}
