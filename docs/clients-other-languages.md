# Connect other languages to the local gateway

Copy-paste examples for calling the Proxy Workbench local gateway (`127.0.0.1:8899`) from languages other than Python. See [Python clients](clients.md) for Python helpers and [Rotating proxy gateway](guide.md#-rotating-proxy-gateway) for gateway setup.

## Node.js

Requires **Node.js 18 or later** (built-in `fetch` and `AbortSignal.timeout`) and [`undici`](https://undici.nodejs.org/):

```sh
npm install undici
```

Set `PROXY_WORKBENCH_GATEWAY_TOKEN` in your shell if the gateway requires a password. Never hard-code the token in source files or logs.

```js
import { ProxyAgent } from "undici";

const port = process.env.PROXY_WORKBENCH_GATEWAY_PORT || "8899";
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN;

// Any username works when authenticating with the gateway token.
const proxyUrl = token
  ? `http://user:${encodeURIComponent(token)}@127.0.0.1:${port}`
  : `http://127.0.0.1:${port}`;

const dispatcher = new ProxyAgent(proxyUrl);

try {
  const response = await fetch("https://example.org/", {
    dispatcher,
    signal: AbortSignal.timeout(15_000),
  });
  console.log(response.status, response.statusText);
} finally {
  await dispatcher.close();
}
```

### Expected output

```text
200 OK
```

### If it fails

- **Connection refused (`ECONNREFUSED`)**: Start the gateway (`./run.sh gateway`, or **Gateway** in the desktop app) and confirm it is listening on `127.0.0.1:8899` (or your `PROXY_WORKBENCH_GATEWAY_PORT`).
- **407 Proxy Authentication Required**: Check that `PROXY_WORKBENCH_GATEWAY_TOKEN` matches the current gateway password. The GUI generates a new password on each run unless you supply one via the environment variable before launching.
- **Timeout (`TimeoutError`)**: Verify the gateway pool is non-empty (`GET http://127.0.0.1:8899/status`) and that an active upstream proxy can reach the target site.
