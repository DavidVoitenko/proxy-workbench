// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.List;

/**
 * The parts of others inside the app. packaging/notices.py writes the file while the app is built: a table with one line for
 * each part, then every text once, below a line with its number and the names of the parts that it belongs to.
 */
public final class Licences {
    public static final String FILE = "THIRD_PARTY_NOTICES.txt";

    public static final class Part {
        public final String name, version, licence, source;

        Part(String name, String version, String licence, String source) {
            this.name = name;
            this.version = version;
            this.licence = licence;
            this.source = source;
        }
    }

    public final List<Part> parts = new ArrayList<>();
    private final String table;
    private final String[] texts;

    public Licences(String file) {
        texts = file.split("\n(?===== \\d+ ==== )");
        table = texts[0];
        for (String line : table.split("\n")) {
            String[] cells = line.split(" \\| ", -1);
            if (cells.length == 4 && !cells[0].equals("Name")) parts.add(new Part(cells[0].trim(), cells[1].trim(), cells[2].trim(), cells[3].trim()));
        }
    }

    /** A paragraph without the line ends of a wide screen. The lines of a list and of the owners stay lines. */
    public static String flow(String paragraph) {
        return paragraph.trim().replaceAll("[ \\t]*\n[ \\t]*(?!Copyright|\\([cC]\\)|[-*]|\\d+\\.|\\(?[a-z0-9]\\)|https?:|\\s)", " ").replaceAll(" {2,}", " ");
    }

    /** The remark about a part and its texts, one below the other. */
    public List<String> texts(Part part) {
        List<String> found = new ArrayList<>();
        int remark = table.indexOf("\n" + part.name + ": ");
        if (remark >= 0) {
            int end = table.indexOf('\n', remark + 1);
            found.add(table.substring(remark + part.name.length() + 3, end < 0 ? table.length() : end).trim());
        }
        String name = part.version.equals("-") ? part.name : part.name + " " + part.version;
        for (int i = 1; i < texts.length; i++) {
            int line = texts[i].indexOf('\n');
            String users = ", " + texts[i].substring(texts[i].indexOf("==== ", 5) + 5, line) + ", ";
            if (users.contains(", " + name + ", ")) found.add(texts[i].substring(line).trim());
        }
        return found;
    }
}
