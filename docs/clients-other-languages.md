# Clients in other languages

Examples for using the local gateway from other languages and libraries. For the Python and Node.js clients, see [Clients](clients.md).

## aiohttp (async Python)

Install aiohttp, then set the gateway token in your environment — never paste a real token into code:

```sh
pip install aiohttp
export PROXY_WORKBENCH_GATEWAY_TOKEN=...
```

One `ClientSession` reused for several requests, with an explicit timeout:

```python
import asyncio
import os

import aiohttp


async def main() -> None:
    token = os.environ["PROXY_WORKBENCH_GATEWAY_TOKEN"]
    timeout = aiohttp.ClientTimeout(total=30)
    proxy_auth = aiohttp.BasicAuth("gateway", token)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for i in range(5):
            async with session.get(
                "http://example.com/", proxy="http://127.0.0.1:8899", proxy_auth=proxy_auth,
            ) as response:
                print(i, response.status)
                await response.read()


asyncio.run(main())
```

Expected output: five lines, `0 200` through `4 200`.

If it fails, check that the gateway is running on port 8899, that `PROXY_WORKBENCH_GATEWAY_TOKEN` is set in the same shell, and that the request goes to the gateway address (not directly to the target site).
