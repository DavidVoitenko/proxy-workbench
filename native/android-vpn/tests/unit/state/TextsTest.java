// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.check.FieldReport;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.session.Health;

/** Every text of the code exists in every language, with the same values in it and short enough for a small phone. */
public final class TextsTest {
    private static final Pattern LITERAL = Pattern.compile("\"((?:[^\"\\\\]|\\\\.)*)\""), NAME = Pattern.compile("[a-z][a-z0-9]*(?:_[a-z0-9]+)*"),
        CYRILLIC = Pattern.compile("[А-Яа-яЁёІіЇїЄєҐґ]");
    private static final Pattern HELPER = Pattern.compile("(?<![\\w.])(?:main|more|also|row|choice)\\(\"(\\w+)\"");
    /** A person knows a server. Only the private pool has a key, which encrypts its file. */
    private static final Pattern KEY = Pattern.compile("(?iu)\\bkeys?\\b|(?<![а-яіїє])ключ(?!ен|а?ть|и(?:те|ть|л))|(?<!ver)schlüssel|\\bclaves?\\b|\\bclés?\\b|\\bchiav[ei]\\b|キー|(?<!wy)klucz|\\bchaves?\\b|anahtar|密钥"
        + "|کلید|مفتاح|مفاتيح|कुंजी|\\bkunci\\b|(?<!로)키(?!보드|워드|백)|(?<!ổ )\\bkhóa\\b");
    private static final Pattern DU = Pattern.compile("(?U)\\b(?:[Dd]u|[Dd]ein\\w*|[Dd]ich|[Dd]ir|Schalte|Prüfe|Gib|Öffne|Tippe|Wähle|Starte|Versuche|Füge)\\b");
    /** The pool and the USB proxy are for people who know keys. The rest belongs to the main page and to the notification, which still have them. */
    private static final String OLD_WORDS = "(?:pool|usb|health|home|fail|way|route)_.*";
    /** Texts of buttons, which must stay readable in three lines of a button on a screen of 320 dp. */
    private static final int BUTTON = 70, HEADING = 60;

    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    /** The first argument of a call that starts at the opening bracket. */
    private static String argument(String code, int open) {
        int depth = 0;
        boolean quoted = false;
        for (int i = open; i < code.length(); i++) {
            char c = code.charAt(i);
            if (quoted) {
                if (c == '\\') i++;
                else if (c == '"') quoted = false;
            } else if (c == '"') quoted = true;
            else if (c == '(' || c == '{' || c == '[') depth++;
            else if (c == ')' || c == '}' || c == ']') { if (--depth == 0) return code.substring(open + 1, i); }
            else if (c == ',' && depth == 1) return code.substring(open + 1, i);
        }
        throw new AssertionError("Unfinished call");
    }

    private static List<File> sources() {
        try (java.util.stream.Stream<java.nio.file.Path> files = Files.walk(new File("src").toPath())) {
            return files.map(java.nio.file.Path::toFile).filter(file -> file.getName().endsWith(".java")).sorted()
                .collect(java.util.stream.Collectors.toList());
        } catch (java.io.IOException error) { throw new java.io.UncheckedIOException(error); }
    }

    private static Set<String> values(String text) {
        Set<String> result = new TreeSet<>();
        Matcher value = Pattern.compile("%(.)(\\$s)?").matcher(text);
        while (value.find()) {
            expect(value.group(2) != null, "Not a numbered value: " + text);
            result.add(value.group(1));
        }
        return result;
    }

    /** Face.word("off") shows face_off. Its names leave the code, or a forgotten text "off" would pass for a shown one. */
    private static String faces(String code, Set<String> shown) {
        Matcher call = Pattern.compile("Face\\.word\\((?!String )").matcher(code);
        Matcher line = Pattern.compile("\\bline\\(col,\"\\w+\",\"(\\w+)\"\\)").matcher(code); // the rows of the welcome page
        while (line.find()) shown.add("face_" + line.group(1));
        StringBuilder rest = new StringBuilder();
        int from = 0;
        while (call.find()) {
            String argument = argument(code, call.end() - 1);
            Matcher names = LITERAL.matcher(argument);
            while (names.find()) shown.add("face_" + names.group(1));
            rest.append(code, from, call.end());
            from = call.end() + argument.length();
        }
        return rest.append(code.substring(from)).toString();
    }

    private static void code(Map<String, String> english) throws Exception {
        Set<String> literals = new TreeSet<>();
        Pattern call = Pattern.compile("(?<![\\w.])(?:Lang\\.)?t\\((?!String )"), button = Pattern.compile("\\.button\\(\\w+, (?=t\\()");
        for (File file : sources()) {
            String text = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
            String code = text.replaceAll("(?m)^\\s*(?://|\\*|/\\*).*$", "");
            code = faces(code, literals);
            // ProxyLines knows the words that sellers write, and Spellings those that people type. They show none of them.
            expect(file.getName().matches("(?:ProxyLines|Spellings)\\.java") || !CYRILLIC.matcher(code).find(), "A text outside of the resources in " + file);
            Matcher all = LITERAL.matcher(code);
            while (all.find()) literals.add(all.group(1));
            Matcher calls = call.matcher(code);
            while (calls.find()) {
                Matcher names = LITERAL.matcher(argument(code, calls.end() - 1).replaceAll("equals\\(\"[^\"]*\"\\)", ""));
                while (names.find()) {
                    String name = names.group(1);
                    boolean part = name.endsWith("_") || name.startsWith("_"); // the rest comes from a closed list, see below
                    expect(part || english.containsKey(name), "No text " + name + " for " + file);
                }
            }
            // Pages also hand names to their own helpers, so every name-like word there is checked.
            Matcher words = LITERAL.matcher(code), helpers = HELPER.matcher(code);
            while (file.getName().matches("(?:\\w*Screen|MainActivity|Recovery|TunnelService)\\.java") && words.find()) {
                String word = words.group(1);
                expect(!word.matches("[a-z]+(?:_[a-z0-9]+)+") || english.containsKey(word) || SiteCheck.CODES.contains(word)
                    || new File("res/drawable/" + word + ".xml").isFile()
                    || SiteCheck.ACTIONS.contains(word) || !Problem.name(word).equals("error_generic"), "No text " + word + " for " + file);
            }
            while (helpers.find()) {
                expect(english.containsKey(helpers.group(1)), "No text " + helpers.group(1) + " for " + file);
                shown(helpers.group(1), BUTTON);
            }
            Matcher buttons = button.matcher(code);
            while (buttons.find()) {
                Matcher names = LITERAL.matcher(argument(code, buttons.end() + 1));
                while (names.find()) if (english.containsKey(names.group(1))) shown(names.group(1), BUTTON);
            }
        }
        for (String name : english.keySet())
            expect(literals.contains(name) || name.matches("(?:health|why|advice|region|report|trouble|help|step|check_(?:speed|clean|leaks|place|known|state)|face_(?:order|region|how))_.*"), "Nothing shows " + name);
    }

    private static void shown(String name, int limit) throws Exception {
        for (String language : Texts.LANGUAGES) {
            String text = Texts.load(language).getOrDefault(name, "");
            int wide = 0;
            for (char c : text.toCharArray()) wide += c > 0x2E80 ? 2 : 1;
            expect(wide <= limit, "Too long for a small screen, " + language + " " + name + ": " + text);
        }
    }

    private static String name(Enum<?> value) { return value.name().toLowerCase(java.util.Locale.ROOT); }

    /** Names that the code puts together from the codes of other classes. */
    private static void parts(Map<String, String> english) throws Exception {
        for (Health.State state : Health.State.values()) {
            String name = "health_" + state.name().toLowerCase(java.util.Locale.ROOT);
            expect(english.containsKey(name), "No text " + name);
        }
        for (Trouble.Reason reason : Trouble.Reason.values()) expect(english.containsKey("trouble_" + name(reason)), "No text for " + reason);
        for (Moment.Step step : Moment.Step.values()) expect(english.containsKey("step_" + name(step)), "No text for " + step);
        for (Trouble.Help help : Trouble.Help.values()) {
            expect(english.containsKey("help_" + name(help)), "No text for " + help);
            shown("help_" + name(help), 40);
        }
        for (String language : Texts.LANGUAGES) for (java.util.Map.Entry<String, String> row : Texts.load(language).entrySet()) {
            // In Indonesian and Vietnamese a lock and a key are the same word, and these two pages are about locks.
            boolean lock = language.matches("in|vi") && row.getKey().matches("(discreet|move)_.*");
            expect(lock || row.getKey().startsWith("pool_") || !KEY.matcher(row.getValue()).find(), "A key in " + language + " " + row.getKey());
            expect(!language.equals("de") || !DU.matcher(row.getValue()).find(), "Not \"Sie\" in " + row.getKey());
        }
        for (String name : new String[]{"help_retry", "give_hotspot", "cancel"}) shown(name, BUTTON);
        for (String code : SiteCheck.CODES) expect(english.containsKey("why_" + code), "No text for " + code);
        for (String action : SiteCheck.ACTIONS) expect(english.containsKey("advice_" + action), "No text for " + action);
        for (String region : FieldReport.REGIONS.keySet()) expect(english.containsKey("region_" + region.replace('-', '_')), "No text for " + region);
        for (String network : FieldReport.NETWORKS) expect(english.containsKey("report_" + network), "No text for " + network);
        for (String code : new String[]{"nothing_recognized", "no_network", "vpn_is_on", "wrong_password", "bundle_altered", "newer_task", "failed", "x"})
            expect(english.containsKey(Problem.name(code)), "No text for " + code);
        expect(Problem.name("x").equals("error_generic") && Problem.name("vpn_is_on").equals("error_vpn_on"), "Wrong group");
    }

    /** Every code that a class can throw has words of its own, except those that mean a mistake of the app. */
    private static void codes() throws Exception {
        List<String> ours = Arrays.asList("invalid_operator", "invalid_region", "invalid_network", "consent_required", "chunks_missing", "link_too_long",
            "report_invalid", "failed");
        Pattern thrown = Pattern.compile("(?:Failure|bad|failed)\\(\"([a-z_]+)\"\\)|require\\([^;\n]*, \"([a-z_]+)\"\\);");
        for (File file : sources()) {
            Matcher code = thrown.matcher(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
            while (code.find()) {
                String name = code.group(1) == null ? code.group(2) : code.group(1);
                expect(ours.contains(name) || !Problem.name(name).equals("error_generic"), "No words for the code " + name + " of " + file);
            }
        }
    }

    /** What the scripts of other languages need: digits, the side from which a text is read, and letters that hold hands. */
    private static void scripts() throws Exception {
        Map<String, String> fa = Texts.load("fa"), ar = Texts.load("ar"), ru = Texts.load("ru");
        Lang.use(fa::get);
        expect(Lang.number(1470).equals("۱۴۷۰") && Lang.number("12:47").equals("۱۲:۴۷"), "Persian digits");
        expect(Lang.t("face_progress", 37, 214).contains("۳۷") && !Lang.t("face_progress", 37, 214).matches(".*[0-9].*"), "Digits of a count");
        expect(Lang.t("update_now", "4.1.0").contains("4.1.0"), "A version keeps its digits");
        expect(fa.get("face_off").startsWith("VPN") && Lang.t("face_off").equals("\u200F" + fa.get("face_off")), "A sentence that begins with a Latin word");
        expect(Lang.t("face_home").equals(fa.get("face_home")) && Lang.t("language_code").equals("fa"), "No mark where none is needed");
        expect(Lang.spacing(-.02f) == 0, "Letters that hold hands");
        Lang.use(ar::get);
        expect(Lang.number(1470).equals("1470") && Lang.spacing(-.02f) == 0, "Arabic");
        Lang.use(ru::get);
        expect(Lang.number(1470).equals("1470") && Lang.spacing(-.02f) == -.02f && Lang.t("face_off").equals(ru.get("face_off")), "Russian");
        expect(Lang.latin("۴۸۲۱-٧٧٣٠").equals("4821-7730") && Lang.latin("пароль 7").equals("пароль 7"), "Typed digits");
        Lang.use(name -> null);
    }

    public static void main(String[] args) throws Exception {
        scripts();
        Map<String, String> english = Texts.load("en");
        code(english);
        parts(english);
        codes();
        Map<String, String> russian = Texts.load("ru");
        for (String language : Texts.LANGUAGES) {
            Map<String, String> texts = Texts.load(language);
            expect(texts.keySet().equals(english.keySet()), "Other names in " + language);
            int same = 0;
            for (Map.Entry<String, String> row : texts.entrySet()) {
                String text = row.getValue(), original = english.get(row.getKey());
                expect(NAME.matcher(row.getKey()).matches() && !text.trim().isEmpty() && text.equals(text.trim()), language + " " + row.getKey());
                expect(values(text).equals(values(original)), "Other values in " + language + " " + row.getKey());
                expect(!text.contains("{") && !text.contains("  "), "Unfinished text in " + language + " " + row.getKey());
                boolean cyrillic = language.equals("ru") || language.equals("uk") || language.equals("kk");
                expect(cyrillic || !CYRILLIC.matcher(text).find(), "Russian words in " + language + " " + row.getKey());
                // The same shape and another letter: a search or a screen reader would not know the word.
                expect(!language.equals("fa") || !text.matches("(?s).*[يكة٠-٩].*"), "Arabic letters in fa " + row.getKey());
                expect(!language.equals("ar") || !text.matches("(?s).*[یکپگچژ۰-۹].*"), "Persian letters in ar " + row.getKey());
                expect(!language.equals("uk") || !text.matches("(?s).*[ыэъёЫЭЪЁ].*"), "Russian letters in uk " + row.getKey());
                if (text.equals(original) && text.length() > 12) same++;
                expect(!language.equals("uk") || text.length() < 25 || !text.equals(russian.get(row.getKey())), "Russian text in uk " + row.getKey());
            }
            expect(language.equals("en") || same < 12, "Not translated in " + language + ": " + same);
            expect(texts.get("language_code").equals(language), "Wrong language code in " + language);
            // The way to the scanner is told with names of other texts. Another word there leads nowhere.
            for (String name : new String[]{"more", "help_own_server"}) expect(Pattern.compile("[“„«「‘]\\s?" + Pattern.quote(texts.get(name)) + "\\s?[”“»」’]")
                .matcher(texts.get("give_codes_hint")).find(), "No page has the name in " + language + " give_codes_hint");
            // The word that is explained stands on the same page. Only its first letter may be a capital.
            expect(Pattern.compile("(?iu)[“„«「‘]\\s?" + Pattern.quote(texts.get("service_works")) + "\\s?[”“»」’]").matcher(texts.get("ai_means")).find(),
                "Another word than service_works in " + language + " ai_means");
        }
        for (String name : new String[]{"health_off", "health_starting", "health_connected", "health_bypass", "health_bypass_fails", "health_searching",
                "health_no_network", "health_no_internet", "health_allowed_only", "health_no_key", "health_unclear", "health_stopped"}) shown(name, HEADING);
        expect(Lang.join("a.", "", "b.").equals("a. b.") && Lang.join("a。", "b。").equals("a。b。"), "Sentences");
        System.out.println("Texts OK: " + english.size() + " in " + Texts.LANGUAGES.size() + " languages");
    }
}
