/* One DNS-over-TLS frame, received only after a successful TLS handshake. */
extern int memcmp(const void *, const void *, unsigned long);

static void read_exact(SSL *ssl, unsigned char *dst, int length) {
    while (length > 0) {
        int n = SSL_read(ssl, dst, length);
        if (n <= 0) _exit(70);
        length -= n;
        dst += n;
    }
}

static void answer_dns(SSL *ssl, char stage) {
    static const char before[] = "\006before\003dns\003pwb\007invalid\0\0\1\0\1";
    static const char restore[] = "\007restore\003dns\003pwb\007invalid\0\0\1\0\1";
    const char *question = stage == 'A' ? before : restore;
    int qlen = (stage == 'A' ? sizeof before : sizeof restore) - 1;
    unsigned char frame[514], *msg = frame + 2;
    read_exact(ssl, frame, 2);
    int len = frame[0] * 256 + frame[1];
    if (len < 12 + qlen || len > 512) _exit(71);
    read_exact(ssl, msg, len);
    if ((msg[2] & 0xf8) || msg[4] || msg[5] != 1 ||
        memcmp(msg + 12, question, qlen)) _exit(72);
    /* Preserve message ID and exact question. Strip EDNS and add one A record. */
    static const unsigned char flags[] = {0x81, 0x80, 0, 1, 0, 1, 0, 0, 0, 0};
    unsigned char rr[] = {0xc0, 12, 0, 1, 0, 1, 0, 0, 0, 10, 0, 4,
                          198, 51, 100, stage == 'A' ? 53 : 54};
    for (unsigned i = 0; i < sizeof flags; ++i) msg[2 + i] = flags[i];
    for (unsigned i = 0; i < sizeof rr; ++i) msg[12 + qlen + i] = rr[i];
    frame[0] = 0;
    frame[1] = 12 + qlen + sizeof rr;
    if (SSL_write(ssl, frame, 2 + frame[1]) != 2 + frame[1]) _exit(73);
}
