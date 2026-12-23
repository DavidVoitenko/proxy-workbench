// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * A task of the desktop wizard "Entry", proxy_workbench/unblock/servers/entry_wizard.py. The phone greets a
 * few addresses from the mobile network and returns what it saw, without a verdict.
 *
 * Somebody else may have written the task. Show target() before the check. The core accepts no
 * other sites than SITES and CONTROL, so a task cannot make the phone open a page of its author.
 */
public final class EntryTask {
    public static final String TASK = "pwb-entry://task/", RESULT = "pwb-entry://result/";
    public static final List<String> OUTCOMES = Arrays.asList("passed", "no_tcp", "refused", "unreachable", "tls_silent", "tls_reset",
        "tls_partial", "not_tls");
    private static final List<String> SITES = Arrays.asList("ya.ru", "vk.com", "max.ru", "ozon.ru");
    private static final List<List<String>> CONTROL = Arrays.asList(Arrays.asList("github.com", "github.com"),
        Arrays.asList("www.wikipedia.org", "www.wikipedia.org"), Arrays.asList("1.1.1.1", "one.one.one.one"),
        Arrays.asList("8.8.8.8", "dns.google"), Arrays.asList("9.9.9.9", "dns.quad9.net"));
    private static final int MAX_MESSAGE = 8192;

    final String id;
    final long until;               // Unix time, a hint: the clock of a phone may be wrong
    final int timeout;
    public final String address;           // the server to look at, or null when only the network is checked
    final int port;
    public final List<String> names;
    private final List<String> sites = new ArrayList<>();
    private final List<List<String>> control = new ArrayList<>();

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    public static boolean recognized(String text) { return text.trim().startsWith(TASK); }

    public EntryTask(String text) {
        String line = text.trim();
        if (line.length() > MAX_MESSAGE) throw bad("invalid_task");
        try {
            if (line.startsWith(TASK)) line = new String(Base64.getUrlDecoder().decode(line.substring(TASK.length())), StandardCharsets.UTF_8);
            Map<String, Object> body = Json.read(line);
            id = Json.string(body, "id");
            if (!"entry-task".equals(body.get("pwb")) || !id.matches("[A-Za-z0-9_-]{8,64}")) throw bad("invalid_task");
            if (Json.number(body, "v") != 1) throw bad("newer_task");
            until = body.get("until") instanceof Long ? (Long) body.get("until") : 0;
            long wait = Json.number(body, "timeout");
            for (String name : Json.strings(body, "sites")) sites.add(OpenNodes.host(name));
            for (Object pair : Json.list(body, "control")) control.add(Arrays.asList(((List<?>) pair).toArray(new String[0])));
            boolean known = SITES.containsAll(sites) && CONTROL.containsAll(control) && sites.size() >= 1 && sites.size() <= 8
                && control.size() >= 1 && control.size() <= 8 && wait >= 1 && wait <= 15;
            timeout = (int) wait;
            List<String> wanted = new ArrayList<>();
            if (body.get("target") == null) {
                address = null;
                port = 0;
            } else {
                Map<String, Object> target = Json.object(body.get("target"));
                address = OpenNodes.host(target.get("address"));
                port = (int) Json.number(target, "port");
                for (String name : Json.strings(target, "names")) wanted.add(OpenNodes.host(name));
                known = known && isPublic(address) && port >= 1 && port <= 65535 && !wanted.isEmpty() && wanted.size() <= 12;
            }
            names = Collections.unmodifiableList(wanted);
            if (!known) throw bad("invalid_task");
        } catch (OpenNodes.Failure failure) {
            throw failure.code.equals("newer_task") ? failure : bad("invalid_task");
        } catch (ClassCastException | IllegalArgumentException | ArrayStoreException | NullPointerException broken) {
            throw bad("invalid_task");
        }
    }

    /** A literal address of the public internet. Anything else could be a device at home. */
    public static boolean isPublic(String text) {
        if (!OpenNodes.literal(text)) return false;
        try {
            byte[] raw = InetAddress.getByName(text).getAddress(); // a literal address asks no DNS
            if (raw.length == 4) return isPublic(raw);
            int first = (raw[0] & 255) << 8 | raw[1] & 255;
            if (first == 0x64 && (raw[2] & 255) == 0xff && (raw[3] & 255) == 0x9b)      // NAT64 leads to the address inside
                return zero(raw, 4, 12) && isPublic(Arrays.copyOfRange(raw, 12, 16));
            boolean special = first == 0x2001 && ((raw[2] & 255) < 2 || (raw[2] & 255) == 0x0d && (raw[3] & 255) == 0xb8)
                || first == 0x2002 || first == 0x3fff && (raw[2] & 0xf0) == 0;
            return (first & 0xe000) == 0x2000 && !special;
        } catch (UnknownHostException impossible) {
            return false;
        }
    }

    private static boolean zero(byte[] raw, int from, int to) {
        for (int i = from; i < to; i++) if (raw[i] != 0) return false;
        return true;
    }

    private static boolean isPublic(byte[] raw) {
        int a = raw[0] & 255, b = raw[1] & 255, c = raw[2] & 255, d = raw[3] & 255;
        return !(a == 0 || a == 10 || a == 127 || a >= 224 || a == 100 && b >= 64 && b < 128 || a == 169 && b == 254
            || a == 172 && b >= 16 && b < 32 || a == 192 && b == 168 || a == 192 && b == 0 && (c == 0 || c == 2)
            || a == 198 && (b == 18 || b == 19 || b == 51 && c == 100) || a == 203 && b == 0 && c == 113
            || a == 168 && b == 63 && c == 129 && d == 16);
    }

    public boolean expired(long unixTime) { return until > 0 && unixTime > until; }

    /** What the person approves: an address of a stranger is about to see this phone. */
    public String target() { return address == null ? null : (address.indexOf(':') < 0 ? address : "[" + address + "]") + ":" + port; }

    /** The body for the core, engine/look.go. */
    public Map<String, Object> request() {
        Map<String, Object> task = new LinkedHashMap<>();
        task.put("Timeout", (long) timeout);
        task.put("Sites", sites);
        task.put("Control", control);
        if (address != null) {
            Map<String, Object> target = new LinkedHashMap<>();
            target.put("Address", address);
            target.put("Port", (long) port);
            target.put("Names", names);
            task.put("Target", target);
        }
        return task;
    }

    /** The link that goes back to the desktop. `link` is mobile, wifi, other or unknown. */
    public String answer(Map<String, Object> seen, String link) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("pwb", "entry-result");
        body.put("v", 1L);
        body.put("id", id);
        body.put("vpn", false); // the check refuses to start while a VPN is on
        body.put("link", link);
        body.put("sites", outcomes(seen, "sites", sites.size()));
        body.put("control", outcomes(seen, "control", control.size()));
        body.put("target", outcomes(seen, "target", names.size()));
        return RESULT + Base64.getUrlEncoder().withoutPadding().encodeToString(Json.text(body).getBytes(StandardCharsets.US_ASCII));
    }

    private static List<Object> outcomes(Map<String, Object> seen, String name, int size) {
        List<Object> list = new ArrayList<>(Json.list(seen, name));
        for (Object word : list) if (word != null && !OUTCOMES.contains(word)) throw bad("invalid_result");
        if (list.size() != size || size > 0 && Collections.frequency(list, null) == size) throw bad("invalid_result");
        return list;
    }
}
