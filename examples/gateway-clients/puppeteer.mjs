import puppeteer from 'puppeteer';

const gateway = new URL(process.env.PROXY_WORKBENCH_GATEWAY || 'http://127.0.0.1:8899');
if (gateway.protocol !== 'http:' || gateway.username || gateway.password) {
  throw new Error('Use an HTTP gateway address without credentials.');
}
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN || '';

const browser = await puppeteer.launch({
  headless: true,
  args: [`--proxy-server=${gateway.origin}`],
});

try {
  const page = await browser.newPage();
  if (token) {
    // page.authenticate also answers website challenges.
    const session = await page.createCDPSession();
    const tried = new Set();
    session.on('Fetch.requestPaused', ({ requestId }) =>
      session.send('Fetch.continueRequest', { requestId }).catch(() => {}));
    session.on('Fetch.authRequired', ({ requestId, authChallenge }) => {
      const allowed = authChallenge.source === 'Proxy' && authChallenge.origin === gateway.origin &&
        !tried.has(requestId) && tried.size < 256;
      if (allowed) tried.add(requestId);
      return session.send('Fetch.continueWithAuth', {
        requestId,
        authChallengeResponse: allowed
          ? { response: 'ProvideCredentials', username: 'user', password: token }
          : { response: 'CancelAuth' },
      }).catch(() => {});
    });
    await session.send('Fetch.enable', { handleAuthRequests: true });
  }
  const response = await page.goto('https://example.com/', { timeout: 15000 });
  console.log(`HTTP ${response ? response.status() : 'none'}`);
} finally {
  await browser.close();
}
