// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.ClosedChannelException;
import java.nio.channels.NonWritableChannelException;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import org.proxyworkbench.vpn.qr.QrSeries;
import org.proxyworkbench.vpn.search.Away;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.search.Must;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.session.VpnRequest;

/**
 * Pure logic for moving own servers, starred/banned servers, routing rules and settings to another phone.
 * Extends the existing .pwopen bundle (Handoff format v1) with one encrypted member: files/phone-settings.pwb.
 * No Android imports.
 */
public final class PhoneMove {
    /**
     * Two for a snapshot with answers about what goes past the VPN, three for one with countries that are left out. The app before
     * them reads the ones it knows and refuses a newer one with words.
     */
    public static final int VERSION = 3;
    public static final String PART = Handoff.PHONE_MOVE;
    public static final String FILE_NAME = "workbench-phone.pwopen";
    public static final int MAX_QR_CODES = 28;
    public static final int MAX_STARS = 400;
    public static final int MAX_BANS = 500;
    public static final int MAX_SERVICES = 64;
    public static final int MAX_TOR_BRIDGES = 40;

    private static final int MAX_PART_BYTES = 1 << 20;
    private static final Pattern HEX64 = Pattern.compile("[0-9a-f]{64}");
    private static final Pattern HEX16 = Pattern.compile("[0-9a-f]{16}");
    private static final Pattern PKG = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)+");
    private static final Pattern SERVICE_ID = Pattern.compile("[a-z0-9._-]{1,64}");
    private static final Pattern BRIDGE = Pattern.compile("(?:obfs4|webtunnel|snowflake|meek_lite) [\\x21-\\x7e]+ [\\x20-\\x7e]+");

    private static final List<String> VALID_LANGUAGES = Arrays.asList(
        "en", "ru", "de", "es", "fr", "it", "ja", "pl", "pt", "tr", "uk", "zh",
        "ar", "fa", "hi", "in", "ko", "vi", "ur", "bn", "uz", "kk", "az", "my");
    private static final List<String> VALID_THEMES = Arrays.asList("dark", "light", "phone");
    private static final List<String> VALID_LEVELS = Arrays.asList("ONE", "SEALED", "TWO");
    private static final List<String> VALID_ORDERS = validOrders();

    private static final Set<String> FIELDS = new HashSet<>(Arrays.asList(
        "move", "subscription", "manual", "stars", "bans", "country", "countries_order", "strangers",
        "shield_level", "shield_first", "shield_own_later", "ask_own", "checked_only",
        "everything", "hide", "quic", "ads", "sites", "direct",
        "apps_only", "apps_outside", "apps_inside",
        "services", "must", "rotate", "recent_hidden", "tor", "tor_bridges",
        "language", "theme", "passing", "away"));

    private static List<String> validOrders() {
        List<String> list = new ArrayList<>();
        for (Countries.Order order : Countries.Order.values()) list.add(order.name());
        return Collections.unmodifiableList(list);
    }

    private PhoneMove() { }

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    private static void require(boolean ok, String code) { if (!ok) throw bad(code); }

    public enum Mode { REPLACE, ADD }

    /** One starred server of a stranger, keeping only its validated outbound and seen country. */
    public static final class Star {
        public final OpenNodes.Node node;
        public final String country;

        public Star(OpenNodes.Node node, String country) {
            require(node != null && !Pairs.pair(node) && !node.proxy() && node.closed(), "invalid_field");
            require(Flag.country(country), "invalid_field");
            this.node = node;
            this.country = country;
        }
    }

    /** Immutable snapshot of everything that moves between phones. */
    public static final class Snapshot {
        public final List<OpenNodes.Node> ownServers;
        public final Set<String> manualKeys;
        public final String subscription;
        public final List<Star> stars;
        public final List<String> bans;
        public final String country;
        public final String countriesOrder;
        public final boolean strangers;
        public final boolean strangersSet;
        public final String shieldLevel;
        public final String shieldFirst;
        public final boolean shieldOwnLater;
        public final boolean askOwn;
        public final boolean checkedOnly;
        public final boolean everything;
        public final boolean hide;
        public final boolean quic;
        public final boolean ads;
        public final List<String> sites;
        public final List<String> direct;
        public final boolean appsOnly;
        public final String appsOutside;
        public final String appsInside;
        public final List<String> services;
        public final List<String> mustOpen;
        public final int rotateMinutes;
        public final boolean recentHidden;
        public final boolean torOn;
        public final String torBridges;
        public final String language;
        public final String theme;
        /** What the person has said about Android Auto, calls, and banks. Without an answer the line is not here. */
        public final Map<Passing.Who, Passing.Answer> passing;
        /** Countries that the person has left out, see Away. The chosen one is never among them. */
        public final List<String> away;

        /** Without answers about what goes past the VPN. */
        public Snapshot(
            List<OpenNodes.Node> ownServers, Set<String> manualKeys, String subscription, List<Star> stars, List<String> bans,
            String country, String countriesOrder, boolean strangers, boolean strangersSet,
            String shieldLevel, String shieldFirst, boolean shieldOwnLater, boolean askOwn, boolean checkedOnly,
            boolean everything, boolean hide, boolean quic, boolean ads, List<String> sites, List<String> direct,
            boolean appsOnly, String appsOutside, String appsInside, List<String> services, List<String> mustOpen,
            int rotateMinutes, boolean recentHidden, boolean torOn, String torBridges, String language, String theme
        ) {
            this(ownServers, manualKeys, subscription, stars, bans, country, countriesOrder, strangers, strangersSet,
                shieldLevel, shieldFirst, shieldOwnLater, askOwn, checkedOnly, everything, hide, quic, ads, sites, direct,
                appsOnly, appsOutside, appsInside, services, mustOpen, rotateMinutes, recentHidden, torOn, torBridges,
                language, theme, Collections.emptyMap());
        }

        /** The same with these countries left out. */
        public Snapshot avoiding(java.util.Collection<String> countries) {
            return new Snapshot(ownServers, manualKeys, subscription, stars, bans, country, countriesOrder, strangers, strangersSet,
                shieldLevel, shieldFirst, shieldOwnLater, askOwn, checkedOnly, everything, hide, quic, ads, sites, direct,
                appsOnly, appsOutside, appsInside, services, mustOpen, rotateMinutes, recentHidden, torOn, torBridges,
                language, theme, passing, countries);
        }

        public Snapshot(
            List<OpenNodes.Node> ownServers, Set<String> manualKeys, String subscription, List<Star> stars, List<String> bans,
            String country, String countriesOrder, boolean strangers, boolean strangersSet,
            String shieldLevel, String shieldFirst, boolean shieldOwnLater, boolean askOwn, boolean checkedOnly,
            boolean everything, boolean hide, boolean quic, boolean ads, List<String> sites, List<String> direct,
            boolean appsOnly, String appsOutside, String appsInside, List<String> services, List<String> mustOpen,
            int rotateMinutes, boolean recentHidden, boolean torOn, String torBridges, String language, String theme,
            Map<Passing.Who, Passing.Answer> passing
        ) {
            this(ownServers, manualKeys, subscription, stars, bans, country, countriesOrder, strangers, strangersSet,
                shieldLevel, shieldFirst, shieldOwnLater, askOwn, checkedOnly, everything, hide, quic, ads, sites, direct,
                appsOnly, appsOutside, appsInside, services, mustOpen, rotateMinutes, recentHidden, torOn, torBridges,
                language, theme, passing, Collections.emptyList());
        }

        public Snapshot(
            List<OpenNodes.Node> ownServers,
            Set<String> manualKeys,
            String subscription,
            List<Star> stars,
            List<String> bans,
            String country,
            String countriesOrder,
            boolean strangers,
            boolean strangersSet,
            String shieldLevel,
            String shieldFirst,
            boolean shieldOwnLater,
            boolean askOwn,
            boolean checkedOnly,
            boolean everything,
            boolean hide,
            boolean quic,
            boolean ads,
            List<String> sites,
            List<String> direct,
            boolean appsOnly,
            String appsOutside,
            String appsInside,
            List<String> services,
            List<String> mustOpen,
            int rotateMinutes,
            boolean recentHidden,
            boolean torOn,
            String torBridges,
            String language,
            String theme,
            Map<Passing.Who, Passing.Answer> passing,
            java.util.Collection<String> away
        ) {
            this.ownServers = Collections.unmodifiableList(new ArrayList<>(ownServers));
            this.manualKeys = Collections.unmodifiableSet(new LinkedHashSet<>(manualKeys));
            this.subscription = subscription;
            this.stars = Collections.unmodifiableList(new ArrayList<>(stars));
            this.bans = Collections.unmodifiableList(new ArrayList<>(bans));
            this.country = country;
            this.countriesOrder = countriesOrder;
            this.strangers = strangers;
            this.strangersSet = strangersSet;
            this.shieldLevel = shieldLevel;
            this.shieldFirst = shieldFirst;
            this.shieldOwnLater = shieldOwnLater;
            this.askOwn = askOwn;
            this.checkedOnly = checkedOnly;
            this.everything = everything;
            this.hide = hide;
            this.quic = quic;
            this.ads = ads;
            this.sites = Collections.unmodifiableList(new ArrayList<>(sites));
            this.direct = Collections.unmodifiableList(new ArrayList<>(direct));
            this.appsOnly = appsOnly;
            this.appsOutside = appsOutside;
            this.appsInside = appsInside;
            this.services = Collections.unmodifiableList(new ArrayList<>(services));
            this.mustOpen = Collections.unmodifiableList(new ArrayList<>(mustOpen));
            this.rotateMinutes = Rotate.normalize(rotateMinutes);
            this.recentHidden = recentHidden;
            this.torOn = torOn;
            this.torBridges = torBridges == null ? "" : torBridges;
            this.language = language;
            this.theme = theme;
            Map<Passing.Who, Passing.Answer> answers = new java.util.EnumMap<>(Passing.Who.class);
            answers.putAll(passing);
            this.passing = Collections.unmodifiableMap(answers);
            Set<String> avoided = Away.chosen(Away.read(String.join(",", away)), country);
            if (!"ONE".equals(shieldLevel)) avoided = Away.chosen(avoided, shieldFirst);
            this.away = Collections.unmodifiableList(new ArrayList<>(avoided));
        }

        /** The strong choices of this phone. An exception among the answers belongs to them. */
        private Passing.Mode mode() { return new Passing.Mode(everything, hide, shieldLevel, false); }

        public static final Snapshot EMPTY = new Snapshot(
            Collections.emptyList(), Collections.emptySet(), null,
            Collections.emptyList(), Collections.emptyList(),
            null, Countries.Order.SPEED.name(), false, false,
            "ONE", null, true, true, false,
            true, false, true, false,
            Collections.emptyList(), Collections.emptyList(),
            false, "", "",
            Collections.emptyList(), Collections.emptyList(),
            Rotate.OFF, false, false, "",
            null, "dark");

        public boolean hasSettings() {
            return country != null
                || !Countries.Order.SPEED.name().equals(countriesOrder)
                || strangersSet
                || !"ONE".equals(shieldLevel)
                || shieldFirst != null
                || !shieldOwnLater
                || !askOwn
                || checkedOnly
                || !everything
                || hide
                || !quic
                || ads
                || !sites.isEmpty()
                || !direct.isEmpty()
                || appsOnly
                || !appsOutside.isEmpty()
                || !appsInside.isEmpty()
                || !services.isEmpty()
                || !mustOpen.isEmpty()
                || rotateMinutes != Rotate.OFF
                || recentHidden
                || torOn
                || !torBridges.isEmpty()
                || language != null
                || !"dark".equals(theme)
                || !passing.isEmpty()
                || !away.isEmpty()
                || subscription != null;
        }

        public boolean hasUserData() {
            return !ownServers.isEmpty() || !stars.isEmpty() || !bans.isEmpty() || hasSettings();
        }
    }

    /** Plain-language summary shown before sending or applying. Never holds addresses, keys or passwords. */
    public static final class Summary {
        public final int ownServers;
        public final int stars;
        public final int bans;
        public final int apps;
        public final int sites;
        public final boolean hasSettings;
        public final boolean needsWarpConsent;

        private Summary(int ownServers, int stars, int bans, int apps, int sites, boolean hasSettings, boolean needsWarpConsent) {
            this.ownServers = ownServers;
            this.stars = stars;
            this.bans = bans;
            this.apps = apps;
            this.sites = sites;
            this.hasSettings = hasSettings;
            this.needsWarpConsent = needsWarpConsent;
        }

        public static Summary of(Snapshot s, boolean warpAcceptedOnTarget) {
            int apps = countCsv(s.appsOutside) + countCsv(s.appsInside);
            int sites = s.sites.size() + s.direct.size() + s.mustOpen.size();
            boolean needsWarp = "SEALED".equals(s.shieldLevel) && !warpAcceptedOnTarget;
            return new Summary(s.ownServers.size(), s.stars.size(), s.bans.size(), apps, sites, s.hasSettings(), needsWarp);
        }

        public String line() {
            List<String> parts = new ArrayList<>();
            if (ownServers > 0) parts.add(Lang.t("move_count_servers", ownServers));
            if (stars > 0) parts.add(Lang.t("move_count_stars", stars));
            if (bans > 0) parts.add(Lang.t("move_count_bans", bans));
            if (hasSettings) parts.add(Lang.t("move_part_settings"));
            if (parts.isEmpty()) parts.add(Lang.t("move_part_defaults"));
            return String.join(", ", parts);
        }

        public List<String> details(Snapshot s) {
            List<String> lines = new ArrayList<>();
            if (!s.everything) lines.add(Lang.t("menu_sites") + ": " + Lang.t("routes_blocked"));
            if (s.country != null) lines.add(Lang.t("move_detail_country", Countries.name(s.country)));
            if (!s.away.isEmpty()) {
                List<String> names = new ArrayList<>();
                for (String code : s.away) names.add(Countries.name(code));
                lines.add(Lang.t("daily_away_now", String.join(", ", names)));
            }
            if (!"ONE".equals(s.shieldLevel)) {
                String name = "SEALED".equals(s.shieldLevel) ? Lang.t("seal_name") : Lang.t("guard_two");
                lines.add(Lang.t("move_detail_protection", name));
            }
            if (apps > 0) lines.add(Lang.t("move_detail_apps", apps));
            if (sites > 0) lines.add(Lang.t("move_detail_sites", sites));
            for (Map.Entry<Passing.Who, Passing.Answer> row : s.passing.entrySet())
                lines.add(Passing.title(row.getKey()) + ": " + Lang.t(row.getValue() == Passing.Answer.NO ? "past_keep" : "past_allow"));
            if (s.rotateMinutes != Rotate.OFF) lines.add(Lang.t("move_detail_rotate", Rotate.summary(s.rotateMinutes)));
            if (s.language != null) lines.add(Lang.t("move_detail_language", s.language.toUpperCase(Locale.ROOT)));
            if (!"dark".equals(s.theme)) {
                String themeName = "light".equals(s.theme) ? Lang.t("theme_light") : Lang.t("language_phone");
                lines.add(Lang.t("move_detail_theme", themeName));
            }
            return lines;
        }
    }

    // ---- Validation helpers ----

    private static int countCsv(String csv) {
        if (csv == null || csv.isEmpty()) return 0;
        return csv.split(",").length;
    }

    private static String normalizeApps(String raw) {
        if (raw == null || raw.trim().isEmpty()) return "";
        Set<String> clean = new LinkedHashSet<>();
        for (String token : raw.split(",")) {
            String pkg = token.trim();
            if (pkg.isEmpty()) continue;
            require(pkg.length() <= 128 && PKG.matcher(pkg).matches(), "invalid_field");
            clean.add(pkg);
            require(clean.size() <= VpnRequest.APART, "too_large");
        }
        return String.join(",", clean);
    }

    private static List<String> cleanSites(List<String> raw, int limit) {
        if (raw == null || raw.isEmpty()) return Collections.emptyList();
        require(raw.size() <= limit, "too_large");
        List<String> checked = OpenNodes.typed(String.join("\n", raw));
        require(checked.size() <= limit, "too_large");
        return checked;
    }

    /** Same validation rules as Tor.tidy, without Android imports. */
    public static String tidyBridges(String text) {
        if (text == null || text.trim().isEmpty()) return "";
        List<String> lines = new ArrayList<>();
        for (String line : text.replace("\uFEFF", "").split("[\r\n]+")) {
            line = line.trim().replaceAll("\\s+", " ").replaceFirst("(?i)^bridge ", "");
            if (line.isEmpty()) continue;
            require(line.length() <= 4000 && BRIDGE.matcher(line).matches(), "no_bridges");
            if (!lines.contains(line)) lines.add(line);
            require(lines.size() <= MAX_TOR_BRIDGES, "too_large");
        }
        return String.join("\n", lines);
    }

    private static String optionalCountry(Map<String, Object> doc, String name) {
        Object value = doc.get(name);
        if (value == null) return null;
        require(value instanceof String && Flag.country((String) value), "invalid_field");
        return (String) value;
    }

    private static String optionalChoice(Map<String, Object> doc, String name, List<String> allowed, String fallback) {
        Object value = doc.get(name);
        if (value == null) return fallback;
        require(value instanceof String && allowed.contains(value), "invalid_field");
        return (String) value;
    }

    private static List<OpenNodes.Node> dedupeNodes(List<OpenNodes.Node> nodes) {
        List<OpenNodes.Node> result = new ArrayList<>();
        Set<String> keys = new HashSet<>(), names = new HashSet<>();
        for (OpenNodes.Node node : nodes) {
            if (node == null || Pairs.pair(node) || !keys.add(node.key)) continue;
            require(result.size() < OpenNodes.MAX_NODES, "too_large");
            String name = node.name;
            for (int n = 2; !names.add(name); n++) name = node.name + " (" + n + ")";
            if (!name.equals(node.name)) {
                Map<String, Object> raw = new LinkedHashMap<>(node.options);
                node = OpenNodes.Node.build(raw, name);
            }
            result.add(node);
        }
        return result;
    }

    public static List<Star> starsFromFindsJson(String findsJson) {
        if (findsJson == null || findsJson.isEmpty()) return Collections.emptyList();
        Map<String, Object> doc = Json.read(findsJson);
        List<Star> stars = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (Object item : Json.list(doc, "found")) {
            Map<String, Object> row = Json.object(item);
            if (!Json.flag(row, "star")) continue;
            try {
                Map<String, Object> raw = Json.object(row.get("node"));
                String country = Json.string(row, "country");
                OpenNodes.Node node = OpenNodes.Node.build(raw, Json.string(raw, "name"));
                if (!Pairs.pair(node) && !node.proxy() && node.closed() && Flag.country(country) && seen.add(node.key)) {
                    stars.add(new Star(node, country));
                    if (stars.size() >= MAX_STARS) break;
                }
            } catch (OpenNodes.Failure ignored) { /* skip unsupported star */ }
        }
        return stars;
    }

    public static Set<String> manualKeysFromNodesJson(String nodesJson) {
        if (nodesJson == null || nodesJson.isEmpty()) return Collections.emptySet();
        Map<String, Object> doc = Json.read(nodesJson);
        Set<String> keys = new LinkedHashSet<>();
        for (String key : Json.strings(doc, "own")) if (HEX64.matcher(key).matches()) keys.add(key);
        return keys;
    }

    /** Normalizes digits from non-Latin keyboards to ASCII 0-9 when the passphrase contains digits only. */
    public static char[] normalizeDigits(char[] chars) {
        boolean digits = true;
        for (char c : chars) digits &= Character.isDigit(c) || c == '-' || c == ' ';
        if (digits) for (int i = 0; i < chars.length; i++) if (Character.isDigit(chars[i])) chars[i] = (char) ('0' + Character.digit(chars[i], 10));
        return chars;
    }

    // ---- Serialization of phone-settings.pwb ----

    public static String settingsJson(Snapshot s) {
        Map<String, Object> doc = new LinkedHashMap<>();
        doc.put("move", !s.away.isEmpty() ? (long) VERSION : s.passing.isEmpty() ? 1L : 2L);
        doc.put("subscription", s.subscription);
        List<String> manual = new ArrayList<>();
        Set<String> ownSet = new HashSet<>();
        for (OpenNodes.Node node : s.ownServers) ownSet.add(node.key);
        for (String key : s.manualKeys) if (ownSet.contains(key) && HEX64.matcher(key).matches()) manual.add(key);
        doc.put("manual", manual);
        List<Object> starRows = new ArrayList<>();
        for (Star star : s.stars) {
            if (starRows.size() >= MAX_STARS) break;
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("node", star.node.outbound());
            row.put("country", star.country);
            starRows.add(row);
        }
        doc.put("stars", starRows);
        List<String> bans = new ArrayList<>();
        for (String ban : s.bans) if (HEX16.matcher(ban).matches() && !bans.contains(ban) && bans.size() < MAX_BANS) bans.add(ban);
        doc.put("bans", bans);
        doc.put("country", s.country);
        doc.put("countries_order", s.countriesOrder);
        doc.put("strangers", s.strangersSet ? Boolean.valueOf(s.strangers) : null);
        doc.put("shield_level", s.shieldLevel);
        doc.put("shield_first", s.shieldFirst);
        doc.put("shield_own_later", s.shieldOwnLater);
        doc.put("ask_own", s.askOwn);
        doc.put("checked_only", s.checkedOnly);
        boolean everything = s.everything || s.hide || !"ONE".equals(s.shieldLevel);
        doc.put("everything", everything);
        doc.put("hide", s.hide);
        doc.put("quic", s.quic);
        doc.put("ads", s.ads);
        doc.put("sites", s.sites);
        doc.put("direct", s.direct);
        doc.put("apps_only", s.appsOnly);
        doc.put("apps_outside", s.appsOutside);
        doc.put("apps_inside", s.appsInside);
        doc.put("services", s.services);
        doc.put("must", s.mustOpen);
        doc.put("rotate", (long) Rotate.normalize(s.rotateMinutes));
        doc.put("recent_hidden", s.recentHidden);
        doc.put("tor", s.torOn);
        doc.put("tor_bridges", s.torBridges);
        doc.put("language", s.language);
        doc.put("theme", s.theme);
        if (!s.passing.isEmpty()) {
            Map<String, Object> answers = new LinkedHashMap<>();
            for (Map.Entry<Passing.Who, Passing.Answer> row : s.passing.entrySet()) answers.put(row.getKey().id(), row.getValue().name());
            doc.put("passing", answers);
        }
        if (!s.away.isEmpty()) doc.put("away", s.away);
        return Json.text(doc);
    }

    public static Snapshot parseSettings(String json, List<OpenNodes.Node> ownServers) {
        require(json != null && json.length() <= MAX_PART_BYTES, "bundle_damaged");
        Map<String, Object> doc = Json.read(json);
        Object versionObj = doc.get("move");
        require(versionObj instanceof Long && (Long) versionObj >= 1L, "bundle_damaged");
        if ((Long) versionObj > VERSION) throw bad("unsupported_version");
        for (String key : doc.keySet()) require(FIELDS.contains(key), "invalid_field");

        String subscription = null;
        if (doc.get("subscription") != null) {
            String rawSub = Json.string(doc, "subscription");
            subscription = OpenNodes.subscription(rawSub);
            require(subscription != null, "invalid_link");
        }

        List<OpenNodes.Node> servers = dedupeNodes(ownServers == null ? Collections.emptyList() : ownServers);
        Set<String> serverKeys = new HashSet<>();
        for (OpenNodes.Node node : servers) serverKeys.add(node.key);

        Set<String> manual = new LinkedHashSet<>();
        List<String> rawManual = Json.strings(doc, "manual");
        require(rawManual.size() <= OpenNodes.MAX_NODES, "too_large");
        for (String key : rawManual) {
            require(HEX64.matcher(key).matches(), "invalid_field");
            if (serverKeys.isEmpty() || serverKeys.contains(key)) manual.add(key);
        }
        if (manual.isEmpty() && subscription == null) manual.addAll(serverKeys);

        List<Star> stars = new ArrayList<>();
        Set<String> starKeys = new HashSet<>();
        List<?> rawStars = Json.list(doc, "stars");
        require(rawStars.size() <= MAX_STARS, "too_large");
        for (Object item : rawStars) {
            Map<String, Object> row = Json.object(item);
            require(row.keySet().equals(new HashSet<>(Arrays.asList("node", "country"))), "invalid_field");
            String country = Json.string(row, "country");
            require(Flag.country(country), "invalid_field");
            Map<String, Object> nodeRaw = Json.object(row.get("node"));
            String name = nodeRaw.get("name") instanceof String ? (String) nodeRaw.get("name") : "";
            OpenNodes.Node node = OpenNodes.Node.build(nodeRaw, name);
            require(!Pairs.pair(node) && !node.proxy() && node.closed(), "invalid_field");
            if (starKeys.add(node.key)) stars.add(new Star(node, country));
        }

        List<String> bans = new ArrayList<>();
        List<String> rawBans = Json.strings(doc, "bans");
        require(rawBans.size() <= MAX_BANS, "too_large");
        for (String id : rawBans) {
            require(HEX16.matcher(id).matches(), "invalid_field");
            if (!bans.contains(id)) bans.add(id);
        }

        String country = optionalCountry(doc, "country");
        String order = optionalChoice(doc, "countries_order", VALID_ORDERS, Countries.Order.SPEED.name());
        Object strangersObj = doc.get("strangers");
        require(strangersObj == null || strangersObj instanceof Boolean, "invalid_field");
        boolean strangersSet = strangersObj != null;
        boolean strangers = Boolean.TRUE.equals(strangersObj);

        String shieldLevel = optionalChoice(doc, "shield_level", VALID_LEVELS, "ONE");
        String shieldFirst = optionalCountry(doc, "shield_first");
        boolean shieldOwnLater = !doc.containsKey("shield_own_later") || requireBool(doc, "shield_own_later");
        boolean askOwn = !doc.containsKey("ask_own") || requireBool(doc, "ask_own");
        boolean checkedOnly = doc.containsKey("checked_only") && requireBool(doc, "checked_only");

        boolean hide = doc.containsKey("hide") && requireBool(doc, "hide");
        boolean everything = !doc.containsKey("everything") || requireBool(doc, "everything");
        if (hide || !"ONE".equals(shieldLevel)) everything = true;
        boolean quic = !doc.containsKey("quic") || requireBool(doc, "quic");
        boolean ads = doc.containsKey("ads") && requireBool(doc, "ads");

        List<String> sites = cleanSites(Json.strings(doc, "sites"), 200);
        List<String> direct = new ArrayList<>(cleanSites(Json.strings(doc, "direct"), 200));
        direct.removeAll(sites);

        boolean appsOnly = doc.containsKey("apps_only") && requireBool(doc, "apps_only");
        String appsOutside = normalizeApps(doc.get("apps_outside") == null ? "" : Json.string(doc, "apps_outside"));
        String appsInside = normalizeApps(doc.get("apps_inside") == null ? "" : Json.string(doc, "apps_inside"));

        List<String> services = new ArrayList<>();
        List<String> rawServices = Json.strings(doc, "services");
        require(rawServices.size() <= MAX_SERVICES, "too_large");
        for (String id : rawServices) {
            require(SERVICE_ID.matcher(id).matches(), "invalid_field");
            if (!services.contains(id)) services.add(id);
        }

        List<String> must = cleanSites(Json.strings(doc, "must"), Must.MOST);
        int rotate = doc.get("rotate") == null ? Rotate.OFF : Rotate.normalize((int) Json.number(doc, "rotate"));
        boolean recentHidden = doc.containsKey("recent_hidden") && requireBool(doc, "recent_hidden");
        boolean torOn = doc.containsKey("tor") && requireBool(doc, "tor");
        String torBridges = tidyBridges(doc.get("tor_bridges") == null ? "" : Json.string(doc, "tor_bridges"));

        String language = optionalChoice(doc, "language", VALID_LANGUAGES, null);
        String theme = optionalChoice(doc, "theme", VALID_THEMES, "dark");
        List<String> away = Json.strings(doc, "away");
        require(away.size() <= Away.MOST, "too_large");
        for (String code : away) require(Flag.country(code), "invalid_field");

        return new Snapshot(
            servers, manual, subscription, stars, bans,
            country, order, strangers, strangersSet,
            shieldLevel, shieldFirst, shieldOwnLater, askOwn, checkedOnly,
            everything, hide, quic, ads, sites, direct,
            appsOnly, appsOutside, appsInside,
            services, must, rotate, recentHidden, torOn, torBridges,
            language, theme, passing(doc), away);
    }

    private static Map<Passing.Who, Passing.Answer> passing(Map<String, Object> doc) {
        Map<Passing.Who, Passing.Answer> answers = new java.util.EnumMap<>(Passing.Who.class);
        if (doc.get("passing") == null) return answers;
        for (Map.Entry<String, Object> row : Json.object(doc.get("passing")).entrySet()) {
            Passing.Answer answer = row.getValue() instanceof String ? Passing.Answer.of((String) row.getValue()) : Passing.Answer.NONE;
            require(answer != Passing.Answer.NONE, "invalid_field");
            int before = answers.size();
            for (Passing.Who who : Passing.Who.values()) if (who.id().equals(row.getKey())) answers.put(who, answer);
            require(answers.size() > before, "invalid_field");
        }
        return answers;
    }

    private static boolean requireBool(Map<String, Object> doc, String name) {
        Object value = doc.get(name);
        require(value instanceof Boolean, "invalid_field");
        return (Boolean) value;
    }

    // ---- .pwopen packing and unpacking ----

    public static byte[] pack(Snapshot s, char[] password, String appVersion, long unixTime, SecureRandom random)
            throws IOException, GeneralSecurityException {
        try {
            byte[] keysBox = null;
            if (!s.ownServers.isEmpty()) {
                Map<String, Object> keysDoc = new LinkedHashMap<>();
                keysDoc.put("pwbpool", 2L);
                List<Object> nodes = new ArrayList<>();
                for (OpenNodes.Node node : s.ownServers) nodes.add(node.outbound());
                keysDoc.put("nodes", nodes);
                keysBox = PoolFile.seal(Json.text(keysDoc), password.clone(), random);
            }
            byte[] settingsBox = PoolFile.seal(settingsJson(s), password.clone(), random);

            Map<String, Object> manifest = new LinkedHashMap<>();
            manifest.put("app", appVersion == null ? "" : appVersion);
            manifest.put("expires", null);
            Map<String, Object> fileRow = new LinkedHashMap<>();
            fileRow.put("name", PART);
            fileRow.put("sha256", sha256Hex(settingsBox));
            fileRow.put("size", (long) settingsBox.length);
            fileRow.put("version", null);
            manifest.put("files", Collections.singletonList(fileRow));
            manifest.put("format", "proxy-workbench/open/v1");
            if (keysBox != null) {
                Map<String, Object> keysRow = new LinkedHashMap<>();
                keysRow.put("sha256", sha256Hex(keysBox));
                keysRow.put("size", (long) keysBox.length);
                manifest.put("keys", keysRow);
            } else {
                manifest.put("keys", null);
            }
            manifest.put("sealed", true);

            StringBuilder manifestText = new StringBuilder();
            Json.write(manifestText, manifest, true, false);
            byte[] manifestBytes = manifestText.toString().getBytes(StandardCharsets.UTF_8);

            Map<String, Object> seal = new LinkedHashMap<>();
            seal.put("created", unixTime);
            seal.put("manifest", sha256Hex(manifestBytes));
            StringBuilder sealText = new StringBuilder();
            Json.write(sealText, seal, true, false);
            byte[] sealBox = PoolFile.seal(sealText.toString(), password.clone(), random);

            List<ZipEntryData> entries = new ArrayList<>();
            entries.add(new ZipEntryData("manifest.json", manifestBytes));
            entries.add(new ZipEntryData("seal.pwb", sealBox));
            if (keysBox != null) entries.add(new ZipEntryData("pool.pwb", keysBox));
            entries.add(new ZipEntryData("files/" + PART, settingsBox));
            return writeZip(entries);
        } finally {
            Arrays.fill(password, '\0');
        }
    }

    public static Snapshot unpack(Handoff bundle, char[] password, long unixTime) throws IOException {
        String[] parts = bundle.unlockMove(password, unixTime);
        List<OpenNodes.Node> ownServers = Collections.emptyList();
        if (parts[0] != null) {
            OpenNodes.Import imported = OpenNodes.parse(parts[0]);
            require(imported.strangers.isEmpty() && imported.over() == 0, "invalid_field");
            ownServers = imported.nodes;
        }
        return parseSettings(parts[1], ownServers);
    }

    public static List<String> toQr(byte[] bundleBytes) {
        List<String> codes = QrSeries.splitMove(bundleBytes);
        require(codes.size() <= MAX_QR_CODES, "too_large_for_qr");
        return codes;
    }

    // ---- Pure merge and apply helpers ----

    public static Snapshot merge(Snapshot current, Snapshot incoming, Mode mode, boolean warpAcceptedOnTarget) {
        if (mode == Mode.REPLACE) {
            String level = "SEALED".equals(incoming.shieldLevel) && !warpAcceptedOnTarget ? "ONE" : incoming.shieldLevel;
            boolean everything = incoming.everything || incoming.hide || !"ONE".equals(level);
            // Without the terms of Cloudflare the level may be weaker here than on the other phone.
            Map<Passing.Who, Passing.Answer> passing = counting(incoming, new Passing.Mode(everything, incoming.hide, level, false));
            return new Snapshot(
                incoming.ownServers, incoming.manualKeys, incoming.subscription,
                incoming.stars, incoming.bans,
                incoming.country, incoming.countriesOrder, incoming.strangers, incoming.strangersSet,
                level, incoming.shieldFirst, incoming.shieldOwnLater, incoming.askOwn, incoming.checkedOnly,
                everything, incoming.hide, incoming.quic, incoming.ads, incoming.sites, incoming.direct,
                incoming.appsOnly, incoming.appsOutside, incoming.appsInside,
                incoming.services, incoming.mustOpen, incoming.rotateMinutes, incoming.recentHidden,
                incoming.torOn, incoming.torBridges, incoming.language, incoming.theme, passing, incoming.away);
        }
        // ADD mode: union collections and keep the choices of this phone. A file from somebody else must not make it less careful:
        // no consent, no fewer sites through the VPN, no question taken away.
        List<OpenNodes.Node> servers = new ArrayList<>(current.ownServers);
        servers.addAll(incoming.ownServers);
        servers = dedupeNodes(servers);
        Set<String> serverKeys = new HashSet<>();
        for (OpenNodes.Node node : servers) serverKeys.add(node.key);
        Set<String> manual = new LinkedHashSet<>(current.manualKeys);
        manual.addAll(incoming.manualKeys);
        manual.retainAll(serverKeys);
        String subscription = current.subscription != null ? current.subscription : incoming.subscription;

        List<String> bans = new ArrayList<>(current.bans);
        for (String ban : incoming.bans) if (!bans.contains(ban) && bans.size() < MAX_BANS) bans.add(ban);
        Set<String> banSet = new HashSet<>(bans);

        List<Star> stars = new ArrayList<>();
        Set<String> starKeys = new HashSet<>();
        for (Star star : current.stars) if (!banSet.contains(star.node.key.substring(0, 16)) && starKeys.add(star.node.key) && stars.size() < MAX_STARS) stars.add(star);
        for (Star star : incoming.stars) if (!banSet.contains(star.node.key.substring(0, 16)) && starKeys.add(star.node.key) && stars.size() < MAX_STARS) stars.add(star);

        List<String> sites = unionList(current.sites, incoming.sites, 200);
        List<String> direct = unionList(current.direct, incoming.direct, 200);
        direct.removeAll(sites);

        String outside = unionCsv(current.appsOutside, incoming.appsOutside, VpnRequest.APART);
        String inside = unionCsv(current.appsInside, incoming.appsInside, VpnRequest.APART);
        boolean appsOnly = current.appsOnly;

        List<String> services = unionList(current.services, incoming.services, MAX_SERVICES);
        List<String> must = unionList(current.mustOpen, incoming.mustOpen, Must.MOST);

        String country = current.country != null ? current.country : incoming.country;
        String order = !Countries.Order.SPEED.name().equals(current.countriesOrder) ? current.countriesOrder : incoming.countriesOrder;
        String level = !"ONE".equals(current.shieldLevel) ? current.shieldLevel : incoming.shieldLevel;
        if ("SEALED".equals(level) && !warpAcceptedOnTarget) level = "ONE";
        String shieldFirst = current.shieldFirst != null ? current.shieldFirst : incoming.shieldFirst;
        boolean shieldOwnLater = current.shieldOwnLater && incoming.shieldOwnLater;
        boolean checkedOnly = current.checkedOnly || incoming.checkedOnly;
        boolean hide = current.hide || incoming.hide;
        boolean everything = current.everything || hide || !"ONE".equals(level);
        boolean quic = current.quic && incoming.quic;
        boolean ads = current.ads || incoming.ads;
        int rotate = current.rotateMinutes != Rotate.OFF ? current.rotateMinutes : incoming.rotateMinutes;
        boolean recentHidden = current.recentHidden || incoming.recentHidden;
        String torBridges = mergeBridges(current.torBridges, incoming.torBridges);
        String language = current.language != null ? current.language : incoming.language;
        String theme = !"dark".equals(current.theme) ? current.theme : incoming.theme;
        // Of the answers only a "no" comes along. A yes would let something past the VPN that nobody here has agreed to.
        Map<Passing.Who, Passing.Answer> passing = counting(current, new Passing.Mode(everything, hide, level, false));
        for (Map.Entry<Passing.Who, Passing.Answer> row : incoming.passing.entrySet())
            if (row.getValue() == Passing.Answer.NO) passing.put(row.getKey(), Passing.Answer.NO);
        // Of both phones, and the chosen country of this one still counts more, see the constructor.
        Set<String> away = new LinkedHashSet<>(current.away);
        away.addAll(incoming.away);

        return new Snapshot(
            servers, manual, subscription, stars, bans,
            country, order, current.strangers, current.strangersSet,
            level, shieldFirst, shieldOwnLater, current.askOwn, checkedOnly,
            everything, hide, quic, ads, sites, direct,
            appsOnly, outside, inside,
            services, must, rotate, recentHidden, current.torOn, torBridges,
            language, theme, passing, away);
    }

    /** The answers of a phone as they count in another mode: an exception from a strong choice does not reach the next one. */
    private static Map<Passing.Who, Passing.Answer> counting(Snapshot from, Passing.Mode mode) {
        Map<Passing.Who, Passing.Answer> answers = new java.util.EnumMap<>(Passing.Who.class);
        for (Map.Entry<Passing.Who, Passing.Answer> row : from.passing.entrySet())
            answers.put(row.getKey(), Passing.counts(row.getValue(), from.mode().promise(), mode));
        return answers;
    }

    private static List<String> unionList(List<String> first, List<String> second, int limit) {
        List<String> out = new ArrayList<>();
        for (String item : first) if (!out.contains(item) && out.size() < limit) out.add(item);
        for (String item : second) if (!out.contains(item) && out.size() < limit) out.add(item);
        return out;
    }

    private static String unionCsv(String first, String second, int limit) {
        Set<String> out = new LinkedHashSet<>();
        for (String csv : new String[]{first, second}) {
            if (csv == null || csv.isEmpty()) continue;
            for (String item : csv.split(",")) if (!item.isEmpty() && out.size() < limit) out.add(item);
        }
        return String.join(",", out);
    }

    private static String mergeBridges(String first, String second) {
        List<String> out = new ArrayList<>();
        for (String text : new String[]{first, second}) {
            if (text == null || text.isEmpty()) continue;
            for (String line : text.split("\n")) if (!line.isEmpty() && !out.contains(line) && out.size() < MAX_TOR_BRIDGES) out.add(line);
        }
        return String.join("\n", out);
    }

    /** Builds OpenNodes state after a move. Never selects a server that has come with it, never connects by itself. */
    public static OpenNodes applyToNodes(OpenNodes current, Snapshot merged, Mode mode) {
        Map<String, Object> doc = new LinkedHashMap<>();
        doc.put("pwbpool", 2L);
        List<Object> entries = new ArrayList<>();
        for (OpenNodes.Node node : merged.ownServers) entries.add(node.outbound());
        doc.put("nodes", entries);
        if (merged.subscription != null) doc.put("subscription", merged.subscription);
        doc.put("own", new ArrayList<>(merged.manualKeys));
        // The own server that the person has chosen on this phone stays chosen when something is added.
        boolean kept = false;
        if (mode == Mode.ADD && current.mode == OpenNodes.Mode.PICKED)
            for (OpenNodes.Node node : merged.ownServers) kept |= node.key.equals(current.picked);
        doc.put("mode", (merged.ownServers.isEmpty() ? OpenNodes.Mode.ALONE : kept ? OpenNodes.Mode.PICKED : OpenNodes.Mode.AUTO).name());
        doc.put("picked", kept ? current.picked : null);
        doc.put("everything", merged.everything || merged.hide || !"ONE".equals(merged.shieldLevel));
        doc.put("hide", merged.hide);
        doc.put("quic", merged.quic);
        doc.put("sites", merged.sites);
        if (!merged.direct.isEmpty()) doc.put("direct", merged.direct);
        if (merged.ads) doc.put("ads", true);
        doc.put("outside", merged.appsOutside);
        if (!merged.appsInside.isEmpty()) doc.put("inside", merged.appsInside);
        if (merged.appsOnly) doc.put("only", true);
        doc.put("strangers", Collections.emptyList());
        return OpenNodes.restore(Json.text(doc));
    }

    /** Builds Finds after a move: only starred entries, minus banned ones. */
    public static Finds applyToFinds(String currentFindsJson, Snapshot merged, Mode mode) {
        Set<String> banned = new HashSet<>(merged.bans);
        List<Object> rows = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (Star star : merged.stars) {
            if (rows.size() >= MAX_STARS) break;
            if (banned.contains(star.node.key.substring(0, 16)) || !seen.add(star.node.key)) continue;
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("node", star.node.outbound());
            item.put("country", star.country);
            item.put("ms", 0L);
            item.put("at", 0L);
            item.put("star", true);
            rows.add(item);
        }
        if (mode == Mode.ADD && currentFindsJson != null && !currentFindsJson.isEmpty()) {
            Map<String, Object> current = Json.read(currentFindsJson);
            for (Object entry : Json.list(current, "found")) {
                if (rows.size() >= MAX_STARS) break;
                Map<String, Object> row = Json.object(entry);
                try {
                    Map<String, Object> raw = Json.object(row.get("node"));
                    OpenNodes.Node node = OpenNodes.Node.build(raw, Json.string(raw, "name"));
                    if (banned.contains(node.key.substring(0, 16)) || !seen.add(node.key)) continue;
                    rows.add(row);
                } catch (OpenNodes.Failure ignored) { }
            }
        }
        return Finds.restore(Json.text(Collections.singletonMap("found", rows)));
    }

    // ---- Deterministic stored-only ZIP writer matching Handoff.java and handoff.py ----

    private static final class ZipEntryData {
        final String name;
        final byte[] nameBytes;
        final byte[] data;
        final long crc;
        int offset;

        ZipEntryData(String name, byte[] data) {
            this.name = name;
            this.nameBytes = name.getBytes(StandardCharsets.US_ASCII);
            this.data = data;
            CRC32 sum = new CRC32();
            sum.update(data);
            this.crc = sum.getValue();
        }
    }

    private static byte[] writeZip(List<ZipEntryData> entries) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int dosDate = (1 << 5) | 1; // 1980-01-01
        int externalAttr = 0100600 << 16;
        for (ZipEntryData entry : entries) {
            entry.offset = out.size();
            ByteBuffer local = ByteBuffer.allocate(30).order(ByteOrder.LITTLE_ENDIAN);
            local.putInt(0x04034b50);
            local.putShort((short) 20);
            local.putShort((short) 0);
            local.putShort((short) 0);
            local.putShort((short) 0);
            local.putShort((short) dosDate);
            local.putInt((int) entry.crc);
            local.putInt(entry.data.length);
            local.putInt(entry.data.length);
            local.putShort((short) entry.nameBytes.length);
            local.putShort((short) 0);
            out.write(local.array());
            out.write(entry.nameBytes);
            out.write(entry.data);
        }
        int cdOffset = out.size();
        for (ZipEntryData entry : entries) {
            ByteBuffer cd = ByteBuffer.allocate(46).order(ByteOrder.LITTLE_ENDIAN);
            cd.putInt(0x02014b50);
            cd.putShort((short) ((3 << 8) | 20));
            cd.putShort((short) 20);
            cd.putShort((short) 0);
            cd.putShort((short) 0);
            cd.putShort((short) 0);
            cd.putShort((short) dosDate);
            cd.putInt((int) entry.crc);
            cd.putInt(entry.data.length);
            cd.putInt(entry.data.length);
            cd.putShort((short) entry.nameBytes.length);
            cd.putShort((short) 0);
            cd.putShort((short) 0);
            cd.putShort((short) 0);
            cd.putShort((short) 0);
            cd.putInt(externalAttr);
            cd.putInt(entry.offset);
            out.write(cd.array());
            out.write(entry.nameBytes);
        }
        int cdSize = out.size() - cdOffset;
        ByteBuffer end = ByteBuffer.allocate(22).order(ByteOrder.LITTLE_ENDIAN);
        end.putInt(0x06054b50);
        end.putShort((short) 0);
        end.putShort((short) 0);
        end.putShort((short) entries.size());
        end.putShort((short) entries.size());
        end.putInt(cdSize);
        end.putInt(cdOffset);
        end.putShort((short) 0);
        out.write(end.array());
        return out.toByteArray();
    }

    private static String sha256Hex(byte[] bytes) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
            StringBuilder text = new StringBuilder(64);
            for (byte b : digest) text.append(String.format(Locale.ROOT, "%02x", b));
            return text.toString();
        } catch (GeneralSecurityException impossible) {
            throw new AssertionError(impossible);
        }
    }

    /** In-memory read-only SeekableByteChannel for opening QR-reassembled .pwopen bundles. */
    public static SeekableByteChannel channel(byte[] bytes) {
        byte[] copy = bytes.clone();
        return new SeekableByteChannel() {
            private int pos;
            private boolean open = true;

            private void ensureOpen() throws IOException { if (!open) throw new ClosedChannelException(); }

            @Override public int read(ByteBuffer dst) throws IOException {
                ensureOpen();
                if (pos >= copy.length) return -1;
                int count = Math.min(dst.remaining(), copy.length - pos);
                dst.put(copy, pos, count);
                pos += count;
                return count;
            }

            @Override public int write(ByteBuffer src) { throw new NonWritableChannelException(); }

            @Override public long position() throws IOException {
                ensureOpen();
                return pos;
            }

            @Override public SeekableByteChannel position(long newPosition) throws IOException {
                ensureOpen();
                if (newPosition < 0 || newPosition > Integer.MAX_VALUE) throw new IllegalArgumentException();
                pos = (int) newPosition;
                return this;
            }

            @Override public long size() throws IOException {
                ensureOpen();
                return copy.length;
            }

            @Override public SeekableByteChannel truncate(long size) { throw new NonWritableChannelException(); }
            @Override public boolean isOpen() { return open; }
            @Override public void close() { open = false; }
        };
    }
}
