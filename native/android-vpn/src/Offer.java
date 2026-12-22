// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * What the pages offer next, without Android, so tests can go through every state. A state that a person can
 * change has a button for it, and no button takes away what works.
 */
enum Offer {
    ADD_KEY("add_key"), NO_KEY("no_key"), USE_KEYS("use_keys"), AUTOMATIC("keys_auto"), REFRESH("subscription_refresh"),
    OTHER_ADDRESS("other_address"), NETWORK("give_hotspot");

    /** The name of its text. */
    final String label;

    Offer(String label) { this.label = label; }

    /** Under the state of a running session, at most two, the most useful first. */
    static List<Offer> running(OpenNodes state, Health health) {
        boolean keys = !state.nodes.isEmpty(), alone = state.mode == OpenNodes.Mode.ALONE;
        switch (health.state) {
            case NO_NETWORK: case NO_INTERNET:
                return Collections.singletonList(NETWORK);
            case NO_KEY: case ALLOWED_ONLY: case BYPASS_FAILS:
                if (!keys) return Arrays.asList(ADD_KEY, NO_KEY);
                if (alone) return Arrays.asList(USE_KEYS, ADD_KEY);
                List<Offer> offers = new ArrayList<>();
                // One silent key was chosen by hand, so the app may not try the others by itself.
                if (state.mode == OpenNodes.Mode.PICKED && state.nodes.size() > 1) offers.add(AUTOMATIC);
                if (state.subscription != null) offers.add(REFRESH);
                if (offers.size() < 2) offers.add(ADD_KEY);
                return offers;
            case CONNECTED:
                return health.cut ? Collections.singletonList(OTHER_ADDRESS) : Collections.emptyList();
            case BYPASS:
                return keys ? Collections.singletonList(USE_KEYS) : Collections.emptyList();
            default: // the app is at work, and there is nothing to do
                return Collections.emptyList();
        }
    }

    /**
     * Steps after the check of a site. `keyWorks`: a key connects this phone right now. Then the way without a
     * server is no advice: it would turn the key off and show the person's own address to every site.
     */
    static List<SiteCheck.Step> site(SiteCheck site, boolean hasKeys, boolean keyWorks) {
        List<SiteCheck.Step> steps = new ArrayList<>(site.steps(hasKeys));
        if (keyWorks && steps.remove(SiteCheck.Step.TURN_ON_BYPASS) && !steps.contains(SiteCheck.Step.CONNECT))
            steps.add(0, SiteCheck.Step.CONNECT);
        return steps;
    }
}
