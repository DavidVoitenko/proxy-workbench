# Local gateway client examples

Minimal examples that send one HTTPS request through the local Proxy Workbench gateway at `http://127.0.0.1:8899`.

Environment variables:

- `PROXY_WORKBENCH_GATEWAY` sets the HTTP gateway address without credentials. It defaults to `http://127.0.0.1:8899`.
- `PROXY_WORKBENCH_GATEWAY_TOKEN` supplies the password when required. All four clients use the proxy username `workbench`, which a password-protected personal port requires.
- `PROXY_WORKBENCH_TEST_URL` selects an HTTP or HTTPS destination. It defaults to `https://example.com/`. For a local test you can point it at a loopback HTTP server.

OpenJDK normally disables Basic authentication for HTTPS proxy tunnels. The Java example clears `jdk.http.auth.tunneling.disabledSchemes` at startup for this JVM. Its authenticator answers only challenges from the configured proxy host and port. Use a trusted local gateway because Basic sends a reversible password over the connection to the proxy. HTTPS certificate verification stays enabled.

| File | Runtime | Third-party packages | Run |
| --- | --- | --- | --- |
| `GatewayClient.java` | JDK 11+ | None | `java GatewayClient.java` |
| `GatewayClient.cs` | .NET 6+ | None | Place in a console project and `dotnet run` |
| `gateway_client.php` | PHP 8+ with `ext-curl` | None | `php gateway_client.php` |
| `puppeteer.mjs` | Node 18+ | `puppeteer` | `node puppeteer.mjs` |
