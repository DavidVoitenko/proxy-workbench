// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.security.MessageDigest;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.state.Phone;

/** One main-thread review, permission prompt and start. Only the ticket crosses Binder. */
public final class VpnRequest {
    private static final Pattern NAME = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)+");
    static final long LIMIT_MS = 5 * 60_000L;
    /** Limit of each list in the open mode. */
    public static final int APART = 50;
    private static final int INSIDE = 8; // apps of the private pool
    public final String ticket = UUID.randomUUID().toString();
    public final int index;
    public final boolean backup, cellularOnly, split;
    public final boolean open;
    private final String owner;
    private final byte[] pool;
    private final long created;
    private final Map<String, Installed> apps = new LinkedHashMap<>();
    private final Set<String> passing = new LinkedHashSet<>(); // see passing(names)
    private boolean confirmed, consumed, blocked;

    public interface Lookup { Installed find(String name) throws Exception; }
    public interface Rule { void add(String name) throws Exception; }

    static final class Installed {
        final int uid;
        final long installed, updated;
        Installed(int uid, long installed, long updated) {
            this.uid = uid;
            this.installed = installed;
            this.updated = updated;
        }
        boolean matches(Installed other) {
            return other != null && uid == other.uid && installed == other.installed && updated == other.updated;
        }
    }

    public VpnRequest(byte[] pool, int index, boolean backup, boolean cellularOnly, boolean split,
               String input, String owner, int ownUid, Lookup lookup, long now) throws Exception {
        open = false;
        this.pool = pool.clone();
        this.index = index;
        this.backup = backup;
        this.cellularOnly = cellularOnly;
        this.split = split;
        this.created = now;
        this.owner = owner;
        for (String name : parse(split, input, INSIDE)) {
            if (owner.equals(name) || apps.containsKey(name)) throw new IllegalArgumentException();
            Installed app = lookup.find(name);
            if (app == null || app.uid < 0 || app.uid == ownUid) throw new IllegalArgumentException();
            for (Installed known : apps.values())
                if (app.uid == known.uid) throw new IllegalArgumentException();
            apps.put(name, app);
        }
    }

    private VpnRequest(byte[] state, boolean only, String owner, long now) {
        open = true;
        pool = state.clone();
        index = 0;
        backup = cellularOnly = false;
        split = only;
        created = now;
        this.owner = owner;
    }

    /** Android takes an empty allow list to mean every app. Refuse it even if the last app was just removed. */
    public static VpnRequest open(byte[] state, String packages, boolean only, String owner, int ownUid, Lookup lookup, long now) {
        VpnRequest request = new VpnRequest(state, only, owner, now);
        for (String name : parse(!packages.isEmpty(), packages, APART)) {
            if (only && owner.equals(name)) continue;
            if (owner.equals(name) || request.apps.containsKey(name)) throw new IllegalArgumentException();
            Installed app;
            try { app = lookup.find(name); }
            catch (Exception missing) { continue; }
            if (app != null && app.uid >= 0 && app.uid != ownUid) request.apps.put(name, app);
        }
        if (only && request.apps.isEmpty()) throw new IllegalArgumentException();
        return request;
    }

    /**
     * Apps that go past the VPN by the rules of Passing, beside those that the person has chosen. In a list of allowed apps they
     * have no place: everything else is outside there. None of them may stop a start, because the person has not named them.
     */
    public VpnRequest passing(Set<String> names) {
        if (!open || confirmed) throw new IllegalStateException();
        passing.addAll(added(names));
        return this;
    }

    /** What these names add to the choice of the person, whose own exceptions are outside already. */
    private Set<String> added(Set<String> names) {
        Set<String> found = new LinkedHashSet<>();
        if (!split) for (String name : names)
            if (!owner.equals(name) && !apps.containsKey(name) && NAME.matcher(name).matches()) found.add(name);
        return found;
    }

    /** Android closes everything outside the VPN now, so there these apps would have no way at all. */
    public void keepInside() {
        blocked = true;
        passing.clear();
    }

    /** Whether Android blocked connections without a VPN when the interface was opened with this request. */
    public boolean blocked() { return blocked; }

    /**
     * Whether the interface has to be opened again. Android fixes the apps outside when it opens, and "Block connections without
     * VPN" decides about them and about the way to the devices of the home. `names`: what has to go past the VPN now.
     */
    public boolean outdated(Set<String> names, boolean blockedNow) {
        return open && !split && (blocked != blockedNow || !passing.equals(blockedNow ? Collections.emptySet() : added(names)));
    }

    /** What goes past the VPN by itself. */
    public Set<String> passing() { return Collections.unmodifiableSet(passing); }

    /** A delayed permission result may withdraw an exception, never add one. */
    public void retainPassing(Set<String> current) { passing.retainAll(current); }

    /** A temporary road rule must not apply manual edits saved for the next connection. */
    public String manualForReopen(String saved, Set<String> next) {
        return Collections.disjoint(passing, Phone.ROAD.keySet()) && Collections.disjoint(next, Phone.ROAD.keySet())
            ? saved : String.join(",", packageNames());
    }

    private static String[] parse(boolean split, String input, int most) {
        if (!split && input.isEmpty()) return new String[0];
        if (!split || input.length() > 256 * most) throw new IllegalArgumentException();
        String[] names = input.split(",", -1);
        if (names.length > most) throw new IllegalArgumentException();
        for (int i = 0; i < names.length; i++) {
            if (names[i].length() > 1024) throw new IllegalArgumentException(); // thousands of spaces would take seconds
            String name = names[i].replaceAll("^ +| +$", "");
            if (name.length() > 255 || !NAME.matcher(name).matches()) throw new IllegalArgumentException();
            names[i] = name;
        }
        return names;
    }

    public Iterable<String> packageNames() { return Collections.unmodifiableSet(apps.keySet()); }
    public String names() {
        Set<String> all = new LinkedHashSet<>(apps.keySet());
        all.addAll(passing);
        return String.join("\n", all);
    }
    public boolean includes(String name) { return apps.containsKey(name); }
    /** Every app that the words "outside the VPN" or "only these apps" are about. */
    public int count() { return apps.size() + passing.size(); }

    public void checkApps(Lookup lookup) throws Exception {
        if (!split) return; // An app outside the VPN gives it no access when replaced.
        for (Map.Entry<String, Installed> entry : apps.entrySet()) {
            Installed current = lookup.find(entry.getKey());
            // An update keeps the chosen UID. Only the private pool needs a new review after it.
            if (open ? current == null || current.uid != entry.getValue().uid : !entry.getValue().matches(current))
                throw new IllegalStateException();
        }
    }

    private void check(byte[] revision, long now, Lookup lookup) throws Exception {
        if (!MessageDigest.isEqual(pool, revision) || (!open && split && (now < created || now - created >= LIMIT_MS)))
            throw new IllegalStateException();
        checkApps(lookup);
    }

    public void confirm(byte[] revision, int server, boolean backups, boolean mobile, boolean selected,
                 String input, long now, Lookup lookup) throws Exception {
        if (open || confirmed || index != server || backup != backups || cellularOnly != mobile || split != selected
                || !names().equals(String.join("\n", parse(selected, input, INSIDE)))) throw new IllegalStateException();
        check(revision, now, lookup);
        confirmed = true;
    }

    public void confirmOpen(byte[] revision) {
        if (!open || confirmed || !MessageDigest.isEqual(pool, revision)) throw new IllegalStateException();
        confirmed = true;
    }

    // Configure one NEW builder. Any error discards it, even after a partial allow list.
    public void configure(byte[] revision, long now, Lookup lookup, Rule allow, Rule exclude) throws Exception {
        if (!confirmed || consumed) throw new IllegalStateException();
        consumed = true;
        check(revision, now, lookup);
        if (split) {
            if (apps.isEmpty()) throw new IllegalStateException();
            for (String name : apps.keySet()) allow.add(name);
        } else {
            exclude.add(owner);
            for (String name : apps.keySet()) exclude.add(name);
            for (java.util.Iterator<String> next = passing.iterator(); next.hasNext();) {
                String name = next.next();
                try { exclude.add(name); }
                catch (Exception gone) {
                    // The road list on the home screen describes the interface actually opened.
                    if (Phone.ROAD.containsKey(name)) next.remove();
                }
            }
        }
    }
}
