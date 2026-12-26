// Playwright (Node.js ESM) through the local Proxy Workbench address.
// Set PROXY_WORKBENCH_GATEWAY_PORT (default 8899) and optionally
// PROXY_WORKBENCH_GATEWAY_TOKEN for a password-protected gateway.
import { chromium } from "playwright";

const port = process.env.PROXY_WORKBENCH_GATEWAY_PORT || "8899";
const proxy = { server: `http://127.0.0.1:${port}` };
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN || "";
if (token) {
  proxy.username = "workbench";
  proxy.password = token;
}

const browser = await chromium.launch({ proxy });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(15000);
  await page.goto("https://example.com/");
  console.log(await page.title());
} finally {
  await browser.close();
}
