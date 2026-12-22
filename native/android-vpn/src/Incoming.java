// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.Locale;

/** What a scanned code, an opened link or a pasted text is. The screen then calls the class in the comment. */
enum Incoming {
    TASK,           // EntryTask: a task of the desktop wizard
    SERIES,         // QrSeries: one of several codes
    SUBSCRIPTION,   // OpenNodes.subscription, then a download
    KEYS,           // OpenNodes.parse, then the review
    ANSWER,         // an answer for the computer that somebody showed to a phone by mistake
    PAGE,           // some other web address: never opened by this app
    UNKNOWN;

    static Incoming of(String text) {
        String line = text.trim(), low = line.toLowerCase(Locale.ROOT);
        if (EntryTask.recognized(line)) return TASK;
        if (line.startsWith(EntryTask.RESULT)) return ANSWER;
        if (QrSeries.recognized(line)) return SERIES;
        if (line.isEmpty() || line.length() > OpenNodes.MAX_BYTES) return UNKNOWN;
        try {
            OpenNodes.parse(line);
            return KEYS;
        } catch (OpenNodes.Failure other) {
            // An address of a list looks like any other web address, so the person decides.
            if (OpenNodes.subscription(line) != null) return SUBSCRIPTION;
            return low.startsWith("http://") || low.startsWith("https://") ? PAGE : UNKNOWN;
        }
    }
}
