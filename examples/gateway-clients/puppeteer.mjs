import puppeteer from 'puppeteer';

const gateway = new URL(process.env.PROXY_WORKBENCH_GATEWAY || 'http://127.0.0.1:8899');
if (gateway.protocol !== 'http:' || gateway.username || gateway.password) {
  throw new Error('Use an HTTP gateway address without credentials.');
}
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN || '';
const target = new URL(process.env.PROXY_WORKBENCH_TEST_URL || 'https://example.com/');
if (!['http:', 'https:'].includes(target.protocol)) {
  throw new Error('Expected an HTTP or HTTPS test URL');
}

const browser = await puppeteer.launch({
  headless: true,
  args: [`--proxy-server=${gateway.origin}`, '--proxy-bypass-list=<-loopback>'],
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
          ? { response: 'ProvideCredentials', username: 'workbench', password: token }
          : { response: 'CancelAuth' },
      }).catch(() => {});
    });
    await session.send('Fetch.enable', { handleAuthRequests: true });
  }
  const response = await page.goto(target.href, { timeout: 15000 });
  console.log(`HTTP ${response ? response.status() : 'none'}`);
  if (!response || response.status() >= 400) process.exitCode = 1;
} finally {
  await browser.close();
}
