// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Sites that have to open. The person writes down a few, and the app connects only through a server that opens all of them. A
 * search treats them like the ticked services, and Site in engine/services.go reads the answers. No Android here.
 */
public final class Must {
    public static final int MOST = 4;
    private Must() { }

    /** The line of the main page about the server in use, or null while it has not been asked. `codes`: the answers of the core. */
    public static String text(List<String> sites, Map<String, String> codes) {
        List<String> opened = new ArrayList<>(), closed = new ArrayList<>();
        for (String site : sites) {
            String code = codes.get(site);
            if (code != null) (code.isEmpty() ? opened : closed).add(site);
        }
        if (!closed.isEmpty()) return Lang.t("must_closed", names(closed));
        return opened.isEmpty() ? null : Lang.t("must_opens", names(opened));
    }

    public static boolean closed(List<String> sites, Map<String, String> codes) {
        for (String site : sites) if (!codes.getOrDefault(site, "").isEmpty()) return true;
        return false;
    }

    /** Why a search for them has ended. */
    public static String none(List<String> sites) { return Lang.t("must_none", names(sites)); }

    private static String names(List<String> sites) {
        List<String> names = new ArrayList<>();
        for (String site : OpenNodes.spoken(sites)) names.add(Lang.quoted(site));
        return String.join(", ", names);
    }
}
