import puppeteer from 'puppeteer';

const gateway = process.env.PROXY_WORKBENCH_GATEWAY || 'http://127.0.0.1:8899';
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN || '';

const browser = await puppeteer.launch({
  headless: true,
  args: [`--proxy-server=${gateway}`],
});

try {
  const page = await browser.newPage();
  if (token) {
    await page.authenticate({ username: 'user', password: token });
  }
  const response = await page.goto('https://example.com/', { timeout: 15000 });
  console.log(`HTTP ${response ? response.status() : 'none'}`);
} finally {
  await browser.close();
}
