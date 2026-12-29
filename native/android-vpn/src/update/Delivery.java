// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

/**
 * Who brings new versions of this app. The packages of the project bring them themselves, see AutoUpdate. A store that builds
 * the app from this source, such as F-Droid, also updates it: `release/release.py store` writes this file with true and takes
 * the permissions to install out of the manifest. Then nothing here looks for a version, downloads one or offers a file to
 * Android, and the pages that do so are not there.
 */
public final class Delivery {
    public static final boolean STORE = false;

    private Delivery() { }
}
