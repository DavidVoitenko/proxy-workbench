// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** A small strict reader and writer. Android's own classes are not available to the tests on the JVM. */
public final class Json {
    private Json() { }

    private static void require(boolean valid, String code) {
        if (!valid) throw new OpenNodes.Failure(code);
    }

    private static final class Reader {
        private final String text;
        private final boolean loose;
        private int at;

        Reader(String text, boolean loose) {
            this.text = text;
            this.loose = loose;
        }

        private void space() {
            while (at < text.length() && " \t\r\n".indexOf(text.charAt(at)) >= 0) at++;
        }

        private char next() {
            require(at < text.length(), "invalid_json");
            return text.charAt(at++);
        }

        private boolean take(char expected) {
            space();
            if (at >= text.length() || text.charAt(at) != expected) return false;
            at++;
            return true;
        }

        private Object value(int depth) {
            require(depth <= 12, "invalid_json");
            space();
            char first = next();
            if (first == '{') {
                Map<String, Object> result = new LinkedHashMap<>();
                if (take('}')) return result;
                do {
                    require(take('"'), "invalid_json");
                    String name = string();
                    require(take(':') && (loose || !result.containsKey(name)), "invalid_json");
                    result.put(name, value(depth + 1));
                } while (take(','));
                require(take('}'), "invalid_json");
                return result;
            }
            if (first == '[') {
                List<Object> result = new ArrayList<>();
                if (take(']')) return result;
                do result.add(value(depth + 1)); while (take(','));
                require(take(']'), "invalid_json");
                return result;
            }
            if (first == '"') return string();
            int start = at - 1;
            while (at < text.length() && ",]} \t\r\n".indexOf(text.charAt(at)) < 0) at++;
            String word = text.substring(start, at);
            if (word.equals("true") || word.equals("false")) return word.equals("true");
            if (word.equals("null")) return null;
            if (loose && word.matches("-?[0-9]+(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?") && !word.matches("-?(?:0|[1-9][0-9]{0,17})(?:\\.0)?")) return word;
            require(word.matches("-?(?:0|[1-9][0-9]{0,17})(?:\\.0)?"), "invalid_json");
            return Long.valueOf(word.endsWith(".0") ? word.substring(0, word.length() - 2) : word);
        }

        private String string() {
            StringBuilder result = new StringBuilder();
            for (char c; (c = next()) != '"';) {
                require(c >= 32, "invalid_json");
                if (c == '\\') {
                    c = next();
                    int escape = "\"\\/bfnrt".indexOf(c);
                    if (c == 'u') {
                        require(at + 4 <= text.length() && text.substring(at, at + 4).matches("[0-9A-Fa-f]{4}"), "invalid_json");
                        c = (char) Integer.parseInt(text.substring(at, at + 4), 16);
                        at += 4;
                    } else {
                        require(escape >= 0, "invalid_json");
                        c = "\"\\/\b\f\n\r\t".charAt(escape);
                    }
                }
                result.append(c);
            }
            return result.toString();
        }
    }

    /** Sorted without ASCII escapes is the canonical text of model.py, ASCII is used everywhere else. */
    public static void write(StringBuilder out, Object value, boolean sorted, boolean ascii) {
        if (value instanceof Map) {
            Map<?, ?> map = sorted ? new TreeMap<>((Map<?, ?>) value) : (Map<?, ?>) value;
            char mark = '{';
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                out.append(mark);
                mark = ',';
                write(out, entry.getKey(), sorted, ascii);
                out.append(':');
                write(out, entry.getValue(), sorted, ascii);
            }
            out.append(mark == '{' ? "{}" : "}");
        } else if (value instanceof Collection) {
            char mark = '[';
            for (Object item : (Collection<?>) value) {
                out.append(mark);
                mark = ',';
                write(out, item, sorted, ascii);
            }
            out.append(mark == '[' ? "[]" : "]");
        } else if (value instanceof String) {
            out.append('"');
            for (char c : ((String) value).toCharArray()) {
                int escape = "\"\\\b\f\n\r\t".indexOf(c);
                if (escape >= 0) out.append('\\').append("\"\\bfnrt".charAt(escape));
                else if (c < 32 || ascii && c > 126) out.append(String.format(Locale.ROOT, "\\u%04x", (int) c));
                else out.append(c);
            }
            out.append('"');
        } else {
            out.append(value);
        }
    }

    public static String text(Object value) {
        StringBuilder out = new StringBuilder();
        write(out, value, false, true);
        return out.toString();
    }

    @SuppressWarnings("unchecked")
    public static Map<String, Object> object(Object value) {
        require(value instanceof Map, "invalid_json");
        return (Map<String, Object>) value;
    }

    /** One object and nothing after it. A repeated name is refused, because two readers could disagree about it. */
    public static Map<String, Object> read(String text) {
        return object(whole(new Reader(text, false)));
    }

    /** An object or a list of a stranger's page: numbers with a fraction are texts, and the last of two equal names counts. */
    public static Object loose(String text) { return whole(new Reader(text, true)); }

    private static Object whole(Reader reader) {
        Object value = reader.value(0);
        reader.space();
        require(reader.at == reader.text.length(), "invalid_json");
        return value;
    }

    // ---- Fields of a known document. Any other type is an error, never a guess. ----

    public static String string(Map<String, Object> document, String name) {
        require(document.get(name) instanceof String, "invalid_json");
        return (String) document.get(name);
    }

    public static long number(Map<String, Object> document, String name) {
        require(document.get(name) instanceof Long, "invalid_json");
        return (Long) document.get(name);
    }

    public static boolean flag(Map<String, Object> document, String name) { return Boolean.TRUE.equals(document.get(name)); }

    public static List<?> list(Map<String, Object> document, String name) {
        Object value = document.get(name);
        require(value == null || value instanceof List, "invalid_json");
        return value == null ? Collections.emptyList() : (List<?>) value;
    }

    public static List<String> strings(Map<String, Object> document, String name) {
        List<String> result = new ArrayList<>();
        for (Object item : list(document, name)) {
            require(item instanceof String, "invalid_json");
            result.add((String) item);
        }
        return result;
    }
}
