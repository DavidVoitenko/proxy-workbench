// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.search.Hosting;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.state.Lang;

/**
 * The country in the name of a key: a flag that is already there, a code such as "NL-2", the name of a country or a
 * city where many servers stand. It is what the owner of the server says about it, and nobody is asked. Without a
 * known country there is no flag.
 */
public final class Flag {
    private static final Pattern DRAWN = Pattern.compile("[\\x{1F1E6}-\\x{1F1FF}]{2}");
    // A code stands alone, before a number or in brackets. "NO LIMIT" is not Norway.
    private static final Pattern CODE = Pattern.compile("(?:^|[\\[(|])\\s*([A-Z]{2})(?=\\s*(?:$|[-_#|\\])]|\\d))");
    private static final String CITIES = "nl amsterdam rotterdam;de frankfurt berlin munich nuremberg falkenstein düsseldorf dusseldorf;"
        + "fi helsinki;gb london manchester uk england;fr paris marseille strasbourg;pl warsaw;se stockholm;at vienna;ch zurich geneva;"
        + "es madrid barcelona;it milan rome;cz prague;lv riga;ee tallinn;lt vilnius;ua kyiv kiev;md chisinau;tr istanbul;ae dubai uae;"
        + "jp tokyo osaka;kr seoul korea;hk hong+kong;tw taipei;in mumbai delhi bangalore;au sydney melbourne;ca toronto montreal vancouver;"
        + "us new+york los+angeles chicago dallas miami seattle ashburn san+jose usa;br sao+paulo;kz almaty astana;am yerevan;ge tbilisi;"
        + "rs belgrade;bg sofia;ro bucharest;hu budapest;no oslo;dk copenhagen;be brussels;ie dublin;pt lisbon;gr athens;id jakarta;"
        + "my kuala+lumpur;th bangkok;vn hanoi;za johannesburg;il tel+aviv;ru moscow;mx mexico";
    private static final int MAX_LOCALES = 4;
    private static final Pattern SPLIT = Pattern.compile("[^\\p{L}\\p{M}]+");
    private static final Set<String> CODES = new HashSet<>(Arrays.asList(Locale.getISOCountries()));
    private static final Map<String, Map<String, String>> PLACES = new LinkedHashMap<String, Map<String, String>>(8, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Map<String, String>> eldest) { return size() > MAX_LOCALES; }
    };

    private Flag() { }

    /** Names of countries in English and in the language of the app, and the cities, all in lower case. */
    private static synchronized Map<String, String> places(String language) {
        return PLACES.computeIfAbsent(language, key -> {
            Map<String, String> result = new HashMap<>();
            for (String code : Locale.getISOCountries())
                for (Locale words : new Locale[]{Locale.ENGLISH, Locale.forLanguageTag(key)})
                    result.put(new Locale("", code).getDisplayCountry(words).toLowerCase(words), code);
            for (String row : CITIES.split(";")) {
                String[] names = row.split(" ");
                for (int i = 1; i < names.length; i++) result.put(names[i].replace('+', ' '), names[0].toUpperCase(Locale.ROOT));
            }
            return result;
        });
    }

    /** The flag, or null when the name says nothing about a country. */
    public static String of(String name) {
        int chain = name.lastIndexOf('\u2192');
        String end = chain < 0 ? null : of(name.substring(chain + 1));
        if (end != null) return end;
        Matcher drawn = DRAWN.matcher(name);
        if (drawn.find()) return drawn.group();
        String code = code(name);
        return code == null ? null : draw(code);
    }

    public static boolean country(String code) { return CODES.contains(code); }

    /** Two capital letters of the country, or null when the name says nothing about it. Of a chain it is the last one that has one, because sites see that. */
    public static String code(String name) {
        int chain = name.lastIndexOf('\u2192');
        String end = chain < 0 ? null : code(name.substring(chain + 1));
        if (end != null) return end;
        Matcher drawn = DRAWN.matcher(name);
        if (drawn.find()) {
            String flag = drawn.group(), code = "" + (char) (flag.codePointAt(0) - 0x1F1E6 + 'A') + (char) (flag.codePointAt(2) - 0x1F1E6 + 'A');
            if (country(code)) return code;
            name = plain(name); // the flag of the European Union is no country, and the words after it may name one
        }
        Matcher letters = CODE.matcher(name);
        if (letters.find() && country(letters.group(1))) return letters.group(1);
        if (!hasLetter(name)) return null;
        String[] words = SPLIT.split(name.toLowerCase(Locale.ROOT));
        Map<String, String> places = places(Lang.t("language_code"));
        for (int size = 3; size > 0; size--) for (int i = 0; i + size <= words.length; i++) {
            if (words[i].isEmpty()) continue;
            if (size == 1) {
                String found = places.get(words[i]);
                if (found != null) return found;
            } else {
                StringBuilder text = new StringBuilder(words[i]);
                for (int j = 1; j < size; j++) text.append(' ').append(words[i + j]);
                String found = places.get(text.toString());
                if (found != null) return found;
            }
        }
        return null;
    }

    private static boolean hasLetter(String name) {
        for (int i = 0; i < name.length(); i++) if (Character.isLetter(name.charAt(i))) return true;
        return false;
    }

    /** The flag of a country as text. */
    public static String draw(String code) {
        return new StringBuilder().appendCodePoint(0x1F1E6 + code.charAt(0) - 'A').appendCodePoint(0x1F1E6 + code.charAt(1) - 'A').toString();
    }

    /** The name without a flag of its own, for a place that shows the flag beside it. */
    public static String plain(String name) {
        if (Pairs.codes(name) != null) return Pairs.words(name);
        String rest = DRAWN.matcher(Hosting.shown(name)).replaceAll("").trim(); // nor the number of a network, which says nothing to a person
        return rest.isEmpty() ? name : rest;
    }

    /** The name after its flag, once. */
    public static String named(String name) {
        String flag = of(name);
        return flag == null ? name : flag + " " + plain(name);
    }
}
