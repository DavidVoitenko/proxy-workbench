// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;

/** Sums by days from one growing number, mobile data apart, and the own limit. */
public final class UsageTest {
    private static final ZoneId ZONE = ZoneId.of("Europe/Kyiv");
    private static final long MB = 1 << 20;

    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static void sum(Usage usage, String from, long mobile, long other) {
        Usage.Sum sum = usage.since(LocalDate.parse(from));
        if (sum.mobile != mobile || sum.other != other) throw new AssertionError("Since " + from + ": " + sum.mobile + " and " + sum.other + ", not " + mobile + " and " + other);
    }

    private static long at(String time) { return LocalDateTime.parse(time).atZone(ZONE).toInstant().toEpochMilli(); }

    private static void networks() {
        Usage usage = new Usage(ZONE);
        // The number of Android began long before this app has looked for the first time.
        expect(usage.look(900 * MB, false, at("2026-12-29T10:00"), false), "The start is written");
        sum(usage, "2026-12-29", 0, 0);
        usage.look(908 * MB, false, at("2026-12-29T10:05"), false);
        // Out of the house: what has gone through until now was Wi-Fi.
        expect(usage.look(910 * MB, true, at("2026-12-29T10:06"), false), "A change of the network is written");
        sum(usage, "2026-12-29", 0, 10 * MB);
        usage.look(914 * MB, null, at("2026-12-29T10:10"), false); // a tunnel, and the last network still counts
        usage.look(915 * MB, true, at("2026-12-29T10:12"), false);
        usage.look(935 * MB, false, at("2026-12-29T10:30"), false);
        sum(usage, "2026-12-29", 25 * MB, 10 * MB);
        expect(!usage.look(-1, true, at("2026-12-29T10:31"), true), "A phone that counts nothing");
        sum(usage, "2026-12-29", 25 * MB, 10 * MB);
    }

    private static void days() {
        Usage usage = new Usage(ZONE);
        usage.look(0, false, at("2026-12-29T23:00"), false);
        usage.look(4 * MB, false, at("2026-12-29T23:58"), false);
        usage.look(6 * MB, false, at("2026-12-30T00:01"), false);     // most of it lies before midnight
        sum(usage, "2026-12-30", 0, 0);
        usage.look(9 * MB, false, at("2026-12-30T00:20"), false);
        sum(usage, "2026-12-30", 0, 3 * MB);
        sum(usage, "2026-12-29", 0, 9 * MB);
        // The phone was restarted, and the number of Android began again.
        usage.look(2 * MB, false, at("2026-12-30T08:00"), false);
        sum(usage, "2026-12-30", 0, 5 * MB);
        // The app was closed in between. Its number goes on, so nothing is lost, and nothing is counted twice.
        Usage again = Usage.read(usage.save(), ZONE);
        sum(again, "2026-12-29", 0, 11 * MB);
        again.look(3 * MB, false, at("2026-12-30T08:10"), false);
        sum(again, "2026-12-30", 0, 6 * MB);
        expect(again.list().size() == 2 && again.list().get(0).date.equals(LocalDate.parse("2026-12-30")), "The latest day first");
        // Android has ended the app, and it came back days later. What it had carried belongs to the last day.
        again.look(4 * MB, false, at("2027-01-02T08:00"), false);
        sum(again, "2026-12-30", 0, 7 * MB);
        sum(again, "2026-12-31", 0, 0);
        // Two months, and not a day more.
        again.look(4 * MB, false, at("2027-03-03T08:00"), false);
        expect(again.list().isEmpty(), "Old days leave: " + again.list().size());
        again.look(5 * MB, false, at("2027-03-03T08:10"), false);
        expect(again.look(6 * MB, false, at("2027-01-01T08:00"), false), "A clock that was put back");
        expect(again.list().size() == 1 && again.list().get(0).date.equals(LocalDate.parse("2027-01-01")), "No day of the future");
        again.clear();
        again.look(7 * MB, false, at("2027-01-01T08:30"), false);
        sum(again, "2027-01-01", 0, MB);                              // erased, and the old number does not come back
    }

    /** The clock of a television without a battery begins years ago, and a flight to the west brings yesterday back. */
    private static void clocks() {
        Usage usage = new Usage(ZONE);
        usage.look(0, true, at("2026-12-28T10:00"), false);
        usage.look(10 * MB, true, at("2026-12-28T10:05"), false);
        usage.look(30 * MB, true, at("2026-12-29T00:30"), false);
        usage.look(34 * MB, true, at("2026-12-29T00:40"), false);
        Usage again = Usage.read(usage.save(), ZONE);
        expect(!again.look(2 * MB, true, at("2019-01-01T00:01"), true) && !again.look(5 * MB, true, at("2019-01-01T00:02"), true), "The clock is not set yet");
        sum(again, "2026-12-01", 34 * MB, 0);
        expect(again.today(at("2019-01-01T00:02")).equals(LocalDate.parse("2026-12-29")), "Two months are not one day");
        again.look(6 * MB, true, at("2026-12-29T09:00"), false);     // and now it is: nothing was lost, and nothing was counted twice
        sum(again, "2026-12-01", 40 * MB, 0);
        // 00:40 in Kyiv is still the evening before in New York.
        again.in(ZoneId.of("America/New_York")).look(8 * MB, true, at("2026-12-29T01:00"), false);
        sum(again, "2026-12-01", 42 * MB, 0);
        expect(again.list().size() == 1 && again.list().get(0).date.equals(LocalDate.parse("2026-12-28")), "No day of the future");
    }

    private static void files() {
        Usage quiet = new Usage(ZONE);
        long now = at("2026-12-29T10:00");
        quiet.look(0, false, now, false);
        expect(!quiet.look(1000, false, now + 1000, false) && !quiet.look(2000, false, now + 2000, false), "Not a write for every second");
        expect(quiet.look(2000, false, now + 3000, true) && !quiet.look(2000, false, now + 4000, true), "Only what is new");
        Usage damaged = Usage.read("5 6 m\n20000 1 2\nx y z\n20001 -5 1\n20002 3\n20003 7 8", ZONE);
        expect(damaged.list().size() == 2, "A damaged line leaves alone");
        expect(Usage.read("", ZONE).list().isEmpty() && Usage.read(null, ZONE).list().isEmpty(), "Nothing saved");
        // The version before knew today and the last number.
        Usage old = Usage.read("", ZONE);
        old.adopt(LocalDate.parse("2026-12-29"), 30 * MB, 100 * MB);
        old.look(104 * MB, true, now, false);
        sum(old, "2026-12-29", 0, 34 * MB);
    }

    private static void limit() {
        LocalDate today = LocalDate.parse("2026-12-30");
        expect(Usage.month(today, 1).equals(LocalDate.parse("2026-12-01")) && Usage.month(today, 28).equals(LocalDate.parse("2026-12-28")), "This month");
        expect(Usage.month(LocalDate.parse("2027-01-10"), 15).equals(LocalDate.parse("2026-12-15")) && Usage.month(LocalDate.parse("2027-02-28"), 99).equals(LocalDate.parse("2027-02-28")), "The month of an operator");
        long limit = 10_000 * MB;
        expect(Usage.due(7_999 * MB, limit, 0) == 0, "Not yet");
        expect(Usage.due(8_000 * MB, limit, 0) == 80 && Usage.due(9_000 * MB, limit, 80) == 0, "80 per cent, once");
        expect(Usage.due(10_000 * MB, limit, 80) == 100 && Usage.due(20_000 * MB, limit, 100) == 0, "100 per cent, once");
        expect(Usage.due(10_000 * MB, limit, 0) == 100, "Both at once are one notice");
        expect(Usage.due(10_000 * MB, 0, 0) == 0 && Usage.percent(5, 0) == 0, "Without a limit nobody is told anything");
        expect(Usage.percent(107_374_100L, 107_374_182L) == 99, "Just below 100 percent stays 99");
        expect(Usage.due(107_374_100L, 107_374_182L, 80) == 0, "No 100 percent notice before limit");
        expect(Usage.percent(100, 199) == 50, "Small limit percent");
        expect(Usage.percent(-5, 100) == 0, "Negative usage");
        expect(Usage.percent(Long.MAX_VALUE, 1000) == 999, "Huge usage clamped");
        long gb = 1L << 30;
        expect(Usage.parseLimit("0.1") == Math.round(0.1 * gb), "0.1 GB");
        expect(Usage.parseLimit("2,5") == Math.round(2.5 * gb), "comma decimal");
        expect(Usage.parseLimit("۰٫۵") == Math.round(0.5 * gb), "Persian digits and decimal");
        expect(Usage.parseLimit("٥") == 5 * gb, "Arabic-Indic digit");
        expect(Usage.parseLimit("৫.৫") == Math.round(5.5 * gb), "Bengali digits");
        expect(Usage.parseLimit("0.05") == 0 && Usage.parseLimit("10001") == 0
            && Usage.parseLimit("1.2.3") == 0 && Usage.parseLimit("") == 0, "Invalid limits rejected");
    }

    private static void shown(long mobile, long other, long first, long second) {
        Usage.Sum sum = new Usage.Sum(mobile, other).even();
        expect(sum.mobile == first && sum.other == second, "Shown " + sum.mobile + " and " + sum.other);
    }

    /** What the page shows in whole megabytes makes its sum. */
    private static void even() {
        shown(13 * MB - MB / 4, 30 * MB - MB / 3, 13 * MB, 29 * MB);      // 42.4 in all
        shown(10 * MB, 5 * MB, 10 * MB, 5 * MB);
        shown(MB / 2, 9 * MB, MB / 2, 9 * MB);                            // a part in kilobytes stays as it is
        shown(0, 9 * MB + 5, 0, 9 * MB + 5);
        shown(700 * MB, 700 * MB, 700 * MB, 700 * MB);                    // together in gigabytes
    }

    public static void main(String[] args) {
        even();
        networks();
        days();
        clocks();
        files();
        limit();
        System.out.println("Traffic by days OK");
    }
}
