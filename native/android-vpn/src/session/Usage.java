// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import org.proxyworkbench.vpn.state.Lang;

/**
 * How much has gone through this app, by days, mobile data apart from Wi-Fi. It reads one number that Android counts for the app
 * since the start of the phone, so nothing has to wake up for it: whatever lies between two looks belongs to the network and to
 * the time between them. No Android here, UsageStore keeps the sums.
 */
public final class Usage {
    /** Older days leave. It is enough for two months of any operator. */
    public static final int DAYS = 62;
    /** So much may be missing in the file. The number of Android goes on, so nothing is lost with it. */
    static final long FLUSH = 1 << 20;
    private static final long HOUR_MS = 60 * 60_000L;
    /**
     * The first of December 2026. A phone or a television whose clock says less has not set it yet, as after a start without power.
     * Whatever keeps its time waits until it is right, or the days of the last two months would look like the future.
     */
    public static final long BORN = 1_796_083_200_000L;

    public static final class Sum {
        public final long mobile, other;
        Sum(long mobile, long other) {
            this.mobile = mobile;
            this.other = other;
        }
        public long all() { return mobile + other; }

        /** The same for a page that shows whole megabytes: there the two parts have to make the sum, or 13 and 30 would be 42. */
        public Sum even() {
            long unit = 1 << 20, whole = (all() + unit / 2) / unit, part = (mobile + unit / 2) / unit;
            return all() >= 1L << 30 || mobile < unit || other < unit ? this : new Sum(part * unit, Math.max(0, whole - part) * unit);
        }
    }

    private final TreeMap<Long, long[]> days = new TreeMap<>(); // the day since 1970: mobile data, everything else
    private long last = -1, at;     // the number of Android at the last look, and when that was
    private boolean mobile;         // the network since then
    private long unsaved, seen = -1; // bytes, and the day of the last look
    private ZoneId zone;

    public Usage(ZoneId zone) { this.zone = zone; }

    /** Where the phone is now. A journey moves midnight. */
    public Usage in(ZoneId zone) {
        this.zone = zone;
        return this;
    }

    private static long day(long ms, ZoneId zone) { return Instant.ofEpochMilli(ms).atZone(zone).toLocalDate().toEpochDay(); }

    /** Before the clock is set, the day of the last look. Otherwise every day since then would stand there as today. */
    public LocalDate today(long now) { return LocalDate.ofEpochDay(day(now < BORN && at > 0 ? at : now, zone)); }

    /**
     * One look. `total`: bytes of this app since the start of the phone, negative where Android does not count them. `mobile`: the
     * network from now on, or null when there is none, and then the last one still counts. True when the sums should be written.
     */
    public boolean look(long total, Boolean mobile, long now, boolean save) {
        if (total < 0 || now < BORN) return false; // the number of Android goes on, so nothing is lost with this look
        boolean first = last < 0;
        long more = first ? 0 : total >= last ? total - last : total; // the phone was restarted, and the number began again
        long today = day(now, zone);
        boolean another = seen != today;
        seen = today;
        if (more > 0) {
            // While a VPN runs, two looks are minutes apart, and the middle between them decides at midnight. After a longer time
            // the app was not there: what it had carried went through soon after the last look, or since the start of the phone.
            long when = at <= 0 || at > now || total < last ? now : now - at > HOUR_MS ? at : at + (now - at) / 2;
            long day = Math.min(today, day(when, zone));
            long[] sums = days.computeIfAbsent(day, key -> new long[2]);
            sums[this.mobile ? 0 : 1] += more;
            unsaved += more;
        }
        last = total;
        at = now;
        boolean turned = mobile != null && mobile != this.mobile;
        if (mobile != null) this.mobile = mobile;
        prune(today);
        if (!first && !another && !turned && unsaved < FLUSH && !(save && unsaved > 0)) return false;
        unsaved = 0;
        return true;
    }

    private void prune(long today) {
        days.headMap(today - DAYS + 1).clear();
        // The clock was put back, or the phone has travelled west. No day lies in the future, and what went through then did so until now.
        while (!days.isEmpty() && days.lastKey() > today) {
            long[] later = days.remove(days.lastKey()), sums = days.computeIfAbsent(today, key -> new long[2]);
            sums[0] += later[0];
            sums[1] += later[1];
        }
    }

    /** From this day to today, both of them included. */
    public Sum since(LocalDate from) {
        long mobile = 0, other = 0;
        for (long[] sums : days.tailMap(from.toEpochDay()).values()) {
            mobile += sums[0];
            other += sums[1];
        }
        return new Sum(mobile, other);
    }

    public static final class Day {
        public final LocalDate date;
        public final Sum sum;
        Day(LocalDate date, Sum sum) {
            this.date = date;
            this.sum = sum;
        }
    }

    /** Every day with something in it, the latest first. */
    public List<Day> list() {
        List<Day> list = new ArrayList<>();
        for (Map.Entry<Long, long[]> row : days.descendingMap().entrySet())
            if (row.getValue()[0] + row.getValue()[1] > 0) list.add(new Day(LocalDate.ofEpochDay(row.getKey()), new Sum(row.getValue()[0], row.getValue()[1])));
        return Collections.unmodifiableList(list);
    }

    /** The sums go. The number of Android stays, or everything since the start of the phone would come back. */
    public void clear() {
        days.clear();
        unsaved = 0;
    }

    /** What the version before has counted today, without a word about the network. */
    public void adopt(LocalDate day, long bytes, long total) {
        if (!days.isEmpty() || last >= 0) return;
        if (bytes > 0) days.put(day.toEpochDay(), new long[]{0, bytes});
        last = total;
    }

    // ---- The file: "last at m|w" and then "day mobile other" ----

    public String save() {
        StringBuilder text = new StringBuilder().append(last).append(' ').append(at).append(' ').append(mobile ? 'm' : 'w');
        for (Map.Entry<Long, long[]> row : days.entrySet())
            text.append('\n').append(row.getKey()).append(' ').append(row.getValue()[0]).append(' ').append(row.getValue()[1]);
        return text.toString();
    }

    /** A damaged line leaves alone. */
    public static Usage read(String saved, ZoneId zone) {
        Usage usage = new Usage(zone);
        if (saved == null || saved.isEmpty()) return usage;
        String[] lines = saved.split("\n");
        for (int i = 0; i < lines.length; i++) {
            String[] parts = lines[i].split(" ");
            if (parts.length != 3) continue;
            try {
                long one = Long.parseLong(parts[0]), two = Long.parseLong(parts[1]);
                if (i == 0) {
                    usage.last = one;
                    usage.at = two;
                    usage.mobile = parts[2].equals("m");
                } else if (one > 0 && one < 1_000_000 && two >= 0 && Long.parseLong(parts[2]) >= 0) usage.days.put(one, new long[]{two, Long.parseLong(parts[2])});
            } catch (NumberFormatException damaged) { /* the others are still true */ }
        }
        return usage;
    }

    // ---- The own limit ----

    /** A notice at 80 and at 100 per cent, and nothing else: the connection never ends because of it. */
    public static final int NEAR = 80, FULL = 100;
    /** No month is shorter, so the day exists in every one. */
    public static final int LAST_START = 28;

    /** The month of the operator begins on this day. */
    public static LocalDate month(LocalDate today, int start) {
        int day = Math.max(1, Math.min(LAST_START, start));
        LocalDate here = today.withDayOfMonth(day);
        return today.isBefore(here) ? here.minusMonths(1) : here;
    }

    public static int percent(long used, long limit) {
        if (used <= 0 || limit <= 0) return 0;
        long value = used <= Long.MAX_VALUE / 100 ? (used * 100) / limit : limit < 100 ? 999 : used / (limit / 100);
        return (int) Math.min(999, value);
    }

    /** Monthly limit in bytes from typed gigabytes (0.1 to 10000), or 0 when invalid. Accepts any keyboard digits. */
    public static long parseLimit(String typed) {
        if (typed == null) return 0;
        String clean = Lang.latin(typed).trim().replace(',', '.').replace('\u066B', '.');
        if (!clean.matches("\\d+(?:\\.\\d+)?|\\.\\d+")) return 0;
        try {
            double wanted = Double.parseDouble(clean);
            return wanted < .1 || wanted > 10_000 || Double.isNaN(wanted) || Double.isInfinite(wanted) ? 0 : Math.round(wanted * (1L << 30));
        } catch (NumberFormatException invalid) { return 0; }
    }

    /** What to tell now: 100, 80 or 0. `told`: the last notice of this month. */
    public static int due(long used, long limit, int told) {
        int percent = percent(used, limit), level = percent >= FULL ? FULL : percent >= NEAR ? NEAR : 0;
        return limit > 0 && level > told ? level : 0;
    }
}
