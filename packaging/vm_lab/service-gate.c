/* Guest-only admission helper. The trusted worker owns all paths and the
 * API. The unprivileged client inherits only an unnamed Unix socket. */
typedef unsigned char byte;
typedef unsigned long usize;
enum { DUP3=24, ACCESS=48, OPENAT=56, CLOSE=57, READ=63, WRITE=64, PPOLL=73,
       EXIT_GROUP=94, KILL=129, SETRESUID=147, SETRESGID=149, SETGROUPS=159, PRCTL=167,
       GETPID=172, GETPPID=173, GETUID=174, GETEUID=175, GETGID=176, GETEGID=177,
       SOCKETPAIR=199, SETSOCKOPT=208, RECVMSG=212, CLONE=220, WAIT4=260,
       GETRANDOM=278, CLOSE_RANGE=436 };
enum { START=1, STOP=2, APPLY=3, STATUS=4, USER=1200, FRAME=109,
       SOCK_SEQPACKET=5, SOL_SOCKET=1, SO_PASSCRED=16, SCM_CREDENTIALS=2 };
enum { NORMAL, UNKNOWN, STALE, REPLAY };
struct step { byte op, test, result; };
static const struct step approved[] = {
    {STATUS, UNKNOWN, 'D'}, {START, STALE, 'D'}, {START, NORMAL, 'A'},
    {STATUS, NORMAL, 'A'}, {STATUS, REPLAY, 'D'}, {APPLY, STALE, 'D'},
    {APPLY, NORMAL, 'B'}, {STATUS, NORMAL, 'B'}, {STOP, NORMAL, '0'}, {STATUS, NORMAL, '0'}
};
static byte revisions[128];
static int disconnect_client, disconnect_apply;
enum { POLLHUP=16, OWNER_KILLED=88, APPLY_FAILED=92 };

static long call(long n, long a, long b, long c, long d, long e) {
    register long x8 __asm__("x8") = n;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory", "cc");
    return x0;
}
#define op(n,a,b,c) call(n,(long)(a),(long)(b),(long)(c),0,0)
static _Noreturn void done(int rc) {
    op(EXIT_GROUP, rc, 0, 0);
    __builtin_unreachable();
}
static int equal(const byte *a, const byte *b, int size) {
    unsigned mismatch = 0;
    for (int i=0; i<size; i++) mismatch |= a[i] ^ b[i];
    return !mismatch;
}
static void send_exact(int fd, const byte *b, int size) {
    if (op(WRITE, fd, b, size) != size) done(70);
}
static void read_exact(int fd, byte *b, int size) {
    if (op(READ, fd, b, size) != size) done(71);
}
static byte revision(byte command, int i) {
    if (command == START) return revisions[i];
    if (command == APPLY) return revisions[i+64];
    return 0;
}

#include "service-interactive.h"

/* Linux SO_PEERCRED on a pre-drop socketpair reports the creator's UID.
 * Use kernel-supplied SCM_CREDENTIALS for every post-drop packet instead. */
static unsigned receive(int fd, int child, byte *packet, int size) {
    struct { int fd; short events, revents; } pollfd = {fd, 1, 0};
    long timeout[2] = {5, 0};
    if (call(PPOLL, (long)&pollfd, 1, (long)timeout, 0, 8) != 1) done(72);
    struct { void *base; usize len; } iov = {packet, (usize)size};
    struct { usize length; int level, type, pid; unsigned uid, gid; } cred;
    struct { void *name; unsigned addrlen; void *iov; usize count; void *control; usize length; int flags; }
        msg = {0, 0, &iov, 1, &cred, sizeof cred, 0};
    long received = op(RECVMSG, fd, &msg, 0);
    if (!received && (pollfd.revents & POLLHUP)) {
        /* Revoke the worker's lifetime lease immediately. Neither a STOP
         * request nor an explicit termination signal from PID 1 is needed. */
        op(CLOSE, 1, 0, 0);
        int status;
        if (call(WAIT4,child,(long)&status,0,0,0) == child && status == 9) done(OWNER_KILLED);
        done(89);
    }
    if (received != size || msg.flags ||
        msg.length != sizeof cred || cred.length != 28 || cred.level != SOL_SOCKET ||
        cred.type != SCM_CREDENTIALS || cred.pid != child || cred.uid != cred.gid) done(73);
    return cred.uid;
}

static _Noreturn void crash_client(void) {
    long self = op(GETPID,0,0,0);
    if (self > 1) op(KILL,self,9,0);
    done(90);
}

static _Noreturn void client(int fd, int uid) {
    if (fd != 3 && op(DUP3, fd, 3, 0) != 3) done(74);
    if (op(CLOSE_RANGE, 0, 2, 0) || op(CLOSE_RANGE, 4, 0xffffffffu, 0) ||
        op(SETGROUPS, 0, 0, 0) || op(SETRESGID, uid, uid, uid) || op(SETRESUID, uid, uid, uid) ||
        op(PRCTL, 38, 1, 0) || op(GETUID,0,0,0)!=uid || op(GETEUID,0,0,0)!=uid ||
        op(GETGID,0,0,0)!=uid || op(GETEGID,0,0,0)!=uid) done(75);
    if (!op(ACCESS, -100, "/run/pwb/config.json", 4)) done(76);
    byte result, frame[FRAME], replay[FRAME];
    send_exact(3, (const byte *)"?", 1);
    read_exact(3, &result, 1);
    if (uid != USER) done(result == 'D' ? 0 : 77);
    if (result != 'Y') done(78);
    byte state='R';
    for (usize n=0; interactive || n<sizeof approved/sizeof approved[0]; n++) {
        if (n+1==0) done(99);
        struct step command;
        const struct step *s = interactive ? &command : approved+n;
        read_exact(3, frame, FRAME);
        if (interactive) {
            command.op=frame[12]; command.test=NORMAL;
            command.result=transition(state,command.op);
        }
        if (!equal(frame, (const byte *)"PWC1", 4) || frame[12] != s->op) done(79);
        for (int i=0;i<8;i++) if (frame[11-i] != (byte)((n+1)>>(8*i))) done(79);
        for (int i=0; i<64; i++) if (frame[13+i] != revision(s->op,i)) done(80);
        if (disconnect_client && s->test == REPLAY) {
            /* Fault injection in the UID 1200 process only. The previous
             * START and STATUS completed. Never send another frame. */
            crash_client();
        }
        frame[2]='H';
        if (s->test == UNKNOWN) frame[12]=255;
        if (s->test == STALE) frame[13] ^= 1;
        if (s->test == NORMAL && s->op == STATUS)
            for (int i=0; i<FRAME; i++) replay[i]=frame[i];
        send_exact(3, s->test == REPLAY ? replay : frame, FRAME);
        read_exact(3, &result, 1);
        if (s->op == APPLY && s->test == NORMAL) {
            if (disconnect_apply && result == 'P') crash_client();
            if (result == 'E') done(0);
        }
        if (result != s->result) done(81);
        if (interactive) {
            state=result;
            if (state=='0') break;
        }
    }
    done(0);
}

static void session(int uid) {
    int pair[2], yes=1;
    if (call(SOCKETPAIR,1,SOCK_SEQPACKET,0,(long)pair,0) ||
        call(SETSOCKOPT,pair[0],SOL_SOCKET,SO_PASSCRED,(long)&yes,sizeof yes)) done(82);
    long child=call(CLONE,17,0,0,0,0);
    if (child < 0) done(83);
    if (!child) client(pair[1],uid);
    op(CLOSE,pair[1],0,0);
    int fd=pair[0], failed=0;
    byte hello, expected[FRAME], reply[FRAME];
    unsigned peer=receive(fd,child,&hello,1);
    if (hello!='?' || peer!=(unsigned)uid) done(84);
    if (peer != USER) {
        send_exact(fd,(const byte *)"D",1);
    } else {
        /* Root-only evidence descriptor, closed by the child before drop. */
        byte digits[12];
        int i=sizeof digits;
        for (long id=child; id; id/=10) digits[--i]='0'+id%10;
        send_exact(4, digits+i, sizeof digits-i);
        send_exact(fd,(const byte *)"Y",1);
        int tty=interactive ? terminal() : -1;
        byte state='R';
        for (usize n=0; interactive || n<sizeof approved/sizeof approved[0]; n++) {
            if (n+1==0) done(99);
            struct step command;
            const struct step *s=interactive ? &command : approved+n;
            if (interactive) {
                announce(tty,state);
                command.op=read_command(tty); command.test=NORMAL;
                command.result=transition(state,command.op);
            }
            for (int i=0;i<4;i++) expected[i]="PWC1"[i];
            for (int i=0;i<8;i++) expected[11-i]=(byte)((n+1)>>(8*i));
            expected[12]=s->op;
            for (int i=0;i<64;i++) expected[13+i]=revision(s->op,i);
            if (op(GETRANDOM,expected+77,32,0)!=32) done(85);
            unsigned any=0;
            for (int i=77;i<FRAME;i++) any|=expected[i];
            if (!any) done(85);
            send_exact(fd,expected,FRAME);
            expected[2]='H';
            byte result='D';
            if (receive(fd,child,reply,FRAME)==USER && equal(expected,reply,FRAME)) {
                /* Forward only a constant operation from trusted state. */
                byte request[2]={(byte)('0'+s->op),'\n'};
                send_exact(1,request,2);
                read_exact(0,&result,1);
            }
            send_exact(fd,&result,1);
            if (s->op == APPLY && s->test == NORMAL) {
                if (disconnect_apply && result == 'P') {
                    /* Pending is a barrier, never a successful apply. Only
                     * recvmsg EOF + POLLHUP and wait4(SIGKILL) can pass. */
                    receive(fd,child,reply,FRAME);
                    done(91);
                }
                if (result == 'E') { failed=1; break; }
            }
            if (result != s->result) done(86);
            if (interactive) {
                state=result;
                if (state=='0') break;
            }
        }
    }
    op(CLOSE,fd,0,0);
    int status;
    if (call(WAIT4,child,(long)&status,0,0,0)!=child || status) done(87);
    if (failed) done(APPLY_FAILED);
}

_Noreturn void _start(void) {
    if (op(GETPPID,0,0,0)!=1 || op(GETEUID,0,0,0)!=0 ||
        op(ACCESS,-100,"/run/pwb/service-lab",0)) done(64);
    int fd=op(OPENAT,-100,"/run/pwb/profile-revisions",0);
    if (fd<0) done(65);
    read_exact(fd,revisions,sizeof revisions);
    op(CLOSE,fd,0,0);
    if (equal(revisions,revisions+64,64)) done(66);
    disconnect_client = op(ACCESS,-100,"/run/pwb/drop-client",0) == 0;
    disconnect_apply = op(ACCESS,-100,"/run/pwb/drop-apply",0) == 0;
    interactive = op(ACCESS,-100,"/run/pwb/service-interactive",0) == 0;
    session(1201);
    session(USER);
    done(0);
}
