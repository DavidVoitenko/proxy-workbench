// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.function.LongSupplier;

/** In memory only. A stricter review carries the same target, counters and monotonic deadline. */
final class UsbBudget {
    static final int SECONDS = 300, MAX_BYTES = 8 * 1024 * 1024;
    final UsbProtocol target;
    final int seconds, bytes;
    private final LongSupplier clock;
    private long deadline;
    private int upload, download;

    static UsbBudget parse(UsbProtocol target, String kib, String seconds, LongSupplier clock) {
        return new UsbBudget(target, limit(seconds, SECONDS), limit(kib, MAX_BYTES / 1024) * 1024, clock);
    }

    private static int limit(String text, int max) {
        if (text.isEmpty()) return max;
        if (!text.matches("[1-9][0-9]{0,3}")) throw new IllegalArgumentException();
        int value = Integer.parseInt(text);
        if (value > max) throw new IllegalArgumentException();
        return value;
    }

    UsbBudget(UsbProtocol target, int seconds, int bytes, LongSupplier clock) {
        if (seconds < 1 || seconds > SECONDS || bytes < 1 || bytes > MAX_BYTES)
            throw new IllegalArgumentException();
        this.target = target;
        this.seconds = seconds;
        this.bytes = bytes;
        this.clock = clock;
    }

    boolean restricted() { return seconds < SECONDS || bytes < MAX_BYTES; }

    UsbBudget forReview() {
        return restricted() ? this : new UsbBudget(target, seconds, bytes, clock);
    }

    // Only the first confirmation starts time. Review and Android approval both cost time.
    void approve() {
        if (deadline == 0) deadline = clock.getAsLong() + seconds * 1000L;
    }

    long millisLeft() { return Math.max(0, deadline - clock.getAsLong()); }
    int secondsLeft() { return (int) ((millisLeft() + 999) / 1000); }

    synchronized int remaining() { return bytes - upload - download; }

    // Reserve before writing. A failed write may have sent a prefix, so never refund it.
    synchronized boolean charge(boolean upstream, int count) {
        if (count < 1 || count > remaining()) return false;
        if (upstream) upload += count;
        else download += count;
        return true;
    }

    synchronized String usage() {
        return "Отправлено " + upload + " байт\nПолучено " + download
            + " байт\nОсталось " + remaining() + " байт · " + secondsLeft() + " с";
    }
}
