// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.state.Json;

/** The same restrictions apply to share links, transferred pools and saved pairs. */
public final class ShadowTls {
    private ShadowTls() { }

    private static final Pattern ENCRYPTION = Pattern.compile("mlkem768x25519plus\\.(?:native|xorpub|random)\\.[01]rtt\\."
        + "(?:100(?:-(?:3[5-9]|[4-9][0-9]|[1-9][0-9]{2,3})){2}\\.(?:[0-9]{1,3}-[0-9]{1,4}-[0-9]{1,4}\\.){0,11})?"
        + "(?:[a-zA-Z0-9_-]{43}|[a-zA-Z0-9_-]{1579})(?:\\.(?:[a-zA-Z0-9_-]{43}|[a-zA-Z0-9_-]{1579}))*+");

    static void check(Map<String, Object> options) {
        Map<String, Object> shadow = Json.object(options.get("shadow-tls-opts"));
        if (!shadow.containsKey("version")) shadow.put("version", 2L);
        Object password = shadow.get("password");
        if (shadow.size() != 2 || !Arrays.asList(1L, 2L, 3L).contains(shadow.get("version"))
                || !(password instanceof String) || ((String) password).isEmpty()
                || ((String) password).matches("(?s).*[\\r\\n\\u0085\\u2028\\u2029].*")) throw new OpenNodes.Failure("invalid_plugin");
        String kind = (String) options.get("type");
        if (options.containsKey("reality-opts") || (kind.equals("vless") || kind.equals("vmess")) && !Boolean.TRUE.equals(options.get("tls")))
            throw new OpenNodes.Failure("unsupported_security");
        if (kind.equals("vmess")) {
            options.putIfAbsent("alterId", 0L);
            options.putIfAbsent("cipher", "auto");
            Object aid = options.get("alterId");
            if (!(aid instanceof Long) || (Long) aid < 0 || (Long) aid > 65535 || !(options.get("cipher") instanceof String))
                throw new OpenNodes.Failure("invalid_field");
        }
        if (options.containsKey("encryption") && !"none".equals(options.get("encryption")) && !protectedInside(options, true))
            throw new OpenNodes.Failure("invalid_field");
        if (!(options.getOrDefault("network", "") instanceof String)) throw new OpenNodes.Failure("invalid_field");
        String network = ((String) options.getOrDefault("network", "")).toLowerCase(Locale.ROOT);
        Object alpn = options.get("alpn");
        if (alpn != null && (!(alpn instanceof List) || !((List<?>) alpn).stream().allMatch(String.class::isInstance)))
            throw new OpenNodes.Failure("invalid_field");
        if ("mkcp".equals(network) || "kcp".equals(network) || ("xhttp".equals(network) || "splithttp".equals(network))
                && (Collections.singletonList("h3").equals(alpn) || options.containsKey("xhttp-opts")
                && Json.object(options.get("xhttp-opts")).containsKey("download-settings"))) throw new OpenNodes.Failure("unsupported_transport");
        for (String field : new String[]{"sni", "servername", "name-cert-verify"}) {
            Object name = options.get(field);
            if (name != null && (!(name instanceof String) || !((String) name).matches("[a-zA-Z0-9_.:-]{1,253}")))
                throw new OpenNodes.Failure("invalid_field");
        }
        for (String field : new String[]{"fingerprint", "client-fingerprint"})
            if (options.containsKey(field) && !(options.get(field) instanceof String)) throw new OpenNodes.Failure("invalid_field");
        if (options.containsKey("skip-cert-verify") && !(options.get("skip-cert-verify") instanceof Boolean))
            throw new OpenNodes.Failure("invalid_field");
        if (options.containsKey("ech-opts")) {
            Map<String, Object> ech = Json.object(options.get("ech-opts"));
            if (!(ech.getOrDefault("enable", false) instanceof Boolean) || !(ech.getOrDefault("config", "") instanceof String))
                throw new OpenNodes.Failure("invalid_ech");
            if (ech.containsKey("config")) ech.remove("query-server-name");
            else if (Boolean.TRUE.equals(ech.get("enable")) && ech.containsKey("query-server-name"))
                ech.put("query-server-name", OpenNodes.host(ech.get("query-server-name")));
        }
        OpenLinks.tls(options);
    }

    /** A public password or the cover site's certificate cannot identify this server. */
    public static boolean protectedInside(Map<String, Object> options, boolean own) {
        if ("vless".equals(options.get("type"))) {
            Object encryption = options.get("encryption");
            return encryption instanceof String && ENCRYPTION.matcher((String) encryption).matches();
        }
        String cipher = String.valueOf(options.get("cipher")).toLowerCase(Locale.ROOT);
        return own && "vmess".equals(options.get("type"))
            && Arrays.asList("auto", "aes-128-gcm", "chacha20-poly1305", "aes-128-cfb").contains(cipher);
    }
}
