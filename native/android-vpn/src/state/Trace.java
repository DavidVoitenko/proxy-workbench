// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** A crash in words that may leave the phone: names of classes and methods, and nothing that a person has typed. No Android here. */
final class Trace {
    private static final String OWN = "org.proxyworkbench.vpn.";
    private static final int CAUSES = 4, FRAMES = 12, STRANGE = 4, LONG = 300;
    /** A word that can only be part of a sentence or a name in code. An address, a login and a number of a server cannot. */
    private static final Pattern WORD = Pattern.compile("[('\\[]*(?:[A-Za-z]{1,24}|-?[0-9]{1,5}|(?:android|androidx|java|javax|dalvik|libcore|com\\.android|org\\.proxyworkbench)(?:[./$][\\w$]+)+;?)[,.;:)'\\]]*");
    private static final Pattern QUOTED = Pattern.compile("\"[^\"]*\"|\u201c[^\u201d]*\u201d|\u00ab[^\u00bb]*\u00bb|(?<![A-Za-z])'[^']*'(?![A-Za-z])");
    private static final Pattern ADDRESS = Pattern.compile("[a-z][a-z0-9+.-]*://\\S+|[0-9]{1,3}(?:\\.[0-9]{1,3}){3}(?::[0-9]+)?|\\S*@\\S*\\.\\S+");
    private static final Pattern STOOD = Pattern.compile("\\s+at ([\\w.$<>]+)\\((?:[^:)]*:([0-9]+)|[^)]*)\\).*"),
        BELOW = Pattern.compile("(?:android|art|skia|std)::[\\w:~<>]{3,}|_ZN?[\\w]{6,}|\\blib[\\w.+-]{2,40}\\.so\\b|\\b(?:Gr|Sk|egl|gl|vk)[A-Z]\\w+(?:::~?\\w+)?");
    private static final Pattern CALL = Pattern.compile("^(?:created by )?([\\w./*()\\[\\]{}\\u00b7-]+?)(?:\\([^()]*\\))?(?: in goroutine [0-9]+)?$"),
        PLACE = Pattern.compile("^\\s+\\S*?([\\w.-]+\\.(?:go|s):[0-9]+)(?: \\+0x[0-9a-f]+)?$");

    private Trace() { }

    /** The kind of the error, its message without anything private, and where it has happened. */
    static String of(Throwable error, String thread) {
        StringBuilder text = new StringBuilder("thread ").append(thread.matches("[\\w -]{1,40}") ? thread : "\u2026").append('\n');
        int causes = 0;
        for (Throwable cause = error; cause != null && causes < CAUSES; cause = cause.getCause(), causes++) {
            text.append(causes == 0 ? "" : "caused by ").append(cause.getClass().getName());
            String said = cause.getMessage() == null ? "" : words(cause);
            text.append(said.isEmpty() ? "" : ": " + said).append('\n');
            int shown = 0, strange = 0;
            for (StackTraceElement line : cause.getStackTrace()) {
                // The first ones name the method of Android that has refused, and of the others only ours tell anything.
                boolean own = line.getClassName().startsWith(OWN);
                if (!own && strange++ >= STRANGE) continue;
                if (shown++ == FRAMES) break;
                text.append("  ").append(own ? line.getClassName().substring(OWN.length()) : line.getClassName())
                    .append('.').append(line.getMethodName()).append(':').append(line.getLineNumber()).append('\n');
            }
        }
        return text.toString();
    }

    /** Java itself writes the messages about missing methods and empty references. All others may repeat what somebody has typed. */
    private static String words(Throwable error) {
        boolean code = error instanceof LinkageError || error instanceof NullPointerException || error instanceof ClassCastException
            || error instanceof IndexOutOfBoundsException && error.getStackTrace().length > 0 && !error.getStackTrace()[0].getClassName().startsWith(OWN);
        return code ? cut(ADDRESS.matcher(error.getMessage()).replaceAll("\u2026")) : message(error.getMessage());
    }

    static String message(String text) {
        StringBuilder result = new StringBuilder();
        for (String word : QUOTED.matcher(text == null ? "" : text).replaceAll("\u2026").trim().split("\\s+")) {
            String safe = WORD.matcher(word).matches() ? word : "\u2026";
            if (safe.equals("\u2026") && result.length() > 0 && result.charAt(result.length() - 1) == '\u2026') continue;
            result.append(result.length() == 0 ? "" : " ").append(safe);
        }
        return cut(result.toString());
    }

    private static String cut(String text) { return text.length() > LONG ? text.substring(0, LONG) + "\u2026" : text; }

    /** From the record of Android: where the main thread stood, or the functions below Java that have failed. */
    static String ended(boolean still, int status, String trace) {
        StringBuilder text = new StringBuilder(still ? "the app did not answer\n" : "crash below Java, signal " + status + "\n");
        int shown = 0;
        if (still) {
            int main = trace.indexOf("\"main\"");
            if (main >= 0) for (String line : trace.substring(main).split("\n")) {
                if (line.trim().isEmpty() || shown == 2 * FRAMES) break;
                Matcher frame = STOOD.matcher(line);
                if (!frame.matches()) continue;
                text.append("  ").append(frame.group(1).startsWith(OWN) ? frame.group(1).substring(OWN.length()) : frame.group(1)).append(frame.group(2) == null ? "" : ":" + frame.group(2)).append('\n');
                shown++;
            }
            return text.toString();
        }
        String last = "";
        for (Matcher name = BELOW.matcher(trace); name.find() && shown < 2 * FRAMES; ) {
            String found = name.group();
            if (found.equals(last)) continue;
            text.append("  ").append(last = found.length() > 120 ? found.substring(0, 120) : found).append('\n');
            shown++;
        }
        return text.toString();
    }

    /** What the core has written before it died, or an empty text when that says nothing. Arguments of functions stay out. */
    static String core(int code, String errors) {
        StringBuilder text = new StringBuilder();
        int shown = 0;
        boolean stack = false;
        for (String line : errors.split("\r?\n")) {
            if (text.length() == 0) {
                if (line.startsWith("panic: ") || line.startsWith("fatal error: ") || line.startsWith("runtime: ") || line.startsWith("SIG"))
                    text.append(message(line)).append('\n');
                continue;
            }
            if (line.startsWith("goroutine ")) {
                if (stack) break;               // only the one that has failed
                stack = true;
                continue;
            }
            if (!stack || shown == 2 * FRAMES) continue;
            Matcher place = PLACE.matcher(line), call = CALL.matcher(line);
            if (place.matches()) text.append("    ").append(place.group(1)).append('\n');
            else if (call.matches()) text.append("  ").append(call.group(1)).append('\n');
            else continue;
            shown++;
        }
        return text.length() == 0 ? "" : String.format(Locale.ROOT, "core, exit %d%n", code).replace("\r", "") + text;
    }
}
