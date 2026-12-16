/** One HTTPS health check on an owned service via a private Workbench port. */
import http from 'node:http';
import https from 'node:https';
import {
    ApifyLogAdapter, BasicCrawler, LogLevel, MemoryStorageBackend, ProxyConfiguration, log,
} from '@crawlee/basic';

function ready(port) {
    return new Promise((resolve, reject) => {
        const failed = () => reject(new Error('Private gateway unavailable'));
        const request = http.get({
            hostname: '127.0.0.1', port, path: '/status', agent: false, signal: AbortSignal.timeout(2000),
        }, (response) => {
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
                    const status = JSON.parse(Buffer.concat(chunks).toString('utf8'));
                    if (status.available === 1) return resolve();
                } catch { /* No upstream content in errors. */ }
                failed();
            });
        });
        request.on('error', failed);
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

export async function monitor({ port, ownerHost }) {
    const [major, minor] = process.versions.node.split('.').map(Number);
    if (major < 24 || (major === 24 && minor < 5)) throw new Error('Node 24.5 or newer required');
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Specify a private gateway port');
    if (typeof ownerHost !== 'string' || ownerHost.length > 253 ||
        !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(ownerHost)) {
        throw new Error('Specify your test service DNS name');
    }
    if (process.env.PROXY_WORKBENCH_GATEWAY_TOKEN) throw new Error('Use a passwordless private gateway');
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
            await ready(port);
            status = await head(target, gateway);
        },
    });
    await crawler.run([target]);
    if (!Number.isInteger(status)) throw new Error('Health check unavailable');
    return status;
}
