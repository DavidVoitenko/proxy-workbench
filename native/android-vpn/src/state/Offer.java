// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.check.SiteCheck;

/** What the page about a site offers, without Android, so tests can go through every case. */
public final class Offer {
    private Offer() { }

    /**
     * Steps after the check of a site. `keyWorks`: a key connects this phone right now. Then the way without a
     * server is no advice: it would turn the key off and show the person's own address to every site.
     */
    public static List<SiteCheck.Step> site(SiteCheck site, boolean hasKeys, boolean keyWorks) {
        List<SiteCheck.Step> steps = new ArrayList<>(site.steps(hasKeys));
        if (keyWorks && steps.remove(SiteCheck.Step.TURN_ON_BYPASS) && !steps.contains(SiteCheck.Step.CONNECT))
            steps.add(0, SiteCheck.Step.CONNECT);
        return steps;
    }
}
