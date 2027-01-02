---
layout: guide
lang: en
title: "Free proxy list by URL without an API key"
description: "Permanent links to checked free proxy lists (updated about every 3 hours) with ready examples in curl, Python, Node.js, Go and PowerShell."
entrance: proxies
order: 30
---

# Free proxy list by URL without an API key

[По-русски](free-proxy-list-api.ru.md)

You can fetch checked proxy lists straight from GitHub without any account or API key. Details on how the lists are built and signed are in [The free server lists](../vpn/server-lists.md).

| List | Direct URL | Mirror (jsDelivr) |
| --- | --- | --- |
| All HTTP and SOCKS5 proxies | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt` |
| HTTP only | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies/http.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies/http.txt` |
| SOCKS5 only | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies/socks5.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies/socks5.txt` |
| Counts JSON | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.json` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.json` |
| VPN servers (all) | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt` |
| VPN servers (one country, e.g. DE) | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/DE.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/DE.txt` |

Proxy list files (`proxies.txt`, `proxies/http.txt`, `proxies/socks5.txt`) contain one full address per line (`http://IP:PORT` or `socks5://IP:PORT`). Lines starting with `#` are comments (including signature headers such as `# signed 1` in VPN server lists). Always skip blank lines and lines starting with `#`. Do not send logins, passwords or personal data through free proxies: their owners can see what goes through them.

## curl

```sh
curl -fsSL --max-time 15 https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies/http.txt \
  | grep -v -E '^[[:space:]]*(#|$)' | head -n 5
```

Test one line on a public page (lines already include `http://` or `socks5://`, so do not add a second prefix):

```sh
curl -fsSL --max-time 10 -x http://HOST:PORT https://example.com/ | head -n 5
```

## Python

```python
import urllib.request

URL = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt"
with urllib.request.urlopen(URL, timeout=15) as resp:
    proxies = [
        line.strip()
        for line in resp.read().decode("utf-8", errors="replace").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
print(f"Loaded {len(proxies)} proxies")
for item in proxies[:5]:
    print(item)
```

## Node.js (18+)

```js
const url = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt";
const resp = await fetch(url, { signal: AbortSignal.timeout(15000) });
if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
const text = await resp.text();
const proxies = text
  .split(/\r?\n/)
  .map((line) => line.trim())
  .filter((line) => line && !line.startsWith("#"));
console.log(`Loaded ${proxies.length} proxies`, proxies.slice(0, 5));
```

## Go

```go
package main

import (
	"bufio"
	"fmt"
	"net/http"
	"strings"
	"time"
)

func main() {
	client := &http.Client{Timeout: 15 * time.Second}
	resp, err := client.Get("https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt")
	if err != nil {
		panic(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		panic(resp.Status)
	}
	var proxies []string
	scanner := bufio.NewScanner(resp.Body)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line != "" && !strings.HasPrefix(line, "#") {
			proxies = append(proxies, line)
		}
	}
	fmt.Printf("Loaded %d proxies\n", len(proxies))
}
```

## PowerShell

```powershell
$url = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt"
$text = Invoke-RestMethod -Uri $url -TimeoutSec 15
$proxies = ($text -split "`r?`n") | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("#") }
Write-Host "Loaded $($proxies.Count) proxies"
$proxies | Select-Object -First 5
```

If you load from a mirror instead of GitHub, verify the branch files using `manifest.txt` and `manifest.sig` as described in [The free server lists](../vpn/server-lists.md#signature-rule-for-mirrors).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
