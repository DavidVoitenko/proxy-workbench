// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class VpnRequestTest {
    private static final String OWN = "org.proxyworkbench.vpn.test";
    private static final String A = "org.example.one", B = "org.example.two", BOTH = A + ", " + B;
    private static final byte[] POOL = {1, 2, 3};
    private static final VpnRequest.Lookup INSTALLED = name ->
        A.equals(name) ? new VpnRequest.Installed(10100, 10, 11) :
        B.equals(name) ? new VpnRequest.Installed(10101, 12, 13) : null;

    private interface Attempt { void run() throws Exception; }
    private static void refuse(Attempt attempt) throws Exception {
        try { attempt.run(); }
        catch (IllegalArgumentException | IllegalStateException expected) { return; }
        throw new AssertionError("Unexpected approval");
    }

    private static void expect(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    private static VpnRequest review(boolean split, String input, VpnRequest.Lookup lookup) throws Exception {
        return new VpnRequest(POOL, 1, true, false, split, input, OWN, 10001, lookup, 0);
    }

    private static void approve(VpnRequest request) throws Exception {
        request.confirm(POOL, 1, true, false, request.split, request.split ? BOTH : "", 1, INSTALLED);
    }

    private static void validation() throws Exception {
        for (String input : new String[]{"", "  ", A + ",", "," + A, A + ",," + B, A + "," + A,
                "org", "org.123", ".a.b", "a..b", "a.b.", "a.b/c", "a.b:c", "a.b\n", "a.b\u202e",
                "a.я", "org.*", OWN, "a.a,a.b,a.c,a.d,a.e,a.f,a.g,a.h,a.i"})
            refuse(() -> review(true, input, name -> new VpnRequest.Installed(10002 + name.hashCode() % 1000, 1, 2)));
        refuse(() -> review(false, A, INSTALLED)); // Never interpret a mixed request as full.
        refuse(() -> review(true, "org.missing", INSTALLED));
        refuse(() -> review(true, A, name -> new VpnRequest.Installed(10001, 1, 1)));
        refuse(() -> review(true, BOTH, name -> new VpnRequest.Installed(10200, 1, 1)));
        refuse(() -> review(true, A + " ".repeat(1100), INSTALLED)); // thousands of spaces would take seconds
        VpnRequest eight = review(true, "a.a,a.b,a.c,a.d,a.e,a.f,a.g,a.h",
            name -> new VpnRequest.Installed(10200 + name.charAt(2), 1, 1));
        expect(eight.count() == 8);
    }

    private static void consent() throws Exception {
        List<String> calls = new ArrayList<>();
        VpnRequest review = review(true, BOTH, INSTALLED);
        expect(review.names().equals(A + "\n" + B) && review.includes(A) && !review.includes(OWN));
        refuse(() -> review.configure(POOL, 0, INSTALLED, calls::add, calls::add));
        refuse(() -> review.confirm(POOL, 0, true, false, true, BOTH, 1, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, false, false, true, BOTH, 1, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, true, true, true, BOTH, 1, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, true, false, false, "", 1, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, true, false, true, A, 1, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, true, false, true, B + "," + A, 1, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, true, false, true, BOTH, VpnRequest.LIMIT_MS, INSTALLED));
        refuse(() -> review.confirm(POOL, 1, true, false, true, BOTH, 1, name -> null));
        expect(calls.isEmpty());
        approve(review);
        refuse(() -> approve(review));
        List<String> excluded = new ArrayList<>();
        review.configure(POOL, 2, INSTALLED, calls::add, excluded::add);
        expect(excluded.isEmpty() && calls.equals(Arrays.asList(A, B)));
        refuse(() -> review.configure(POOL, 2, INSTALLED, calls::add, excluded::add));
        VpnRequest full = review(false, "", INSTALLED);
        approve(full);
        full.configure(POOL, 2, INSTALLED, calls::add, excluded::add);
        expect(excluded.equals(Arrays.asList(OWN)) && calls.equals(Arrays.asList(A, B)));
        expect(!full.ticket.equals(review.ticket));
    }

    private static void startFailures() throws Exception {
        List<String> calls = new ArrayList<>();
        for (VpnRequest.Installed replacement : new VpnRequest.Installed[]{
                null, new VpnRequest.Installed(10555, 12, 13),
                new VpnRequest.Installed(10101, 13, 13), new VpnRequest.Installed(10101, 12, 14)}) {
            VpnRequest request = review(true, BOTH, INSTALLED);
            approve(request);
            refuse(() -> request.configure(POOL, 2, name -> B.equals(name) ? replacement : INSTALLED.find(name),
                calls::add, calls::add));
            refuse(() -> request.configure(POOL, 3, INSTALLED, calls::add, calls::add));
        }
        VpnRequest stale = review(true, BOTH, INSTALLED);
        approve(stale);
        refuse(() -> stale.configure(new byte[]{3, 2, 1}, 2, INSTALLED, calls::add, calls::add));
        VpnRequest expired = review(true, BOTH, INSTALLED);
        approve(expired);
        refuse(() -> expired.configure(POOL, VpnRequest.LIMIT_MS, INSTALLED, calls::add, calls::add));
        expect(calls.isEmpty());

        VpnRequest partial = review(true, BOTH, INSTALLED);
        approve(partial);
        refuse(() -> partial.configure(POOL, 2, INSTALLED, name -> {
            if (B.equals(name)) throw new IllegalStateException();
            calls.add(name);
        }, calls::add));
        refuse(() -> partial.configure(POOL, 3, INSTALLED, calls::add, calls::add));
        expect(calls.equals(Arrays.asList(A)));
    }

    private static void openMode() throws Exception {
        List<String> allowed = new ArrayList<>(), excluded = new ArrayList<>();
        VpnRequest request = VpnRequest.open(POOL, BOTH + ",org.removed.app", false, OWN, 10001, INSTALLED, 0);
        expect(request.open && !request.split && !request.backup && request.index == 0 && request.count() == 2);
        refuse(() -> request.configure(POOL, 0, INSTALLED, allowed::add, excluded::add));
        refuse(() -> request.confirmOpen(new byte[]{1}));
        refuse(() -> request.confirm(POOL, 0, false, false, false, "", 1, INSTALLED));
        request.confirmOpen(POOL);
        refuse(() -> request.confirmOpen(POOL));
        request.checkApps(name -> null); // Updating an app that stays outside does not stop the session.
        // The service may start later than an app selection would allow.
        request.configure(POOL, VpnRequest.LIMIT_MS * 2, INSTALLED, allowed::add, excluded::add);
        expect(allowed.isEmpty() && excluded.equals(Arrays.asList(OWN, A, B)));
        refuse(() -> request.configure(POOL, 0, INSTALLED, allowed::add, excluded::add));
        VpnRequest stale = VpnRequest.open(POOL, "", false, OWN, 10001, INSTALLED, 0);
        stale.confirmOpen(POOL);
        refuse(() -> stale.configure(new byte[]{9}, 0, INSTALLED, allowed::add, excluded::add));
        for (String bad : new String[]{OWN, A + "," + A, "org", A + ",", "a.b/c"})
            refuse(() -> VpnRequest.open(POOL, bad, false, OWN, 10001, INSTALLED, 0));
        // All sites use the server by default, so more than a few banks and services stay outside.
        StringBuilder many = new StringBuilder("org.bank.n0");
        for (int i = 1; i < VpnRequest.APART; i++) many.append(",org.bank.n").append(i);
        VpnRequest.Lookup any = name -> new VpnRequest.Installed(10200 + name.hashCode() % 100, 1, 1);
        expect(VpnRequest.open(POOL, many.toString(), false, OWN, 10001, any, 0).count() == VpnRequest.APART);
        refuse(() -> VpnRequest.open(POOL, many + ",org.bank.more", false, OWN, 10001, any, 0));
        expect(VpnRequest.open(POOL, many.toString(), true, OWN, 10001, any, 0).count() == VpnRequest.APART);
        refuse(() -> VpnRequest.open(POOL, many + ",org.bank.more", true, OWN, 10001, any, 0));
        expect(VpnRequest.open(POOL, "org.removed.app", false, OWN, 10001, name -> { throw new Exception(); }, 0).count() == 0);
        VpnRequest closed = review(false, "", INSTALLED);
        refuse(() -> closed.confirmOpen(POOL));
        expect(!closed.open);
    }

    private static void onlyApps() throws Exception {
        String shared = "org.example.shared", gone = "org.example.gone", missing = "org.example.missing";
        VpnRequest.Lookup lookup = name -> {
            if (name.equals(gone)) throw new Exception();
            if (name.equals(shared)) return new VpnRequest.Installed(10001, 1, 1);
            return INSTALLED.find(name);
        };
        List<String> allowed = new ArrayList<>(), excluded = new ArrayList<>();
        String dropped = String.join(",", gone, shared, missing, OWN);
        for (String empty : new String[]{"", gone, shared, missing, OWN, dropped})
            refuse(() -> VpnRequest.open(POOL, empty, true, OWN, 10001, lookup, 0));
        VpnRequest request = VpnRequest.open(POOL, BOTH + "," + dropped, true, OWN, 10001, lookup, 0);
        expect(request.open && request.split && request.count() == 2);
        refuse(() -> request.configure(POOL, 1, lookup, allowed::add, excluded::add));
        request.confirmOpen(POOL);
        request.configure(POOL, VpnRequest.LIMIT_MS * 2, lookup, allowed::add, excluded::add);
        expect(allowed.equals(Arrays.asList(A, B)) && excluded.isEmpty());
        request.checkApps(name -> new VpnRequest.Installed(lookup.find(name).uid, 10, 99));
        refuse(() -> request.checkApps(name -> new VpnRequest.Installed(10001, 10, 99)));
        refuse(() -> request.checkApps(name -> null));

        // If the last app disappears between review and establish, never give Android an empty list.
        allowed.clear();
        VpnRequest last = VpnRequest.open(POOL, A, true, OWN, 10001, lookup, 0);
        last.confirmOpen(POOL);
        refuse(() -> last.configure(POOL, 1, name -> null, allowed::add, excluded::add));
        refuse(() -> last.configure(POOL, 2, lookup, allowed::add, excluded::add));
        expect(allowed.isEmpty() && excluded.isEmpty());
        VpnRequest failed = VpnRequest.open(POOL, A, true, OWN, 10001, lookup, 0);
        failed.confirmOpen(POOL);
        refuse(() -> failed.configure(POOL, 1, lookup, name -> { throw new IllegalStateException(); }, excluded::add));
        expect(excluded.isEmpty());
    }

    private static java.util.Set<String> set(String... names) { return new java.util.LinkedHashSet<>(Arrays.asList(names)); }

    /** What goes past the VPN by itself stands beside the choice of the person, and never decides whether the VPN starts. */
    private static void passing() throws Exception {
        List<String> allowed = new ArrayList<>(), excluded = new ArrayList<>();
        String car = "org.example.car", gone = "org.example.gone";
        VpnRequest request = VpnRequest.open(POOL, A, false, OWN, 10001, INSTALLED, 0).passing(set(car, A, OWN, gone, "no name"));
        expect(request.passing().equals(set(car, gone)) && request.count() == 3 && request.names().equals(A + "\n" + car + "\n" + gone));
        request.confirmOpen(POOL);
        refuse(() -> request.passing(set(B)));
        request.configure(POOL, 1, INSTALLED, allowed::add, name -> {
            if (name.equals(gone)) throw new Exception(); // Android knows it no longer
            excluded.add(name);
        });
        expect(allowed.isEmpty() && excluded.equals(Arrays.asList(OWN, A, car)));

        // Android closes everything outside: the choice of the person stays as it is, and nothing is added to it.
        VpnRequest locked = VpnRequest.open(POOL, A, false, OWN, 10001, INSTALLED, 0).passing(set(car));
        locked.confirmOpen(POOL);
        locked.keepInside();
        excluded.clear();
        locked.configure(POOL, 1, INSTALLED, allowed::add, excluded::add);
        expect(excluded.equals(Arrays.asList(OWN, A)) && locked.count() == 1);

        // The person had switched off by hand what also goes past by itself. The interface is right as it is, or every change of
        // the server would open another one.
        expect(!request.outdated(set(car, A, gone), false) && !request.outdated(set(gone, car, OWN), false));
        expect(request.outdated(set(car, A), false) && request.outdated(set(), false) && request.outdated(set(car, gone, B), false));
        // Android blocks connections without a VPN since then, or no longer: both need another interface, also without such apps.
        expect(request.outdated(set(car, A, gone), true) && locked.outdated(set(car), false) && !locked.outdated(set(car), true));
        // Road is a temporary overlay. Disabling it preserves both the manual and the automatic exceptions.
        VpnRequest before = VpnRequest.open(POOL, A, false, OWN, 10001, INSTALLED, 0).passing(set(car));
        VpnRequest road = VpnRequest.open(POOL, A, false, OWN, 10001, INSTALLED, 0).passing(set(car, "com.waze", "com.spotify.music"));
        expect(road.outdated(before.passing(), false));
        expect(org.proxyworkbench.vpn.state.Phone.names(road.passing()).equals("Waze, Spotify"));
        VpnRequest after = VpnRequest.open(POOL, String.join(",", road.packageNames()), false, OWN, 10001, INSTALLED, 0)
            .passing(set(car));
        expect(before.names().equals(after.names()) && !after.outdated(before.passing(), false));
        // A protection change during the Android prompt may only remove exceptions.
        VpnRequest prompt = VpnRequest.open(POOL, A, false, OWN, 10001, INSTALLED, 0).passing(road.passing());
        prompt.confirmOpen(POOL);
        prompt.retainPassing(set(car, B));
        excluded.clear();
        prompt.configure(POOL, 1, INSTALLED, allowed::add, excluded::add);
        expect(excluded.equals(Arrays.asList(OWN, A, car)));
        expect(prompt.passing().equals(set(car)));
        // Reopening for road must not activate a manual choice deferred to the next connection.
        expect(before.manualForReopen(BOTH, set(car, "com.waze")).equals(A));
        expect(after.manualForReopen(BOTH, set(car)).equals(BOTH));
        VpnRequest paused = VpnRequest.open(POOL, A, false, OWN, 10001, INSTALLED, 0).passing(set("com.waze"));
        expect(paused.manualForReopen(BOTH, set(car)).equals(A));
        paused.confirmOpen(POOL);
        paused.configure(POOL, 1, INSTALLED, allowed::add, name -> {
            if (name.equals("com.waze")) throw new Exception();
        });
        expect(paused.passing().isEmpty() && paused.count() == 1);
        expect(paused.outdated(set("com.waze"), false));
        road.keepInside();
        expect(road.passing().isEmpty() && road.names().equals(A));

        VpnRequest plain = VpnRequest.open(POOL, "", false, OWN, 10001, INSTALLED, 0);
        expect(!plain.outdated(set(), false) && plain.outdated(set(), true));

        VpnRequest only = VpnRequest.open(POOL, A, true, OWN, 10001, INSTALLED, 0).passing(set(car));
        expect(!only.outdated(set(car), false) && !only.outdated(set(), true)); // everything else is outside there anyway
        expect(only.passing().isEmpty() && only.count() == 1);
        refuse(() -> review(false, "", INSTALLED).passing(set(car))); // the private pool carries everything
        expect(!review(false, "", INSTALLED).outdated(set(car), true));
    }

    /** Only devices of the same network stay outside, also with an address that hides an IPv4 one inside IPv6. */
    private static void routes() throws Exception {
        List<String> routes = new ArrayList<>();
        TunnelRoutes.add((address, bits) -> routes.add(address + "/" + bits));
        expect(routes.size() < 100); // each one is a message to the kernel
        for (String address : ("8.8.8.8 1.1.1.1 0.0.0.1 9.255.255.255 11.0.0.0 100.63.255.255 100.128.0.0 172.15.255.255 172.32.0.0 192.167.255.255 "
                + "192.169.0.0 198.18.0.2 223.255.255.255 240.0.0.1 255.255.255.254 64:ff9b::808:808 64:ff9b::c0a8:105 64:ff9b:1::1 "
                + "2002:c0a8:105::1 2001:0:1::1 2606:4700:4700::1111 ::1:2 3fff::1 fbff::1 fe00::1 fec0::1").split(" ")) if (covering(routes, address) != 1) throw new AssertionError(address);
        for (String address : "10.0.0.1 100.64.0.1 169.254.1.1 172.16.0.1 172.31.255.255 192.168.1.5 224.0.0.251 239.255.255.250 255.255.255.255 fc00::1 fdff::1 fe80::1 febf::1 ff02::fb".split(" "))
            if (covering(routes, address) != 0) throw new AssertionError(address);
    }

    private static long covering(List<String> routes, String address) throws Exception {
        byte[] target = java.net.InetAddress.getByName(address).getAddress();
        long count = 0;
        for (String route : routes) {
            String[] parts = route.split("/");
            byte[] base = java.net.InetAddress.getByName(parts[0]).getAddress();
            int rest = base.length * 8 - Integer.parseInt(parts[1]);
            if (base.length == target.length && new java.math.BigInteger(1, base).shiftRight(rest).equals(new java.math.BigInteger(1, target).shiftRight(rest))) count++;
        }
        return count;
    }

    public static void main(String[] args) throws Exception {
        validation();
        routes();
        consent();
        openMode();
        onlyApps();
        passing();
        startFailures();
        System.out.println("VPN app selection and one-use consent OK");
    }
}
