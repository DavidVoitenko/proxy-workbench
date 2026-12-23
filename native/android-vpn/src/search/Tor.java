// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import android.content.Context;
import android.content.SharedPreferences;
import java.io.File;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;

/**
 * The way through the Tor network, engine/tor.go. It is slow and passes where nearly everything else is closed. It is used
 * only after the person has said yes to it, and then it is the last one of a search.
 */
public final class Tor {
    private static final int LINES = 40;
    private static final String FILE = "tor-v1";

    private Tor() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("ways", Context.MODE_PRIVATE); }

    /** The program of the Tor Project in the package of the app. Android starts programs from no other place. */
    private static File program(Context context) { return new File(context.getApplicationInfo().nativeLibraryDir, "libtor.so"); }

    private static File folder(Context context) { return new File(context.getNoBackupFilesDir(), "tor"); }

    /** A smaller package may come without it. */
    public static boolean here(Context context) { return program(context).isFile(); }

    /** The person has said yes. */
    public static boolean on(Context context) { return memory(context).getBoolean("tor", false) && here(context); }

    public static void on(Context context, boolean allowed) { memory(context).edit().putBoolean("tor", allowed).apply(); }

    /** The person's own bridges, one in a line. Whoever reads them could close them, so they are sealed. Not on the main thread. */
    public static String bridges(Context context) {
        String saved = OpenStore.secret(context, FILE);
        return saved == null ? "" : saved;
    }

    public static void bridges(Context context, String lines) throws Exception { OpenStore.secret(context, FILE, lines.isEmpty() ? null : lines); }

    /**
     * What a person has pasted, tidy. The core reads every line again. A bot sends words around its lines, and those are
     * left out, but a text without any bridge is a mistake that the person has to see.
     */
    public static String tidy(String text) {
        List<String> lines = new ArrayList<>();
        for (String line : text.replace("\uFEFF", "").split("[\r\n]+")) {
            line = line.trim().replaceAll("\\s+", " ").replaceFirst("(?i)^bridge ", "");
            if (line.matches("(?:obfs4|webtunnel|snowflake|meek_lite) [\\x21-\\x7e]+ [\\x20-\\x7e]+") && line.length() <= 4000 && !lines.contains(line)) lines.add(line);
        }
        if (lines.isEmpty() && !text.trim().isEmpty()) throw new OpenNodes.Failure("no_bridges");
        if (lines.size() > LINES) throw new OpenNodes.Failure("too_large");
        return String.join("\n", lines);
    }

    /** For the core. Not on the main thread. */
    public static Map<String, Object> task(Context context) {
        Map<String, Object> task = new LinkedHashMap<>();
        task.put("Program", program(context).getPath());
        task.put("Folder", folder(context).getPath());
        String own = bridges(context);
        task.put("Own", own.isEmpty() ? Collections.emptyList() : new ArrayList<Object>(java.util.Arrays.asList(own.split("\n"))));
        task.put("Ask", true);
        task.put("Android", (long) android.os.Build.VERSION.SDK_INT);
        return Collections.singletonMap("Tor", task);
    }

    /** "Delete everything" leaves neither bridges nor what tor remembers. */
    public static void cleared(Context context) {
        on(context, false);
        delete(folder(context));
    }

    private static void delete(File file) {
        File[] inside = file.listFiles();
        if (inside != null) for (File next : inside) delete(next);
        file.delete();
    }
}
