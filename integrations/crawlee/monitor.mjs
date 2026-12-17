/** One HTTPS health check on an owned service via a private Workbench port. */
import http from 'node:http';
import https from 'node:https';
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
        const headers = {
            'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body), 'X-Workbench-Token': token,
        };
        const request = http.request({ ...options, method: 'POST', headers }, receive);
        request.on('error', failed);
        request.end(body);
    });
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

export async function monitorFromDesktop({ apiPort, apiToken, accessId, ownerHost }) {
    validate(ownerHost);
    if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535 ||
        typeof apiToken !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(apiToken) ||
        typeof accessId !== 'string' || !/^acc_[0-9a-f]{24}$/.test(accessId)) {
        throw new Error('Specify the Desktop API session and personal access ID');
    }

    async function approvedPort() {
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
        return port;
    }

    return run(await approvedPort(), ownerHost, approvedPort);
}

export async function monitor({ port, ownerHost }) {
    validate(ownerHost);
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Specify a private gateway port');
    return run(port, ownerHost);
}

async function run(port, ownerHost, approvedPort) {
    const gateway = `http://127.0.0.1:${port}`;
    const target = `https://${ownerHost}/health`;
    const route = new ProxyConfiguration({ proxyUrls: [gateway] });
    let attempted = false;
    let status;
    const crawler = new BasicCrawler({
        logger: new ApifyLogAdapter(log.child({ level: LogLevel.OFF })),
        storageBackend: new MemoryStorageBackend(), proxyConfiguration: route,
        maxConcurrency: 1, maxRequestRetries: 0, maxRequestsPerCrawl: 1, retryOnBlocked: false,
        async requestHandler({ request, proxyInfo }) {
            if (attempted || request.url !== target) throw new Error('Unexpected request');
            attempted = true;
            const selected = proxyInfo?.url;
            if (selected !== gateway && selected !== gateway + '/') throw new Error('Gateway changed');
            const ready = await localJson(port, '/status');
            if (ready.available !== 1) throw new Error('Private gateway unavailable');
            if (approvedPort && await approvedPort() !== port) throw new Error('Gateway changed');
            status = await head(target, gateway);
        },
    });
    await crawler.run([target]);
    if (!Number.isInteger(status)) throw new Error('Health check unavailable');
    return status;
}
