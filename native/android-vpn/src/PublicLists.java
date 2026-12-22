// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/**
 * Open lists of other people's servers, from proxy_workbench/unblock/public_sources.json inside the APK.
 * Nobody knows who runs them, so nothing is downloaded without the consent of the person, and every
 * node stays marked: the core uses it only when no key of the person answers.
 */
final class PublicLists {
    /** One list. `region` is a country code or "any", `purpose` is blocked or whitelist. */
    static final class Source {
        final String id, homepage, region, purpose, checked;
        final int nodes;                // on the day in `checked`
        private final List<String> addresses = new ArrayList<>();

        private Source(Map<String, Object> row) {
            id = Json.string(row, "id");
            homepage = Json.string(row, "homepage");
            region = row.get("region") == null ? "any" : Json.string(row, "region");
            purpose = Json.string(row, "purpose");
            checked = Json.string(row, "checked");
            nodes = (int) Json.number(row, "nodes");
            addresses.add(Json.string(row, "url"));
            addresses.addAll(Json.strings(row, "mirrors"));
        }
    }

    private PublicLists() { }

    static List<Source> read(String catalog) {
        List<Source> result = new ArrayList<>();
        for (Object item : Json.list(Json.read(catalog), "sources")) {
            Map<String, Object> row = Json.object(item);
            // The phone does not read Clash files.
            if (!"clash".equals(row.get("format"))) result.add(new Source(row));
        }
        return Collections.unmodifiableList(result);
    }

    /** Lists made for a country first, then the general ones. `limited`: the network opens only approved sites. */
    static List<Source> suited(List<Source> all, String region, boolean limited) {
        List<Source> result = new ArrayList<>();
        for (Source source : all) if (source.region.equals(region) && source.purpose.equals("whitelist") == limited) result.add(source);
        for (Source source : all) if (!limited && source.purpose.equals("blocked") && !source.region.equals(region)
            && !source.region.matches("[a-z]{2}")) result.add(source);
        return result;
    }

    /** Takes a list from the first address that has it. The result goes through the usual review. */
    static OpenNodes.Import fetch(Source source, boolean consent, Updates.Source network) {
        if (!consent) throw new OpenNodes.Failure("consent_required");
        for (String address : source.addresses) {
            ByteArrayOutputStream text = new ByteArrayOutputStream();
            try {
                network.download(address, OpenNodes.MAX_BYTES, text);
                return OpenNodes.parse(OpenLinks.text(text.toByteArray())).ofStrangers();
            } catch (IOException | OpenNodes.Failure broken) {
                OpenNodes.Failure.passOn(broken); // else a mirror may be blocked or answer with a page about it
            }
        }
        throw new OpenNodes.Failure("subscription_unreachable");
    }
}
