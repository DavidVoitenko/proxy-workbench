// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Sites that have to open. The person writes down a few, and the app connects only through a server that opens all of them. A
 * search treats them like the ticked services, engine/must.go reads the answers. No Android here.
 */
final class Must {
    static final int MOST = 4;
    /** Before the name of a site among the names of services. */
    static final String SITE = "site:";

    private Must() { }

    /** What the core has to know about one of them. */
    static Map<String, Object> question(String id) {
        Map<String, Object> probe = new LinkedHashMap<>(), question = new LinkedHashMap<>();
        probe.put("URL", "https://" + id.substring(SITE.length()) + "/");
        probe.put("Method", "GET");
        probe.put("Contains", "");
        probe.put("Statuses", Collections.singletonList(200L));
        question.put("ID", id);
        question.put("Page", true);
        question.put("Probes", Collections.singletonList(probe));
        return question;
    }

    /** The line of the main page about the server in use, or null while it has not been asked. `codes`: the answers of the core. */
    static String text(List<String> sites, Map<String, String> codes) {
        List<String> opened = new ArrayList<>(), closed = new ArrayList<>();
        for (String site : sites) {
            String code = codes.get(SITE + site);
            if (code != null) (code.isEmpty() ? opened : closed).add(Lang.quoted(site));
        }
        if (!closed.isEmpty()) return Lang.t("must_closed", String.join(", ", closed));
        return opened.isEmpty() ? null : Lang.t("must_opens", String.join(", ", opened));
    }

    static boolean closed(List<String> sites, Map<String, String> codes) {
        for (String site : sites) if (!codes.getOrDefault(SITE + site, "").isEmpty()) return true;
        return false;
    }

    /** Why a search for them has ended. */
    static String none(List<String> sites) {
        List<String> names = new ArrayList<>();
        for (String site : sites) names.add(Lang.quoted(site));
        return Lang.t("must_none", String.join(", ", names));
    }
}
