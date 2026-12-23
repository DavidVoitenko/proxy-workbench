// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import org.proxyworkbench.vpn.search.AutoWay.Way;
import org.proxyworkbench.vpn.search.AutoWay;

/** The steps of a search for people, and how much of it is behind. The ring never goes back in one search. */
public final class Progress {
    private Moment.Step step = Moment.Step.NETWORK;
    private int done, total;
    private float fraction;

    public Moment.Step step() { return step; }
    public int done() { return done; }
    public int total() { return total; }
    public float fraction() { return fraction; }

    public void begin() {
        step = Moment.Step.NETWORK;
        done = total = 0;
        fraction = 0;
    }

    /**
     * `opening`: a page is being opened with what was found. `done` of `total` servers have been tested. How long a
     * way takes is unknown, so its limit of time stands for it, and the tests count where there are any.
     */
    public void look(AutoWay search, boolean opening, int done, int total) {
        Way way = search.current();
        if (way == null) return;
        boolean sites = opening || way == Way.WITHOUT_SERVER;
        step = sites ? Moment.Step.SITES : Moment.Step.SERVERS;
        this.done = sites ? 0 : Math.min(done, total);
        this.total = sites ? 0 : total;
        double time = search.share(), inside = way == Way.WITHOUT_SERVER ? time : way == Way.TOR ? opening ? .9 : .9 * done / Math.max(1, total) : opening ? .6 + .4 * time : total > 0 ? .1 + .5 * done / total : .1 * time;
        fraction = Math.max(fraction, (float) Math.min(.98, .05 + .95 * search.behind(Math.min(1, inside))));
    }
}
