# Connect other languages to the local gateway

Copy-paste examples for the Proxy Workbench local gateway (`127.0.0.1:8899`) from other languages and libraries. See [Python clients](clients.md) for the ready-made Python helpers and [Rotating proxy gateway](../program/guide.md#-rotating-proxy-gateway) for gateway setup.

If the gateway asks for a password, set `PROXY_WORKBENCH_GATEWAY_TOKEN` in the same shell. Never put the token in source files or logs. Use the user name `workbench`: the shared gateway accepts any name, a personal port accepts only this one.

## Python: aiohttp

```sh
pip install aiohttp
```

One `ClientSession` serves all requests, with an explicit timeout:

```python
import asyncio
import os
from urllib.parse import quote

import aiohttp

PORT = os.environ.get("PROXY_WORKBENCH_GATEWAY_PORT", "8899")
TOKEN = os.environ.get("PROXY_WORKBENCH_GATEWAY_TOKEN")
LOGIN = f"workbench:{quote(TOKEN, safe='')}@" if TOKEN else ""
PROXY = f"http://{LOGIN}127.0.0.1:{PORT}"


async def main() -> None:
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for number in range(5):
            async with session.get("https://example.org/", proxy=PROXY) as response:
                await response.read()
                print(number, response.status)


asyncio.run(main())
```

Expected output: five lines, `0 200` through `4 200`.

## Node.js

Requires **Node.js 18.17 or later** and version 6 of [`undici`](https://undici.nodejs.org/). Newer major versions of `undici` need a newer Node.js.

```sh
npm install undici@6
```

Save the example as `gateway.mjs`. The `.mjs` extension turns on `import` and top-level `await`.

```js
import { fetch, ProxyAgent } from "undici";

const port = process.env.PROXY_WORKBENCH_GATEWAY_PORT || "8899";
const token = process.env.PROXY_WORKBENCH_GATEWAY_TOKEN;
const login = token ? `workbench:${encodeURIComponent(token)}@` : "";

const dispatcher = new ProxyAgent(`http://${login}127.0.0.1:${port}`);

try {
  const response = await fetch("https://example.org/", {
    dispatcher,
    signal: AbortSignal.timeout(15_000),
  });
  await response.arrayBuffer();
  console.log(response.status, response.statusText);
} finally {
  await dispatcher.close();
}
```

Expected output: `200 OK`.

## Go

Uses only the Go standard library (`net/http`, `net/url`, `os`, `time`). Save as `main.go` and run `go run main.go`.

```go
package main

import (
	"fmt"
	"net/http"
	"net/url"
	"os"
	"time"
)

func main() {
	port := os.Getenv("PROXY_WORKBENCH_GATEWAY_PORT")
	if port == "" {
		port = "8899"
	}

	proxyURL := &url.URL{
		Scheme: "http",
		Host:   "127.0.0.1:" + port,
	}
	if token := os.Getenv("PROXY_WORKBENCH_GATEWAY_TOKEN"); token != "" {
		proxyURL.User = url.UserPassword("workbench", token)
	}

	client := &http.Client{
		Timeout: 15 * time.Second,
		Transport: &http.Transport{
			Proxy: http.ProxyURL(proxyURL),
		},
	}

	resp, err := client.Get("https://example.org/")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer resp.Body.Close()

	fmt.Println(resp.Status)
}
```

Expected output: `200 OK`.

## Ruby

Uses only the standard library (`net/http`). Save as `gateway.rb` and run `ruby gateway.rb`:

```ruby
require "net/http"
require "uri"

uri = URI("https://example.org/")
port = Integer(ENV.fetch("PROXY_WORKBENCH_GATEWAY_PORT", "8899"))
token = ENV["PROXY_WORKBENCH_GATEWAY_TOKEN"]

http = Net::HTTP.new(uri.host, uri.port, "127.0.0.1", port, token ? "workbench" : nil, token)
http.use_ssl = true
http.open_timeout = 10
http.read_timeout = 15

response = http.request(Net::HTTP::Get.new(uri))
puts "#{response.code} #{response.message}"
```

Expected output: `200 OK`.

If it fails, check that the gateway is started (`./run.sh gateway`, or **Gateway** in the desktop app), that the port matches the one the gateway listens on, and that `PROXY_WORKBENCH_GATEWAY_TOKEN` matches the gateway password. See [If it fails](#if-it-fails) below.

## PowerShell

Works in Windows PowerShell 5.1 and PowerShell 7+. Syntax checked in **Windows PowerShell 5.1**; on Windows PowerShell 5.1, `-UseBasicParsing` avoids requiring the Internet Explorer HTML parser (in PowerShell 7+, `-UseBasicParsing` is obsolete and not needed).

```powershell
$port = if ($env:PROXY_WORKBENCH_GATEWAY_PORT) { $env:PROXY_WORKBENCH_GATEWAY_PORT } else { "8899" }
$params = @{
    Uri        = "https://example.org/"
    Proxy      = "http://127.0.0.1:$port"
    TimeoutSec = 15
}

if ($PSVersionTable.PSVersion.Major -lt 6) {
    $params.UseBasicParsing = $true
}

if ($env:PROXY_WORKBENCH_GATEWAY_TOKEN) {
    $secure = ConvertTo-SecureString $env:PROXY_WORKBENCH_GATEWAY_TOKEN -AsPlainText -Force
    $params.ProxyCredential = New-Object System.Management.Automation.PSCredential("workbench", $secure)
}

$response = Invoke-WebRequest @params
"$($response.StatusCode) $($response.StatusDescription)"
```

Expected output: `200 OK`.

## Dart

Dart's built-in `dart:io` library includes `HttpClient`, so no external packages are needed. Use `findProxy` to route requests through `127.0.0.1:8899` and `addProxyCredentials` to authenticate with the username `workbench` and the password from `PROXY_WORKBENCH_GATEWAY_TOKEN`.

```dart
import 'dart:convert';
import 'dart:io';

Future<void> main() async {
  final token = Platform.environment['PROXY_WORKBENCH_GATEWAY_TOKEN'];
  if (token == null || token.isEmpty) {
    stderr.writeln('Set PROXY_WORKBENCH_GATEWAY_TOKEN first.');
    exitCode = 1;
    return;
  }

  final client = HttpClient()
    ..connectionTimeout = const Duration(seconds: 15)
    ..findProxy = ((_) => 'PROXY 127.0.0.1:8899')
    ..addProxyCredentials(
      '127.0.0.1',
      8899,
      'proxy-workbench',
      HttpClientBasicCredentials('workbench', token),
    );

  try {
    final request = await client
        .getUrl(Uri.parse('https://example.org/'))
        .timeout(const Duration(seconds: 15));
    final response = await request.close().timeout(const Duration(seconds: 15));
    final body = await response.transform(utf8.decoder).join();

    stdout.writeln('Status: ${response.statusCode}');
    stdout.writeln(body.substring(0, body.length.clamp(0, 200)));
  } finally {
    client.close();
  }
}
```

## Rust

Add `reqwest` with the `blocking` feature to `Cargo.toml`:

```toml
[dependencies]
reqwest = { version = "0.12", features = ["blocking"] }
```

Save as `src/main.rs` and run `cargo run`. The example reads the gateway password from `PROXY_WORKBENCH_GATEWAY_TOKEN` and passes it via `.basic_auth("workbench", &password)`:

```rust
use std::env;
use std::time::Duration;

use reqwest::blocking::Client;
use reqwest::Proxy;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let port = env::var("PROXY_WORKBENCH_GATEWAY_PORT").unwrap_or_else(|_| "8899".to_string());
    let mut proxy = Proxy::all(format!("http://127.0.0.1:{port}"))?;

    if let Ok(password) = env::var("PROXY_WORKBENCH_GATEWAY_TOKEN") {
        if !password.is_empty() {
            proxy = proxy.basic_auth("workbench", &password);
        }
    }

    let client = Client::builder()
        .proxy(proxy)
        .timeout(Duration::from_secs(15))
        .build()?;

    let response = client.get("https://example.org/").send()?;
    println!("{}", response.status());
    Ok(())
}
```

Expected output: `200 OK`.

## Selenium (Python)

```sh
pip install selenium
```

Chrome (or Chromium) must be installed; Selenium Manager fetches the matching driver. Save as `gateway_selenium.py` and run `python gateway_selenium.py`:

```python
from selenium import webdriver

options = webdriver.ChromeOptions()
options.add_argument("--proxy-server=http://127.0.0.1:8899")
# options.add_argument("--headless=new")  # uncomment to run without a window

driver = webdriver.Chrome(options=options)
try:
    driver.get("https://example.org/")
    print(driver.title)
finally:
    driver.quit()
```

Expected output: `Example Domain`.

Chrome's `--proxy-server` flag cannot carry a password, so this form works with a gateway that needs no password on this computer, such as a [private gateway](../proxies/personal.md); the app can also copy a ready Chrome flag for it. If the page does not load, check that the gateway is started, that the port in the flag matches the gateway, and — for a password-protected gateway — use a private gateway or the flag copied from the app instead. See [If it fails](#if-it-fails) below.

## Lua

Lua has no HTTP client in its standard library, so this example uses LuaSocket for the connection and LuaSec for TLS (on Debian and Ubuntu: `sudo apt install lua5.4 lua-socket lua-sec`). It sends `CONNECT` to the gateway, adds the `workbench` login only when `PROXY_WORKBENCH_GATEWAY_TOKEN` is set, makes the HTTPS request through the tunnel and prints both status lines and the start of the page. The password is never printed. TLS checks the certificate chain and that the certificate names `example.org`. If the gateway refuses, the script prints its status line (for example `407`), says what to check and exits with status 1.

```lua
local socket = require("socket")
local mime = require("mime")
local ssl = require("ssl")

local HOST = "example.org"
local port = tonumber(os.getenv("PROXY_WORKBENCH_GATEWAY_PORT") or "8899")
local token = os.getenv("PROXY_WORKBENCH_GATEWAY_TOKEN")
-- Debian and Ubuntu path; set SSL_CERT_FILE on other systems.
local cafile = os.getenv("SSL_CERT_FILE") or "/etc/ssl/certs/ca-certificates.crt"

local function fail(message)
  io.stderr:write(message, "\n")
  os.exit(1)
end

local function must(value, message)
  if not value then fail(message) end
  return value
end

local function name_matches(pattern, name)
  pattern, name = pattern:lower(), name:lower()
  if pattern == name then return true end
  local suffix = pattern:match("^%*(%..+)$")
  return suffix ~= nil and name:match("^[^.]+(%..+)$") == suffix
end

local function certificate_has_name(cert, name)
  local alt = cert:extensions()["2.5.29.17"]
  for _, pattern in ipairs(alt and alt.dNSName or {}) do
    if name_matches(pattern, name) then return true end
  end
  return false
end

must(port, "PROXY_WORKBENCH_GATEWAY_PORT must be a number.")
local tcp = socket.tcp()
tcp:settimeout(15)
must(tcp:connect("127.0.0.1", port),
  "Cannot reach the gateway on 127.0.0.1:" .. port .. ". Start the gateway first.")

local request = "CONNECT " .. HOST .. ":443 HTTP/1.1\r\nHost: " .. HOST .. ":443\r\n"
if token and token ~= "" then
  request = request .. "Proxy-Authorization: Basic " .. mime.b64("workbench:" .. token) .. "\r\n"
end
must(tcp:send(request .. "\r\n"), "Cannot send the request to the gateway.")

local status = must(tcp:receive("*l"), "The gateway did not answer in time.")
print(status)
if not status:match("^HTTP/%d%.%d 200") then
  fail("The gateway did not open the tunnel. For 407, check PROXY_WORKBENCH_GATEWAY_TOKEN.")
end
repeat
  local line = must(tcp:receive("*l"), "The gateway answer is incomplete.")
until line == ""

local conn = must(ssl.wrap(tcp, {
  mode = "client",
  protocol = "any",
  verify = "peer",
  options = {"all", "no_sslv2", "no_sslv3"},
  cafile = cafile,
}), "Cannot start TLS. Check the certificate file: " .. cafile)
conn:sni(HOST)
conn:settimeout(15)
must(conn:dohandshake(), "The certificate of " .. HOST .. " was not accepted.")
must(certificate_has_name(must(conn:getpeercertificate(), "The site sent no certificate."), HOST),
  "The certificate is not issued for " .. HOST .. ".")

must(conn:send("GET / HTTP/1.0\r\nHost: " .. HOST .. "\r\nConnection: close\r\n\r\n"),
  "Cannot send the request to the site.")
print(must(conn:receive("*l"), "The site did not answer in time."))
repeat
  local line = must(conn:receive("*l"), "The site answer is incomplete.")
until line == ""
local body, _, partial = conn:receive(200)
print((body or partial or ""):sub(1, 200))
conn:close()
```

Save it as `gateway.lua` and run `lua5.4 gateway.lua`. Expected output: `HTTP/1.1 200 …`, then the status line of the site (`200`) and the start of the page, which includes `Example Domain`.

## C#

Requires **.NET 8 or newer** and no third-party packages. Create a console
project, replace its generated `Program.cs` with the code below (also available
as [GatewayClient.cs](../../examples/gateway-clients/GatewayClient.cs)), and run
`dotnet run` from the project directory.

```sh
dotnet new console -n GatewayClient
cd GatewayClient
```

Reuse one `HttpClient` for multiple requests so its connection pool can reuse
connections and avoid unnecessary socket churn.

```csharp
using System;
using System.Net;
using System.Net.Http;
using System.Threading.Tasks;

var port = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY_PORT");
var gatewayUrl = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY")
    ?? (port is null ? "http://127.0.0.1:8899" : $"http://127.0.0.1:{port}");
var token = Environment.GetEnvironmentVariable("PROXY_WORKBENCH_GATEWAY_TOKEN");

var proxy = new WebProxy(new Uri(gatewayUrl));
if (!string.IsNullOrEmpty(token))
{
    proxy.Credentials = new NetworkCredential("workbench", token);
}

var handler = new SocketsHttpHandler
{
    Proxy = proxy,
    UseProxy = true,
};
using var client = new HttpClient(handler)
{
    Timeout = TimeSpan.FromSeconds(15),
};

try
{
    using var response = await client.GetAsync("https://example.org/");
    Console.WriteLine($"{(int)response.StatusCode} {response.ReasonPhrase}");
    return response.IsSuccessStatusCode ? 0 : 1;
}
catch (HttpRequestException error)
{
    Console.Error.WriteLine($"Gateway request failed ({error.HttpRequestError}).");
    if (error.HttpRequestError == HttpRequestError.ProxyTunnelError)
        Console.Error.WriteLine("For 407, check PROXY_WORKBENCH_GATEWAY_TOKEN.");
    return 1;
}
catch (TaskCanceledException)
{
    Console.Error.WriteLine("Gateway request timed out.");
    return 1;
}
```

Expected output with the correct password: `200 OK`. A wrong password on a
password-protected gateway fails the HTTPS tunnel with a 407 response and exits
with status 1; check `PROXY_WORKBENCH_GATEWAY_TOKEN` without printing it. Leave
the variable unset only for a gateway that does not require authentication.

## PHP

Use the PHP CLI with the cURL extension enabled. Save the script as `gateway.php` and run `php gateway.php`:

```php
<?php
$port = getenv('PROXY_WORKBENCH_GATEWAY_PORT') ?: '8899';
$token = getenv('PROXY_WORKBENCH_GATEWAY_TOKEN');

$ch = curl_init('https://example.org/');
if ($ch === false) {
    fwrite(STDERR, "Failed to initialize cURL\n");
    exit(1);
}

curl_setopt_array($ch, [
    CURLOPT_PROXY => "http://127.0.0.1:{$port}",
    CURLOPT_NOPROXY => '',
    CURLOPT_CONNECTTIMEOUT => 10,
    CURLOPT_TIMEOUT => 15,
    CURLOPT_RETURNTRANSFER => true,
]);

if ($token !== false && $token !== '') {
    curl_setopt($ch, CURLOPT_PROXYUSERPWD, 'workbench:' . $token);
}

$body = curl_exec($ch);
if ($body === false) {
    $proxyStatus = curl_getinfo($ch, CURLINFO_HTTP_CONNECTCODE);
    if ($proxyStatus !== 0) {
        echo "Proxy HTTP {$proxyStatus}\n";
    }
    fwrite(STDERR, 'Request failed: ' . curl_error($ch) . "\n");
    curl_close($ch);
    exit(1);
}

echo 'HTTP ' . curl_getinfo($ch, CURLINFO_HTTP_CODE) . "\n";
curl_close($ch);
```

Expected output: `HTTP 200`. A wrong gateway password is reported as
`Proxy HTTP 407` with the cURL error on standard error. The token is read
from the shell and is not printed. HTTPS certificate verification keeps
its defaults.

If you already use [Guzzle](https://docs.guzzlephp.org/), pass the same
HTTP proxy as a URI, using the `$port` and `$token` above. Encode the
password before including it in the URI:

```php
$login = ($token !== false && $token !== '') ? 'workbench:' . rawurlencode($token) . '@' : '';
$client = new \GuzzleHttp\Client(['proxy' => "http://{$login}127.0.0.1:{$port}", 'timeout' => 15]);
$response = $client->get('https://example.org/');
```

## Java

Requires **JDK 17 or newer**, with no dependencies. Save the complete example
as `Main.java`. It uses the local gateway's default address and optional
`PROXY_WORKBENCH_GATEWAY_PORT`; `PROXY_WORKBENCH_GATEWAY` can override the
gateway URL. The authenticator supplies the password only to the configured
proxy, not to a web server.

```java
import java.io.IOException;
import java.net.Authenticator;
import java.net.InetSocketAddress;
import java.net.PasswordAuthentication;
import java.net.ProxySelector;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.time.Duration;

public class Main {
    public static void main(String[] args) throws InterruptedException {
        String gatewayPort = System.getenv("PROXY_WORKBENCH_GATEWAY_PORT");
        String defaultGateway = gatewayPort == null || gatewayPort.isBlank()
                ? "http://127.0.0.1:8899" : "http://127.0.0.1:" + gatewayPort;
        URI gateway = URI.create(System.getenv().getOrDefault("PROXY_WORKBENCH_GATEWAY", defaultGateway));
        String token = System.getenv("PROXY_WORKBENCH_GATEWAY_TOKEN");
        int port = gateway.getPort() > 0 ? gateway.getPort() : 8899;

        HttpClient.Builder builder = HttpClient.newBuilder()
                .proxy(ProxySelector.of(new InetSocketAddress(gateway.getHost(), port)))
                .connectTimeout(Duration.ofSeconds(10));

        if (token != null && !token.isEmpty()) {
            builder.authenticator(new Authenticator() {
                @Override
                protected PasswordAuthentication getPasswordAuthentication() {
                    if (getRequestorType() != RequestorType.PROXY
                            || !gateway.getHost().equalsIgnoreCase(getRequestingHost())
                            || getRequestingPort() != port) {
                        return null;
                    }
                    return new PasswordAuthentication("workbench", token.toCharArray());
                }
            });
        }

        HttpClient client = builder.build();
        HttpRequest request = HttpRequest.newBuilder(URI.create("https://example.org/"))
                .timeout(Duration.ofSeconds(15))
                .GET()
                .build();
        try {
            HttpResponse<Void> response = client.send(request, HttpResponse.BodyHandlers.discarding());
            System.out.println("HTTP " + response.statusCode());
            if (response.statusCode() == 407) {
                System.err.println("Check PROXY_WORKBENCH_GATEWAY_TOKEN.");
            }
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                System.exit(1);
            }
        } catch (HttpTimeoutException error) {
            System.err.println("Gateway request timed out.");
            System.exit(1);
        } catch (IOException error) {
            System.err.println("Gateway request failed. For HTTP 407, check PROXY_WORKBENCH_GATEWAY_TOKEN.");
            System.exit(1);
        }
    }
}
```

Java disables Basic authentication by default for HTTPS proxy tunnels
(the CONNECT request), so the gateway returns 407 even with the correct
password. Start the gateway and set the token in your shell if it requires
authentication. Enable Basic for **this invocation only** by setting
`jdk.http.auth.tunneling.disabledSchemes` to an empty value:

```sh
java -Djdk.http.auth.tunneling.disabledSchemes= Main.java
```

With valid credentials, expect `HTTP 200`. Wrong credentials may return
`HTTP 407` or cause the HTTPS tunnel to fail with an authentication error.
The example exits with status 1 for either result; check the token without
printing it. The flag does not disable HTTPS certificate verification.
Use it for your trusted local gateway and do not change the system-wide
Java authentication settings.

## If it fails

- **Connection refused:** start the gateway (`./run.sh gateway`, or **Gateway** in the desktop app) and confirm that it listens on `127.0.0.1:8899` or on your `PROXY_WORKBENCH_GATEWAY_PORT`.
- **407 Proxy Authentication Required:** check that `PROXY_WORKBENCH_GATEWAY_TOKEN` matches the current gateway password. The desktop app keeps one password between starts. It changes only when you choose **New password** on the gateway page or set this variable before launch.
- **Timeout:** open `http://127.0.0.1:8899/status` and check that the pool is not empty and that one of its proxies can reach the site.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
