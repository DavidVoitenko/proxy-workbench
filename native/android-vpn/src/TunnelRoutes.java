// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.math.BigInteger;
import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.Arrays;

/**
 * Everything except the devices of the same network, such as a TV or a printer. Android sends to them past
 * the VPN, one packet at a time, so a socket that has spoken to one of them still uses the VPN for the rest.
 * Written out as routes, because Builder.excludeRoute() needs Android 13.
 */
final class TunnelRoutes {
    interface Route { void add(String address, int bits); }

    /** The same list as `private` in engine/policy.go. NAT64 and 6to4 are not here: they lead to the internet. */
    private static final String[] NEAR = {"10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
        "192.168.0.0/16", "224.0.0.0/4", "255.255.255.255/32", "fc00::/7", "fe80::/10", "ff00::/8"};

    private TunnelRoutes() { }

    static void add(Route route) {
        for (int size : new int[]{4, 16}) cover(new byte[size], 0, route);
    }

    /** Halves a block until each part is near as a whole or not at all. */
    private static void cover(byte[] block, int bits, Route route) {
        boolean mixed = false;
        for (String near : NEAR) {
            String[] parts = near.split("/");
            byte[] base = bytes(parts[0]);
            int length = Integer.parseInt(parts[1]);
            if (base.length != block.length || !same(base, block, Math.min(length, bits))) continue;
            if (length <= bits) return;
            mixed = true;
        }
        if (!mixed) {
            route.add(text(block), bits);
            return;
        }
        cover(block, bits + 1, route);
        byte[] upper = block.clone();
        upper[bits / 8] |= (byte) (0x80 >> bits % 8);
        cover(upper, bits + 1, route);
    }

    /** Addresses that no server in the internet has: the list above, this phone itself and what the core uses inside. */
    private static final String[] NOWHERE = {"0.0.0.0/8", "192.0.0.0/24", "198.18.0.0/15", "240.0.0.0/4", "::/127"};

    /** Whether a literal address stays inside this phone or its network. */
    static boolean near(String literal) {
        byte[] address = bytes(literal); // an IPv4 address inside IPv6 comes out as IPv4
        for (String[] list : new String[][]{NEAR, NOWHERE}) for (String near : list) {
            String[] parts = near.split("/");
            byte[] base = bytes(parts[0]);
            if (base.length == address.length && same(base, address, Integer.parseInt(parts[1]))) return true;
        }
        return false;
    }

    private static boolean same(byte[] one, byte[] other, int bits) {
        int rest = one.length * 8 - bits;
        return new BigInteger(1, one).shiftRight(rest).equals(new BigInteger(1, other).shiftRight(rest));
    }

    // Literal addresses only, so neither call asks a resolver.
    private static byte[] bytes(String address) {
        try { return InetAddress.getByName(address).getAddress(); }
        catch (UnknownHostException impossible) { throw new AssertionError(address); }
    }

    private static String text(byte[] address) {
        try { return InetAddress.getByAddress(address).getHostAddress(); }
        catch (UnknownHostException impossible) { throw new AssertionError(Arrays.toString(address)); }
    }
}
