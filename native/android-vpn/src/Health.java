// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/**
 * What the screen may say about an open session. A started service is never called a connection:
 * CONNECTED and BYPASS need a page that came through this session, see engine/health.go.
 */
final class Health {
    enum State {
        OFF,
        STARTING,       // the service is up, nothing has answered yet
        CONNECTED,      // a page came through a key
        BYPASS,         // a blocked site opened without a server
        BYPASS_FAILS,   // the bypass runs, the internet works, but no blocked site opened
        SEARCHING,      // the key that worked does not answer, another one is being chosen
        NO_NETWORK,     // the phone has no network
        NO_INTERNET,    // there is a network, but nothing answers in it
        ALLOWED_ONLY,   // the network opens only approved sites
        NO_KEY,         // the internet works, but no key answers
        UNCLEAR,        // something answers, and it proves nothing
        STOPPED         // Android or a changed app ended the session
    }

    /** Ask for the state again after this time, when no network has come yet. */
    static final long FIRST_MS = 1_500;
    /** The order of siteURLs in engine/policy.go. */
    static final String[] SITES = {"YouTube", "Discord", "Instagram"};
    static final Health OFF = new Health(State.OFF, null, false, 0, false, true, Collections.emptyList(), 0);

    final State state;
    final String server;        // the name of the key in use, or null
    final boolean stranger;     // that key comes from a public list: no passwords or card details through it
    final int ms;               // of the last page that came the whole way
    final boolean cut;          // the network stops long downloads, so some sites may not open
    final boolean ordinary;     // sites that need no key open now. False means that all traffic is closed
    final List<String> sites;   // test sites that opened without a server
    final long since;           // SystemClock.elapsedRealtime() of the last change of state

    private Health(State state, String server, boolean stranger, int ms, boolean cut, boolean ordinary, List<String> sites, long since) {
        this.state = state;
        this.server = server;
        this.stranger = stranger;
        this.ms = ms;
        this.cut = cut;
        this.ordinary = ordinary;
        this.sites = sites;
        this.since = since;
    }

    /** Whether blocked sites are expected to open. */
    boolean good() { return state == State.CONNECTED || state == State.BYPASS; }

    /** The app is still working on it, so the screen shows progress and not an error. */
    boolean busy() { return state == State.STARTING || state == State.SEARCHING; }

    static Health stopped(long now) { return new Health(State.STOPPED, null, false, 0, false, true, Collections.emptyList(), now); }

    /** The state after an event. `report` belongs to the current attempt or is null. */
    static Health of(OpenNodes nodes, Recovery.Phase phase, OpenNodes.Report report, Health before, long now) {
        boolean alone = nodes.mode == OpenNodes.Mode.ALONE, works = phase == Recovery.Phase.WORKS;
        State state;
        String server = null;
        boolean stranger = false;
        List<String> sites = new ArrayList<>();
        // Android names the network a moment after the start, so the first words are not "no network".
        if (phase == Recovery.Phase.WAITING) state = before.state == State.OFF || before.state == State.STOPPED
            || before.state == State.STARTING && now - before.since < FIRST_MS ? State.STARTING : State.NO_NETWORK;
        else if (phase == Recovery.Phase.HELD || phase == Recovery.Phase.HALTED) state = State.STOPPED;
        else if (phase == Recovery.Phase.SETTLING || phase == Recovery.Phase.CHECKING)
            state = !alone && (before.good() || before.state == State.SEARCHING) ? State.SEARCHING : State.STARTING;
        else if (report == null) state = works ? State.STARTING : State.UNCLEAR;
        else if (!report.why.isEmpty()) state = reason(report.why);
        else if (works && report.real > 0 && (alone || report.now >= 0 && report.now < nodes.nodes.size()))
            state = alone ? State.BYPASS : State.CONNECTED;
        else state = !works ? State.UNCLEAR
            : !alone && (before.good() || before.state == State.SEARCHING) ? State.SEARCHING : State.STARTING;
        if (state == State.CONNECTED) {
            server = nodes.nodes.get(report.now).name;
            stranger = nodes.strangers.contains(nodes.nodes.get(report.now).key);
        }
        if (state == State.BYPASS) for (Map.Entry<Integer, Integer> row : report.sites.entrySet())
            if (row.getValue() > 0 && row.getKey() < SITES.length) sites.add(SITES[row.getKey()]);
        boolean proven = state == State.CONNECTED || state == State.BYPASS;
        return new Health(state, server, stranger, proven ? report.real : 0, proven && report.cut, works && (alone || !nodes.everything),
            Collections.unmodifiableList(sites), state == before.state ? before.since : now);
    }

    private static State reason(String why) {
        switch (why) {
            case "offline": return State.NO_INTERNET;
            case "allowed_only": return State.ALLOWED_ONLY;
            case "keys": return State.NO_KEY;
            case "blocked": return State.BYPASS_FAILS;
            default: return State.UNCLEAR;
        }
    }

    /** One short line for the main screen. */
    String title() {
        switch (state) {
            case OFF: return Lang.t("Отключено", "Off");
            case STARTING: return Lang.t("Проверяем соединение", "Checking the connection");
            case CONNECTED: return Lang.t("Подключено", "Connected");
            case BYPASS: return Lang.t("Обход включён", "Bypass is on");
            case BYPASS_FAILS: return Lang.t("Обход здесь не помогает", "The bypass does not help here");
            case SEARCHING: return Lang.t("Ищем рабочий ключ", "Looking for a working key");
            case NO_NETWORK: return Lang.t("Нет сети", "No network");
            case NO_INTERNET: return Lang.t("Интернет не отвечает", "The internet does not answer");
            case ALLOWED_ONLY: return Lang.t("Открываются только разрешённые сайты", "Only approved sites open");
            case NO_KEY: return Lang.t("Ни один ключ не отвечает", "No key answers");
            case UNCLEAR: return Lang.t("Соединение не подтверждено", "The connection is not confirmed");
            default: return Lang.t("VPN остановлен", "The VPN has stopped");
        }
    }

    /** What it means and what to do, without a promise that nobody has checked. */
    String detail() {
        String closed = ordinary ? Lang.t(" Обычные сайты открываются, заблокированные закрыты.",
            " Ordinary sites open, blocked ones stay closed.") : Lang.t(" Пока сайты закрыты.", " Sites are closed for now.");
        switch (state) {
            case OFF: return "";
            case STARTING: return Lang.t("Это займёт несколько секунд.", "This takes a few seconds.");
            case CONNECTED: return cut
                ? Lang.t("Сеть обрывает длинные загрузки. Часть сайтов может не открыться, помогает другой ключ.",
                    "The network cuts long downloads. Some sites may not open, another key can help.")
                : stranger ? Lang.t("Это сервер незнакомца. Не вводите через него пароли и данные карт.",
                    "This is a stranger’s server. Do not enter passwords or card details through it.")
                : Lang.t("Можно открывать сайты.", "You can open sites.");
            case BYPASS: return Lang.t("Открываются: ", "These open: ") + String.join(", ", sites) + ".";
            case BYPASS_FAILS: return Lang.t("Заблокированные сайты не открылись. Нужен ключ.",
                "Blocked sites did not open. You need a key.");
            case SEARCHING: return Lang.t("Прежнее соединение пропало.", "The previous connection was lost.") + closed;
            case NO_NETWORK: return Lang.t("Включите Wi-Fi или мобильный интернет. Дальше приложение подключится само.",
                "Turn on Wi-Fi or mobile data. The app will then connect by itself.");
            case NO_INTERNET: return Lang.t("Сеть есть, но в ней ничего не открывается. Проверьте счёт или вход в сеть Wi-Fi.",
                "There is a network, but nothing opens in it. Check your balance or the Wi-Fi sign-in page.");
            case ALLOWED_ONLY: return Lang.t("Оператор закрыл всё, кроме своего списка. Нужен ключ с адресом из этого списка.",
                "The operator has closed everything except its list. You need a key with an address from that list.");
            case NO_KEY: return Lang.t("Интернет работает. Обновите ключи или добавьте новый.",
                "The internet works. Refresh your keys or add a new one.") + closed;
            case UNCLEAR: return Lang.t("Приложение повторит проверку само.", "The app will check again by itself.") + closed;
            default: return Lang.t("Подключитесь снова.", "Connect again.");
        }
    }

    /** The line for the notification and for the present screen. */
    String line() {
        String text = title();
        if (state == State.CONNECTED) text += " · " + server + " · " + ms + Lang.t(" мс", " ms");
        else if (state == State.BYPASS) text += " · " + String.join(", ", sites);
        return text + (cut || stranger || state == State.NO_KEY || state == State.ALLOWED_ONLY || state == State.BYPASS_FAILS ? ". " + detail() : "");
    }
}
