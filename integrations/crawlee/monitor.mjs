/** HTTPS health checks on an owned service via a private Workbench port. */
import http from 'node:http';
import { createHash } from 'node:crypto';
import https from 'node:https';
import net from 'node:net';
import {
    ApifyLogAdapter, BasicCrawler, LogLevel, MemoryStorageBackend, ProxyConfiguration, log,
} from '@crawlee/basic';

function localJson(port, path, token, payload) {
    return new Promise((resolve, reject) => {
        const failed = () => reject(new Error(token ? 'Desktop API unavailable' : 'Private gateway unavailable'));
        const options = {
            hostname: '127.0.0.1', port, path, agent: false, signal: AbortSignal.timeout(token ? 3000 : 2000),
        };
        function receive(response) {
            if (response.statusCode !== 200) {
                response.destroy();
                return failed();
            }
            const chunks = [];
            let size = 0;
            response.on('error', failed);
            response.on('data', (chunk) => {
                size += chunk.length;
                if (size > 256 * 1024) {
                    response.destroy();
                    return failed();
                }
                chunks.push(chunk);
            });
            response.on('end', () => {
                try {
                    const data = JSON.parse(Buffer.concat(chunks).toString('utf8'));
                    if (data && typeof data === 'object' && !Array.isArray(data)) return resolve(data);
                } catch { /* No upstream content in errors. */ }
                failed();
            });
        }
        if (!token) {
            http.get(options, receive).on('error', failed);
            return;
        }
        const body = JSON.stringify(payload);
        const credential = path === '/api/fetch' ? 'X-Workbench-Fetch-Token' : 'X-Workbench-Token';
        const headers = {
            'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body),
        };
        const request = http.request({ ...options, method: 'POST', headers }, receive);
        // NODE_DEBUG=net can print the connection options, including initial headers.
        request.setHeader(credential, token);
        request.on('error', failed);
        request.end(body);
    });
}

/** Report one saved owner delivery on explicit refusal or an exact body match. */
export async function reportRefusal({ apiPort, fetchToken, delivery, refused, body, denialSha256, ...extra }) {
    if (Object.keys(extra).length || !Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535 ||
        typeof fetchToken !== 'string' || !/^pwb_fetch_[a-f0-9]{64}$/.test(fetchToken)) {
        throw new Error('Specify the Desktop API port and scoped fetch token');
    }
    const isKey = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
    const fields = delivery && typeof delivery === 'object' ? Object.keys(delivery) : [];
    const { receipt, client_session, delivery_id } = delivery ?? {};
    let payload;
    if (fields.length === 1 && fields.includes('receipt') && isKey(receipt)) {
        payload = { receipt };
    } else if (fields.length === 2 && fields.includes('client_session') && fields.includes('delivery_id') &&
               isKey(client_session) &&
               typeof delivery_id === 'string' && /^[a-f0-9]{32}$/.test(delivery_id)) {
        payload = { client_session, delivery_id };
    } else {
        throw new Error('Specify one saved delivery or receipt');
    }

    if (refused === undefined && body instanceof Uint8Array && body.length > 0 && isKey(denialSha256)) {
        refused = createHash('sha256').update(body).digest('hex') === denialSha256;
    } else if (typeof refused !== 'boolean' || body !== undefined || denialSha256 !== undefined) {
        throw new Error('Provide a refusal decision or response bytes and a known denial digest');
    }
    if (!refused) return null;
    const reply = await localJson(apiPort, '/api/fetch', fetchToken, {
        ...payload, feedback: 'refused', pause_upstream: true,
    });
    if (Object.keys(reply).length !== 3 || reply.paused !== true || reply.scope !== 'endpoint_service' ||
        !Number.isSafeInteger(reply.retry_after) || reply.retry_after <= 0) {
        throw new Error('Desktop did not confirm a pause');
    }
    return reply;
}

async function head(target, gateway) {
    const agent = new https.Agent({ proxyEnv: { HTTPS_PROXY: gateway, NO_PROXY: '' } });
    try {
        return await new Promise((resolve, reject) => {
            const req = https.request(target, {
                agent, method: 'HEAD', rejectUnauthorized: true, signal: AbortSignal.timeout(5000),
                // The proxy is a literal loopback IP. No origin DNS lookup is needed here.
                lookup(_name, _options, done) { done(new Error('Direct route refused')); },
            }, (response) => {
                response.resume();
                resolve(response.statusCode);
            });
            req.on('error', () => reject(new Error('Health check unavailable')));
            req.end();
        });
    } finally {
        agent.destroy();
    }
}

function validate(ownerHost) {
    const [major, minor] = process.versions.node.split('.').map(Number);
    if (major < 24 || (major === 24 && minor < 5)) throw new Error('Node 24.5 or newer required');
    if (typeof ownerHost !== 'string' || ownerHost.length > 253 ||
        !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(ownerHost)) {
        throw new Error('Specify your test service DNS name');
    }
    if (process.env.PROXY_WORKBENCH_GATEWAY_TOKEN) throw new Error('Use a passwordless private gateway');
}

function validateSession(ownerHost, maxChecks, use) {
    validate(ownerHost);
    if (!Number.isInteger(maxChecks) || maxChecks < 1 || maxChecks > 50 || typeof use !== 'function') {
        throw new Error('Specify 1 to 50 checks and a session callback');
    }
}

function desktopRoute({ apiPort, apiToken, accessId }, ownerHost) {
    if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535 ||
        typeof apiToken !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(apiToken) ||
        typeof accessId !== 'string' || !/^acc_[0-9a-f]{24}$/.test(accessId)) {
        throw new Error('Specify the Desktop API session and personal access ID');
    }

    async function approvedRoute() {
        const profile = await localJson(apiPort, '/api/developer-export', apiToken, {
            tool: 'browser-use', gateway: 'personal',
        });
        const { port, approved } = profile;
        if (profile.tool !== 'browser-use' || profile.gateway !== 'personal' ||
            !Array.isArray(approved) || approved.length !== 1 || approved[0] !== ownerHost ||
            !Number.isInteger(port) || port < 1 || port > 65535 || port === apiPort) {
            throw new Error('Personal route unavailable');
        }
        const { listener } = await localJson(apiPort, '/api/personal/listener-status', apiToken, {});
        if (listener?.id !== accessId || listener.url !== `http://127.0.0.1:${port}` ||
            listener.device_metered !== true || ![undefined, false].includes(listener.device_revoked)) {
            throw new Error('Personal route unavailable');
        }
        const limits = {};
        for (const key of ['device_budget', 'budget', 'provider_budget', 'account_budget']) {
            if (!Object.hasOwn(listener, key)) continue;
            const budget = listener[key];
            if (budget?.exhausted !== false || !Number.isSafeInteger(budget.remaining_bytes) ||
                !Number.isSafeInteger(budget.limit_bytes) || budget.remaining_bytes <= 0 ||
                budget.remaining_bytes > budget.limit_bytes) {
                throw new Error('Personal route unavailable');
            }
            limits[key] = budget.limit_bytes;
        }
        return { port, limits };
    }

    return approvedRoute;
}

async function pinnedSession(approvedRoute, initial, ownerHost, maxChecks, use) {
    async function verify() {
        const current = await approvedRoute();
        if (current.port !== initial.port || JSON.stringify(current.limits) !== JSON.stringify(initial.limits)) {
            throw new Error('Gateway changed');
        }
    }

    return run(initial.port, ownerHost, maxChecks, use, verify);
}

export async function withDesktopSession(options, use) {
    const { ownerHost, maxChecks } = options;
    validateSession(ownerHost, maxChecks, use);
    const route = desktopRoute(options, ownerHost);
    return pinnedSession(route, await route(), ownerHost, maxChecks, use);
}

function listening(port) {
    // No HTTP request, credentials or target name. Only a refused TCP connect can skip a tier.
    return new Promise((resolve, reject) => {
        const probe = net.createConnection({ host: '127.0.0.1', port, signal: AbortSignal.timeout(2000) });
        probe.once('connect', () => {
            probe.destroy();
            resolve(true);
        });
        probe.once('error', error => {
            probe.destroy();
            if (error.code === 'ECONNREFUSED') resolve(false);
            else reject(new Error('Private gateway unavailable'));
        });
    });
}

async function approvedTier({ tiers, ownerHost, maxChecks, paidLimitBytes }, use) {
    validateSession(ownerHost, maxChecks, use);
    let labels;
    if (Array.isArray(tiers)) {
        if (tiers.length < 1 || tiers.length > 3) throw new Error('Specify 1 to 3 approved Desktop tiers');
        labels = Array.from({ length: tiers.length }, (_, i) => i + 1);
    } else {
        if (!tiers || ![Object.prototype, null].includes(Object.getPrototypeOf(tiers))) {
            throw new Error('Invalid Desktop tier');
        }
        labels = ['free', 'owned', 'paid'].filter(label => Object.hasOwn(tiers, label));
        if (!labels.length || labels.length !== Reflect.ownKeys(tiers).length) throw new Error('Invalid Desktop tier');
        tiers = labels.map(label => tiers[label]);
    }
    if (labels.includes('paid')) {
        if (!Number.isSafeInteger(paidLimitBytes) || paidLimitBytes < 1) {
            throw new Error('Specify the maximum approved paid device allowance in bytes');
        }
    } else if (paidLimitBytes !== undefined) {
        throw new Error('The paid limit requires a named paid tier');
    }
    const ports = new Set();
    const routes = Array.from(tiers, tier => {
        if (!tier || Object.keys(tier).length !== 4 ||
            !['apiPort', 'apiToken', 'accessId', 'port'].every(key => Object.hasOwn(tier, key))) {
            throw new Error('Invalid Desktop tier');
        }
        const { apiPort, apiToken, accessId, port } = tier;
        const route = desktopRoute({ apiPort, apiToken, accessId }, ownerHost);
        if (!Number.isInteger(port) || port < 1 || port > 65535 ||
            port === apiPort || ports.has(port) || ports.has(apiPort)) {
            throw new Error('Specify distinct Desktop and listener ports');
        }
        ports.add(port);
        ports.add(apiPort);
        return { port, route };
    });
    for (const [index, { port, route }] of routes.entries()) {
        const initial = await route();
        if (initial.port !== port) throw new Error('Gateway changed');
        if (labels[index] === 'paid' && (!Object.hasOwn(initial.limits, 'device_budget') ||
                initial.limits.device_budget > paidLimitBytes)) {
            throw new Error('Paid device allowance unavailable or above the approved limit');
        }
        if (!await listening(port)) continue;
        return {route, initial, label: labels[index]};
    }
    throw new Error('No approved listener available');
}

export async function withTieredDesktopSession({ tiers, ownerHost, maxChecks, paidLimitBytes }, use) {
    const {route, initial, label} = await approvedTier({tiers, ownerHost, maxChecks, paidLimitBytes}, use);
    return pinnedSession(route, initial, ownerHost, maxChecks, check => use(check, label));
}

export async function withDesktopProxyConfiguration({tiers, ownerHost, maxRoutes, paidLimitBytes}, use) {
    const {route, initial, label} = await approvedTier(
        {tiers, ownerHost, maxChecks: maxRoutes, paidLimitBytes}, use);
    const gateway = `http://127.0.0.1:${initial.port}`;
    let active = true;
    let busy = false;
    let remaining = maxRoutes;
    async function verify() {
        const current = await route();
        if (!active || current.port !== initial.port || JSON.stringify(current.limits) !== JSON.stringify(initial.limits)) {
            throw new Error('Gateway changed');
        }
    }
    class Configuration extends ProxyConfiguration {
        async newProxyInfo(previous) {
            // Crawlee can otherwise reuse cached proxy information without calling newUrlFunction.
            if (previous != null && previous.url !== gateway && previous.url !== gateway + '/') {
                active = false;
                throw new Error('Gateway changed');
            }
            return super.newProxyInfo();
        }
    }
    const configuration = new Configuration({newUrlFunction: async () => {
        if (!active || busy || !remaining) throw new Error('Session closed or busy');
        busy = true;
        try {
            await verify();
            const status = await localJson(initial.port, '/status');
            if (status.available !== 1) throw new Error('Private gateway unavailable');
            await verify();
            if (!active) throw new Error('Session ended');
            remaining--;
            return gateway;
        } catch (error) {
            active = false;
            throw error;
        } finally {
            busy = false;
        }
    }});
    try {
        return await use(configuration, label);
    } finally {
        active = false;
    }
}

export async function monitorFromDesktop(options) {
    return withDesktopSession({ ...options, maxChecks: 1 }, check => check());
}

export async function monitor({ port, ownerHost }) {
    validate(ownerHost);
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Specify a private gateway port');
    return run(port, ownerHost, 1, check => check());
}

async function run(port, ownerHost, maxChecks, use, verify) {
    const gateway = `http://127.0.0.1:${port}`;
    const target = `https://${ownerHost}/health`;
    const route = new ProxyConfiguration({ proxyUrls: [gateway] });
    let pool, pinned, status;
    let closed = false, busy = false, attempted = false, count = 0;
    try {
        if (verify) {
            const { SessionPool } = await import('@crawlee/basic');
            pool = new SessionPool({ maxPoolSize: 1, persistenceOptions: { enable: false } });
            pinned = await pool.newSession({ proxyInfo: await route.newProxyInfo() });
        }
        const crawler = new BasicCrawler({
            logger: new ApifyLogAdapter(log.child({ level: LogLevel.OFF })),
            storageBackend: new MemoryStorageBackend(),
            ...(pool ? { sessionPool: pool } : { proxyConfiguration: route }),
            maxConcurrency: 1, maxRequestRetries: 0, maxRequestsPerCrawl: 1, retryOnBlocked: false,
            async requestHandler({ request, proxyInfo, session }) {
                if (closed || attempted || request.url !== target) throw new Error('Unexpected request');
                attempted = true;
                if (verify && pinned !== session) throw new Error('Session changed');
                const selected = proxyInfo?.url;
                if (selected !== gateway && selected !== gateway + '/') throw new Error('Gateway changed');
                validate(ownerHost);
                const ready = await localJson(port, '/status');
                if (ready.available !== 1) throw new Error('Private gateway unavailable');
                if (verify) await verify();
                if (closed) throw new Error('Session closed');
                status = await head(target, gateway);
            },
        });

        return await use(async function check() {
            if (closed || busy) throw new Error('Session closed or busy');
            busy = true;
            attempted = false;
            status = undefined;
            count++;
            let reusable = false;
            try {
                if (verify && count > 1) await verify();
                const request = pinned ? {
                    url: target, method: 'HEAD', sessionId: pinned.id, uniqueKey: `health-${count}`, noRetry: true,
                } : target;
                await crawler.run([request]);
                if (!Number.isInteger(status)) throw new Error('Health check unavailable');
                reusable = count < maxChecks && status >= 200 && status < 300;
                return status;
            } finally {
                busy = false;
                if (!reusable) closed = true;
            }
        });
    } finally {
        closed = true;
        await pool?.teardown();
    }
}
