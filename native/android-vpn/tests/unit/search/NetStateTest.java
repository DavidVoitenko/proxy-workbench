// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.Calendar;
import java.util.TimeZone;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Texts;

/** Words and state rules for Closed networks in English and Russian. */
public final class NetStateTest {
    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError("Expected " + expected + "\nReceived " + actual);
        }
    }

    private static long at(TimeZone zone, int year, int month, int day, int hour, int minute) {
        Calendar cal = Calendar.getInstance(zone);
        cal.clear();
        cal.set(year, month - 1, day, hour, minute, 0);
        return cal.getTimeInMillis() / 1000L;
    }

    public static void main(String[] args) throws Exception {
        TimeZone utc = TimeZone.getTimeZone("UTC");
        long now = at(utc, 2026, 12, 23, 15, 30);
        long today = at(utc, 2026, 12, 23, 14, 5);
        long yesterday = at(utc, 2026, 12, 22, 9, 45);
        long older = at(utc, 2026, 12, 10, 8, 15);

        // Classification never guesses while unknown.
        same(NetState.of(true, Health.State.OFF, false, false, null), NetState.Kind.UNKNOWN);
        same(NetState.of(false, Health.State.OFF, false, false, null), NetState.Kind.NO_INTERNET);
        same(NetState.of(true, Health.State.NO_NETWORK, true, false, false), NetState.Kind.NO_INTERNET);
        same(NetState.of(true, Health.State.NO_INTERNET, true, false, false), NetState.Kind.NO_INTERNET);
        same(NetState.of(true, Health.State.ALLOWED_ONLY, true, false, false), NetState.Kind.APPROVED_ONLY);
        same(NetState.of(true, Health.State.OFF, false, false, Boolean.TRUE), NetState.Kind.APPROVED_ONLY);
        same(NetState.of(true, Health.State.OFF, false, false, Boolean.FALSE), NetState.Kind.ORDINARY);
        same(NetState.of(true, Health.State.OFF, false, true, null), NetState.Kind.APPROVED_ONLY);

        Texts.use("ru");
        same(NetState.homeLine(NetState.Kind.UNKNOWN), "");
        same(NetState.homeLine(NetState.Kind.ORDINARY), "Сеть обычная");
        same(NetState.homeLine(NetState.Kind.APPROVED_ONLY), "Здесь открываются только разрешённые сайты");
        same(NetState.homeLine(NetState.Kind.NO_INTERNET), "Нет интернета");
        same(NetState.pageLine(NetState.Kind.UNKNOWN), "Эта сеть ещё не проверялась");

        same(NetState.servers(1), "1 сервер");
        same(NetState.servers(2), "2 сервера");
        same(NetState.servers(5), "5 серверов");
        same(NetState.servers(11), "11 серверов");
        same(NetState.servers(21), "21 сервер");
        same(NetState.servers(24), "24 сервера");

        same(NetState.updated(0, now, utc, null), "");
        same(NetState.updated(today, now, utc, null), "обновлён сегодня в 14:05");
        same(NetState.updated(yesterday, now, utc, null), "обновлён вчера в 09:45");
        same(NetState.updated(older, now, utc, "10 дек., 08:15"), "обновлён 10 дек., 08:15");
        same(NetState.updated(older, now, utc, ""), "обновлён 10.12 08:15");

        same(NetState.reserveSummary(24, today, now, utc, null), "Запас готов: 24 сервера, обновлён сегодня в 14:05");
        same(NetState.reserveSummary(0, today, now, utc, null), "Запаса пока нет");
        same(NetState.reserveSummary(5, 0, now, utc, null), "Запас готов: 5 серверов");

        same(NetState.moreSummary(NetState.Kind.APPROVED_ONLY, 24, false), "Только разрешённые сайты");
        same(NetState.moreSummary(NetState.Kind.NO_INTERNET, 24, false), "Нет интернета");
        same(NetState.moreSummary(NetState.Kind.ORDINARY, 24, false), "Обычная, запас готов");
        same(NetState.moreSummary(NetState.Kind.ORDINARY, 0, false), "Обычная, без запаса");
        same(NetState.moreSummary(NetState.Kind.UNKNOWN, 24, false), "Запас готов");
        same(NetState.moreSummary(NetState.Kind.UNKNOWN, 0, false), "Запаса пока нет");
        same(NetState.moreSummary(NetState.Kind.UNKNOWN, 0, true), "Готовим запас");

        same(NetState.progressText(false, 0, 0), "Загружаем списки серверов…");
        same(NetState.progressText(true, 0, 0), "Проверяем серверы…");
        same(NetState.progressText(true, 3, 20), "Проверяем серверы: 3 из 20");

        Texts.use("en");
        same(NetState.homeLine(NetState.Kind.UNKNOWN), "");
        same(NetState.homeLine(NetState.Kind.ORDINARY), "Ordinary network");
        same(NetState.homeLine(NetState.Kind.APPROVED_ONLY), "Only approved sites open here");
        same(NetState.homeLine(NetState.Kind.NO_INTERNET), "No internet");
        same(NetState.pageLine(NetState.Kind.UNKNOWN), "Not checked in this network yet");

        same(NetState.servers(1), "1 server");
        same(NetState.servers(2), "2 servers");
        same(NetState.servers(24), "24 servers");

        same(NetState.updated(today, now, utc, null), "updated today at 14:05");
        same(NetState.updated(yesterday, now, utc, null), "updated yesterday at 09:45");
        same(NetState.updated(older, now, utc, "Dec 10, 08:15"), "updated Dec 10, 08:15");

        same(NetState.reserveSummary(24, today, now, utc, null), "Reserve ready: 24 servers, updated today at 14:05");
        same(NetState.reserveSummary(0, today, now, utc, null), "No reserve yet");

        same(NetState.moreSummary(NetState.Kind.APPROVED_ONLY, 24, false), "Approved sites only");
        same(NetState.moreSummary(NetState.Kind.NO_INTERNET, 24, false), "No internet");
        same(NetState.moreSummary(NetState.Kind.ORDINARY, 24, false), "Ordinary, reserve ready");
        same(NetState.moreSummary(NetState.Kind.ORDINARY, 0, false), "Ordinary, no reserve");
        same(NetState.moreSummary(NetState.Kind.UNKNOWN, 24, false), "Reserve ready");
        same(NetState.moreSummary(NetState.Kind.UNKNOWN, 0, false), "No reserve yet");
        same(NetState.moreSummary(NetState.Kind.UNKNOWN, 0, true), "Preparing reserve");

        same(NetState.progressText(false, 0, 0), "Loading server lists…");
        same(NetState.progressText(true, 0, 0), "Checking servers…");
        same(NetState.progressText(true, 3, 20), "Checking servers: 3 of 20");
        System.out.println("NetState OK");
    }
}
