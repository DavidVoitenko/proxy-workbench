// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.File;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

/** The texts of res/values* for tests on the JVM, read as Android reads them. */
public final class Texts {
    public static final List<String> LANGUAGES = Arrays.asList("en", "ru", "de", "es", "fr", "it", "ja", "pl", "pt", "tr", "uk", "zh",
        "ar", "fa", "hi", "in", "ko", "vi", "ur", "bn", "uz", "kk", "az", "my");
    /** Those that the computer speaks as well. */
    static final List<String> DESKTOP = LANGUAGES.subList(0, 12);

    private Texts() { }

    public static void use(String language) throws Exception {
        Map<String, String> english = load("en"), texts = load(language);
        Lang.use(name -> texts.getOrDefault(name, english.get(name))); // as Android does while a translation is on its way
    }

    /** From all files of the language, so that a part of the app can keep its texts in one of its own. */
    static Map<String, String> load(String language) throws Exception {
        File[] files = new File("res/values" + (language.equals("en") ? "" : "-" + language)).listFiles((folder, name) -> name.endsWith(".xml"));
        if (files == null) throw new AssertionError("No texts in " + language);
        Arrays.sort(files);
        Map<String, String> result = new LinkedHashMap<>();
        for (File file : files) {
            NodeList rows = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).getElementsByTagName("string");
            for (int i = 0; i < rows.getLength(); i++) {
                Element row = (Element) rows.item(i);
                if (result.put(row.getAttribute("name"), plain(row.getTextContent())) != null)
                    throw new AssertionError("Twice, now in " + file + ": " + row.getAttribute("name"));
            }
        }
        return result;
    }

    private static String plain(String raw) {
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < raw.length(); i++) {
            char c = raw.charAt(i);
            if (c == '\'' || c == '"') throw new AssertionError("Android drops a bare quotation mark: " + raw);
            if (c == '\\') {
                c = raw.charAt(++i);
                if (c == 'n') c = '\n';
                else if ("'\"@?\\".indexOf(c) < 0) throw new AssertionError("Unknown escape: " + raw);
            }
            text.append(c);
        }
        return text.toString();
    }
}
