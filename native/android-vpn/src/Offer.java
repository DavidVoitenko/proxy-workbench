// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.List;

/** What the pages say and offer when something does not work, without Android, so tests can go through every case. */
final class Offer {
    private Offer() { }

    /**
     * One sentence about a search or a session that failed: what has happened and, where the person can change it, what
     * to do. `code` is a reason of AutoWay or a state of Health. No network is not a block, and neither is a silent key.
     */
    static String sentence(String code, boolean ownKeys) {
        switch (code) {
            case "no_network": case "network_changed": return "fail_network";
            case "no_internet": return "fail_internet";
            case "allowed_only": return "fail_limited";
            case "no_key": return ownKeys ? "fail_keys" : "fail_unclear";
            case "bypass_fails": return "fail_blocked";
            case "consent_required": return "fail_consent";
            case "vpn_is_on": return "error_vpn_on";
            case "not_saved": return "error_storage";
            default: return "fail_unclear";
        }
    }

    /** The quiet button under "try again". Without a network a key is no help, but the settings are. */
    static String second(String sentence) { return sentence.equals("fail_network") || sentence.equals("fail_internet") ? "give_hotspot" : "home_key"; }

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
