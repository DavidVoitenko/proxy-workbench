// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.function.Function;
import java.util.function.ToIntFunction;

/**
 * Per-device order among servers of similar speed so devices spread across many servers
 * instead of crowding on the same few. The seed is random, made once on the device, and
 * never leaves it. Pure JVM, no Android classes here.
 */
public final class Spread {
    public static final double FACTOR = 1.5;
    public static final int MARGIN_MS = 100;
    public static final long JITTER_MS = 30 * 60_000L;
    public static final long JITTER_S = 30 * 60L;
    private static final long FNV_OFFSET = 0xcbf29ce484222325L;
    private static final long FNV_PRIME = 0x100000001b3L;
    private static final long SAFE_MASK = (1L << 53) - 1;

    private Spread() { }

    /** A positive 53-bit seed, lossless in JSON across Java, Go and Python. */
    public static long newSeed() {
        long value = new SecureRandom().nextLong() & SAFE_MASK;
        return value == 0L ? 1L : value;
    }

    /** FNV-1a 64-bit seeded with `seed` over UTF-8 bytes of `key`, followed by SplitMix64. */
    public static long hash(long seed, String key) {
        long h = FNV_OFFSET ^ seed;
        if (key != null) {
            byte[] bytes = key.getBytes(StandardCharsets.UTF_8);
            for (byte b : bytes) {
                h ^= b & 0xffL;
                h *= FNV_PRIME;
            }
        }
        h ^= h >>> 30;
        h *= 0xbf58476d1ce4e5b9L;
        h ^= h >>> 27;
        h *= 0x94d049bb133111ebL;
        h ^= h >>> 31;
        return h;
    }

    /** Unsigned comparison of two keys under `seed`, with string tie-break for determinism. */
    public static int compare(long seed, String a, String b) {
        int cmp = Long.compareUnsigned(hash(seed, a), hash(seed, b));
        if (cmp != 0) return cmp;
        String left = a == null ? "" : a;
        String right = b == null ? "" : b;
        return left.compareTo(right);
    }

    /** Upper delay bound for the good-speed band: max(bestMs + 100, round(bestMs * 1.5)). */
    public static int threshold(int bestMs) {
        if (bestMs <= 0) return 0;
        int margin = bestMs + MARGIN_MS;
        int ratio = (int) Math.round(bestMs * FACTOR);
        return Math.max(margin, ratio);
    }

    /** True when `ms` is positive and within the good-speed band of `bestMs`. */
    public static boolean good(int ms, int bestMs) {
        return ms > 0 && bestMs > 0 && ms <= threshold(bestMs);
    }

    /** Deterministic per-device delay in [0, max]. Returns 0 when `seed` is 0 or `max` <= 0. */
    public static long jitter(long seed, String tag, long max) {
        if (seed == 0L || max <= 0L) return 0L;
        return Long.remainderUnsigned(hash(seed, tag), max + 1L);
    }

    /**
     * Orders items so servers inside the good-speed band come first in this device's random
     * order, followed by slower servers ordered by delay (then hash). When `seed == 0`, sorts
     * strictly by delay.
     */
    public static <T> List<T> order(List<T> items, ToIntFunction<T> delayOf, Function<T, String> keyOf, long seed) {
        List<T> copy = new ArrayList<>(items);
        if (copy.size() <= 1 || seed == 0L) {
            copy.sort(Comparator.comparingInt(delayOf));
            return copy;
        }
        int best = Integer.MAX_VALUE;
        for (T item : copy) {
            int ms = delayOf.applyAsInt(item);
            if (ms > 0 && ms < best) best = ms;
        }
        if (best == Integer.MAX_VALUE) return copy;
        int limit = threshold(best);
        List<T> good = new ArrayList<>();
        List<T> slow = new ArrayList<>();
        for (T item : copy) {
            int ms = delayOf.applyAsInt(item);
            if (ms > 0 && ms <= limit) good.add(item);
            else slow.add(item);
        }
        good.sort((a, b) -> compare(seed, keyOf.apply(a), keyOf.apply(b)));
        slow.sort((a, b) -> {
            int cmp = Integer.compare(delayOf.applyAsInt(a), delayOf.applyAsInt(b));
            return cmp != 0 ? cmp : compare(seed, keyOf.apply(a), keyOf.apply(b));
        });
        good.addAll(slow);
        return good;
    }
}
