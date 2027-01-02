// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Usage;

/**
 * What the VPN of this phone has done, in the words of a closed list: when, what, why and which country. There is no place in it
 * for a site, an address, the name of a server or of a network, so none can get in. No Android here, EventsStore keeps the list.
 */
public final class Events {
    /** Whatever is older leaves the list, wherever it is kept. */
    public static final long KEEP_MS = 7 * 86_400_000L;
    static final int MOST = 500;
    /** A shorter loss is over before anybody could notice it. */
    static final long DIP_MS = 10_000;

    public enum What {
        CONNECTED("daily_ev_connected"),
        CHANGED("daily_ev_changed"),    // another server
        LOST("daily_ev_lost"),          // no server answers, and sites that need none still open
        CLOSED("daily_ev_closed"),      // nothing opens until a server answers
        WORKS("daily_ev_works"),        // the same connection is back
        NETWORK("daily_ev_network"),    // another Wi-Fi, mobile data, or the same one after a while without it
        NO_NETWORK("daily_ev_no_network"),
        OPEN("daily_ev_open"),          // sites see the address of this phone
        HIDDEN("daily_ev_hidden"),      // and now a server again
        PAUSED("daily_ev_paused"),
        OFF("daily_ev_off"),            // by the person
        ENDED("daily_ev_ended");        // by Android, another VPN or a failure

        final String text;
        What(String text) { this.text = text; }
    }

    /** Why a server was changed, or which kind of network it is now. */
    public enum Why {
        NONE(null),
        HAND("daily_why_hand"), SILENT("daily_why_silent"), ROTATE("daily_why_rotate"), BETTER("daily_why_better"),
        AWAY("daily_why_away"), UNSAFE("daily_why_unsafe"), BACK("daily_why_back"),
        WIFI("daily_why_wifi"), MOBILE("daily_why_mobile"), OTHER("daily_why_other");

        final String text;
        Why(String text) { this.text = text; }
    }

    public static final class Event {
        public final long at;           // System.currentTimeMillis()
        public final What what;
        public final Why why;
        public final String country;    // two letters, or null

        Event(long at, What what, Why why, String country) {
            this.at = at;
            this.what = what;
            this.why = why;
            this.country = country != null && Flag.country(country) ? country : null;
        }

        /** "Another server: Poland" */
        public String title() { return country == null ? Lang.t(what.text) : Lang.t("daily_ev_place", Lang.t(what.text), Countries.name(country)); }

        /** The reason or the kind of the network. Empty where the title says it all. */
        public String more() { return why.text == null ? "" : Lang.t(why.text); }

        @Override public String toString() { return at + " " + what + " " + why + (country == null ? "" : " " + country); }
    }

    // ---- The list ----

    private final List<Event> rows = new ArrayList<>(); // the oldest first

    /** Every line that this version knows. A damaged one leaves alone. */
    public static Events read(String saved, long now) {
        Events events = new Events();
        if (saved != null) for (String line : saved.split("\n")) {
            String[] parts = line.split(" ");
            if (parts.length < 3 || parts.length > 4) continue;
            try {
                events.rows.add(new Event(Long.parseLong(parts[0]), What.valueOf(parts[1]), Why.valueOf(parts[2]), parts.length == 4 ? parts[3] : null));
            } catch (IllegalArgumentException other) { /* of another version */ }
        }
        events.prune(now);
        return events;
    }

    public String save() {
        StringBuilder text = new StringBuilder();
        for (Event row : rows) text.append(row).append('\n');
        return text.toString();
    }

    /** Also what a clock that was put back has left in the future. One that is not set yet says nothing about the age of a line. */
    boolean prune(long now) {
        if (now < Usage.BORN) return false;
        boolean old = rows.removeIf(row -> now - row.at > KEEP_MS || row.at - now > 60_000);
        while (rows.size() > MOST) rows.remove(0);
        return old;
    }

    public List<Event> latest() {
        List<Event> all = new ArrayList<>(rows);
        Collections.reverse(all);
        return all;
    }

    public boolean isEmpty() { return rows.isEmpty(); }

    public void clear() {
        rows.clear();
        placeless = null;
    }

    /** In the order of time: a loss comes into the list after ten seconds, and something else may have happened since it began. */
    private Event add(long at, What what, Why why, String country) {
        Event row = new Event(at, what, why, country);
        int place = rows.size();
        while (place > 0 && rows.get(place - 1).at > at) place--;
        rows.add(place, row);
        return row;
    }

    // ---- The connection of now. Nothing of this is ever written ----

    private boolean on, told, shut;     // a connection has worked, its loss stands in the list, and nothing opened during it
    private String key, link;           // of the server and of the network. Only compared
    private Boolean open;               // sites see this phone
    private long lost, gone;            // since when no server answers, or there is no network. 0: neither
    private Event placeless;            // a connection of which sites have not told the country yet

    /** One message of the service. Every value describes this moment. */
    public static final class Facts {
        public Health.State state = Health.State.OFF;
        public boolean ordinary;        // sites that need no server open now
        public String key;              // of the server that carries the traffic, or null without one
        public String country;          // that sites see, or what the name of an own server says, or null while nobody has told
        public boolean seen;            // sites have told it
        public Boolean hidden;          // sites see the server and not this phone. Null: unknown, or the person has sent sites past it
        public String link;             // anything that tells two networks apart, or null without a network
        public Why kind = Why.OTHER;    // of that network
        public Why cause = Why.SILENT;  // why the server is another one, when it is
    }

    /** Whether the list has changed. */
    public boolean step(Facts facts, long now) {
        if (now < Usage.BORN) return false; // the connection comes into the list with the right time
        int before = rows.size();
        Event waiting = placeless;
        network(facts, now);
        if (facts.state == Health.State.CONNECTED || facts.state == Health.State.BYPASS) works(facts, now);
        else if (facts.state == Health.State.NO_NETWORK) {
            if (!told) lost = 0; // no server is to blame
        } else if (on && facts.state != Health.State.OFF && facts.state != Health.State.STARTING) {
            if (lost == 0) lost = now;
            shut = !facts.ordinary;
            silence(now);
        }
        return prune(now) | rows.size() != before | waiting != placeless;
    }

    /** A loss comes into the list when it is no dip any more. The messages may stop meanwhile, so the end of it asks once more. */
    private void silence(long now) {
        if (!on || told || lost == 0 || now - lost < DIP_MS) return;
        add(lost, shut ? What.CLOSED : What.LOST, Why.NONE, null);
        told = true;
    }

    private void network(Facts facts, long now) {
        if (facts.link == null && gone == 0) gone = now;
        if (on && gone > 0 && now - gone >= DIP_MS) {
            add(gone, What.NO_NETWORK, Why.NONE, null);
            gone = -1; // once
        }
        if (facts.link == null) return;
        boolean back = gone < 0;
        gone = 0;
        if (on && link != null && (back || !facts.link.equals(link))) add(now, What.NETWORK, facts.kind, null);
        link = facts.link;
    }

    private void works(Facts facts, long now) {
        String using = facts.key == null ? "" : facts.key;
        silence(now);
        if (!on) begin(now, What.CONNECTED, Why.NONE, facts);
        else if (!using.equals(key)) begin(now, What.CHANGED, facts.cause, facts);
        else {
            if (told) add(now, What.WORKS, Why.NONE, null);
            if (placeless != null && facts.seen) {
                int at = rows.lastIndexOf(placeless);
                if (at >= 0) rows.set(at, new Event(placeless.at, placeless.what, placeless.why, facts.country));
                placeless = null;
            }
        }
        on = true;
        told = false;
        lost = 0;
        key = using;
        Boolean seen = facts.state == Health.State.BYPASS ? Boolean.TRUE : facts.hidden == null ? null : !facts.hidden;
        if (seen == null || Objects.equals(seen, open)) return;
        if (seen) add(now, What.OPEN, Why.NONE, null);
        else if (open != null) add(now, What.HIDDEN, Why.NONE, null);
        open = seen;
    }

    private void begin(long now, What what, Why why, Facts facts) {
        Event row = add(now, what, why, facts.country);
        placeless = facts.key != null && !facts.seen ? row : null;
    }

    /** The session is over. One that has never worked leaves nothing behind. */
    public boolean ended(What what, long now) {
        boolean was = on && now >= Usage.BORN;
        if (now >= Usage.BORN) silence(now);
        if (was) add(now, what, Why.NONE, null);
        on = told = false;
        key = link = null;
        open = null;
        lost = gone = 0;
        placeless = null;
        prune(now);
        return was;
    }
}
