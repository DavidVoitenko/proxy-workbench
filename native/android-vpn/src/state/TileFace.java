// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;

/** What the button in the quick settings of Android shows, and what a tap on it does. No Android here, so the tests go through every state. */
public final class TileFace {
    public enum Tap {
        START,  // with the saved choice, without the window
        STOP,
        OPEN    // the app: something has to be asked first
    }

    public final boolean on;   // something runs or is on its way, so a tap ends it
    public final boolean lit;  // only after a page has really opened
    public final String text;  // the second line

    private TileFace(boolean on, boolean lit, String text) {
        this.on = on;
        this.lit = lit;
        this.text = text;
    }

    /**
     * `on`: the service runs or starts, or a search is under way. `failed`: the last attempt ended in vain. `country` is the
     * name of the country that sites have seen, or null while nobody has.
     */
    public static TileFace of(Health.State state, boolean on, boolean failed, String country) {
        if (!on) return new TileFace(false, false, Lang.t(failed ? "tile_failed" : "tile_off"));
        switch (state) {
            case CONNECTED: return new TileFace(true, true, country == null ? Lang.t("health_connected") : country);
            case BYPASS: return new TileFace(true, true, Lang.t("without_server"));
            case OFF: case STARTING: case SEARCHING: return new TileFace(true, false, Lang.t("tile_search"));
            case NO_NETWORK: return new TileFace(true, false, Lang.t("health_no_network"));
            default: return new TileFace(true, false, Lang.t("tile_failed"));
        }
    }

    /**
     * A search in place of a lost connection says "finding a server" like the page of the app, not "couldn't connect". Only an
     * old one that still answers, or a phone without a network, says more.
     */
    public static Health.State during(boolean search, boolean recovering, Health.State now) {
        boolean says = now == Health.State.CONNECTED || now == Health.State.BYPASS || now == Health.State.NO_NETWORK;
        return recovering ? says ? now : Health.State.SEARCHING : search ? Health.State.SEARCHING : now;
    }

    /**
     * `asked`: the person has answered the only question. `permitted`: Android allows this app a VPN, and none of another app
     * runs. `saved`: there is a choice that can start without the window.
     */
    public Tap tap(boolean asked, boolean permitted, boolean saved) {
        return on ? Tap.STOP : asked && permitted && saved ? Tap.START : Tap.OPEN;
    }

    /** The private pool has no Health of its own. */
    public static Health.State pool(Recovery.Phase phase) {
        if (phase == null) return Health.State.STARTING;
        switch (phase) {
            case WORKS: return Health.State.CONNECTED;
            case FAILED: case HELD: case HALTED: return Health.State.UNCLEAR;
            default: return Health.State.STARTING;
        }
    }
}
