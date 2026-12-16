/* One fixed veth pair between the PID 1 and client namespaces of the
 * isolated Alpine guest. BusyBox does not implement veth peer options. */
extern int getppid(void), access(const char *, int), socket(int, int, int);
extern long read(int, void *, unsigned long);
extern long sendto(int, const void *, unsigned long, int, const void *, unsigned);
extern long recvfrom(int, void *, unsigned long, int, void *, unsigned *);
extern unsigned alarm(unsigned);
extern _Noreturn void _exit(int);

enum { AF_NETLINK=16, SOCK_RAW=3, NETLINK_ROUTE=0, RTM_NEWLINK=16,
       REQUEST=1, ACK=4, EXCL=0x200, CREATE=0x400, NLMSG_ERROR=2,
       IFNAME=3, LINKINFO=18, NS_PID=19, KIND=1, DATA=2, PEER=1 };
struct nladdr { unsigned short family, pad; unsigned pid, groups; };
struct header { unsigned len; unsigned short type, flags; unsigned seq, pid; };
struct attr { unsigned short len, type; };
static unsigned char request[256] __attribute__((aligned(8)));
static unsigned pos=32;  /* nlmsghdr and ifinfomsg */

static struct attr *append(unsigned short type, const void *value, unsigned len) {
    if (pos+4+len > sizeof request) _exit(65);
    struct attr *attr=(void *)(request+pos);
    attr->type=type;
    attr->len=4+len;
    if (value) for (unsigned i=0;i<len;i++)
        request[pos+4+i]=((const unsigned char *)value)[i];
    pos+=(attr->len+3)&~3u;
    return attr;
}

_Noreturn void _start(void) {
    if (getppid()!=1 || access("/run/pwb/home-check-lab",0) || access("/run/pwb/nonce",0))
        _exit(64);
    char digits[9];
    long n=read(0,digits,sizeof digits);
    if (n<1 || n>8) _exit(64);
    unsigned child=0;
    for (long i=0;i<n;i++) {
        if (digits[i]<'0' || digits[i]>'9') _exit(64);
        child=child*10+digits[i]-'0';
    }
    if (child<=1) _exit(64);
    struct header *h=(void *)request;
    h->type=RTM_NEWLINK;
    h->flags=REQUEST|ACK|EXCL|CREATE;
    h->seq=1;
    append(IFNAME,"pwblan",7);
    struct attr *link=append(LINKINFO,0,0);
    append(KIND,"veth",5);
    struct attr *data=append(DATA,0,0);
    struct attr *peer=append(PEER,0,16);
    append(IFNAME,"pwbpeer",8);
    append(NS_PID,&child,sizeof child);
    peer->len=request+pos-(unsigned char *)peer;
    data->len=request+pos-(unsigned char *)data;
    link->len=request+pos-(unsigned char *)link;
    h->len=pos;
    int fd=socket(AF_NETLINK,SOCK_RAW,NETLINK_ROUTE);
    struct nladdr kernel={AF_NETLINK,0,0,0};
    if (fd<0 || sendto(fd,request,pos,0,&kernel,sizeof kernel)!=pos) _exit(66);
    static unsigned char reply[4096] __attribute__((aligned(8)));
    unsigned size=sizeof kernel;
    alarm(5);
    long got=recvfrom(fd,reply,sizeof reply,0,&kernel,&size);
    struct header *answer=(void *)reply;
    if (got<20 || size!=sizeof kernel || kernel.pid || answer->len>got || answer->len<20 ||
        answer->type!=NLMSG_ERROR || answer->seq!=1) _exit(67);
    int status=*(int *)(reply+16);
    _exit(status==0 ? 0 : (status<0 && status>=-125 ? -status : 68));
}
