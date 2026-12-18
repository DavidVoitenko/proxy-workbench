/* Included by the guest-only ARM64 admission helper. No shell or command
 * argument ever receives console input. The root side opens hvc0 only after
 * forking the unprivileged confirmer and checking its kernel credentials. */
enum { IOCTL=29, CLOCK_GETTIME=113, TCGETS=0x5401, TCSETSF=0x5404, CLOCK_MONOTONIC=1 };
static int interactive;
static byte run_nonce[32];

static int terminal(void) {
    int fd=op(OPENAT,-100,"/dev/hvc0",2|0x100);
    struct { unsigned in,out,ctl,local; byte line,cc[19]; } t;
    if (fd<0 || op(IOCTL,fd,TCGETS,&t)) done(93);
    t.in=0; t.out=0; t.local=0;
    t.cc[6]=1; t.cc[5]=0;  /* VMIN, VTIME */
    if (op(IOCTL,fd,TCSETSF,&t)) done(94);
    int src=op(OPENAT,-100,"/run/pwb/nonce",0);
    if (src<0) done(95);
    read_exact(src,run_nonce,32);
    op(CLOSE,src,0,0);
    return fd;
}

static void announce(int fd, byte state) {
    byte line[56];
    const char *name = state=='A' ? "ACTIVE_A" : state=='B' ? "ACTIVE_B" : "READY";
    int n=0;
    for (int i=0;i<10;i++) line[n++]="PWBCTRL/1 "[i];
    for (int i=0;i<32;i++) line[n++]=run_nonce[i];
    line[n++]=' ';
    for (int i=0;name[i];i++) line[n++]=name[i];
    line[n++]='\n';
    send_exact(fd,line,n);
}

static long now_ns(void) {
    long ts[2];
    if (op(CLOCK_GETTIME,CLOCK_MONOTONIC,ts,0)) done(96);
    return ts[0]*1000000000L+ts[1];
}

static byte read_command(int tty) {
    byte line[7];
    long deadline=now_ns()+90000000000L;
    for (int n=0;n<7;n++) {
        struct { int fd; short events,revents; } p={tty,1,0};
        long left=deadline-now_ns();
        long wait[2]={left/1000000000L,left%1000000000L};
        if (left<=0 || call(PPOLL,(long)&p,1,(long)wait,0,8)!=1 || p.revents!=1) done(97);
        read_exact(tty,line+n,1);
        if (line[n]=='\n') {
            if (n==5 && equal(line,(const byte *)"START",5)) return START;
            if (n==6 && equal(line,(const byte *)"STATUS",6)) return STATUS;
            if (n==5 && equal(line,(const byte *)"APPLY",5)) return APPLY;
            if (n==4 && equal(line,(const byte *)"STOP",4)) return STOP;
            done(98);
        }
        if (line[n]<'A' || line[n]>'Z') done(98);
    }
    done(98);
}

static byte transition(byte state, byte command) {
    if (command==START && state=='R') return 'A';
    if (command==APPLY && state=='A') return 'B';
    if (command==STATUS) return state;
    if (command==STOP) return '0';
    done(99);
}
