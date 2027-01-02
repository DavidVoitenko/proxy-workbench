# Local gateway client examples

Minimal examples that send one HTTPS request through the local Proxy Workbench gateway at `http://127.0.0.1:8899`.

Environment variables:

- `PROXY_WORKBENCH_GATEWAY` (optional, default `http://127.0.0.1:8899`)
- `PROXY_WORKBENCH_GATEWAY_TOKEN` (optional, set only if your gateway requires a password)

| File | Runtime | Third-party packages | Run |
| --- | --- | --- | --- |
| `GatewayClient.java` | JDK 11+ | None | `java GatewayClient.java` |
| `GatewayClient.cs` | .NET 8+ | None | Replace `Program.cs` in a console project and `dotnet run` |
| `gateway_client.php` | PHP 8+ with `ext-curl` | None | `php gateway_client.php` |
| `puppeteer.mjs` | Node 18+ | `puppeteer` | `node puppeteer.mjs` |
