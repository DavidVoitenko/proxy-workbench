/** Crawlee sessions restricted to explicitly selected Desktop listeners. */
import { withTieredDesktopSession } from './monitor.mjs';

export { withTieredDesktopSession };
export { reportRefusal, withDesktopProxyConfiguration } from './monitor.mjs';

export async function withDesktopSession({ apiPort, apiToken, accessId, port, ownerHost, maxChecks }, use) {
    if (typeof use !== 'function') throw new Error('Specify a session callback');
    const tiers = [{ apiPort, apiToken, accessId, port }];
    return withTieredDesktopSession({ tiers, ownerHost, maxChecks }, check => use(check));
}

export async function monitorFromDesktop(options) {
    return withDesktopSession({ ...options, maxChecks: 1 }, check => check());
}
