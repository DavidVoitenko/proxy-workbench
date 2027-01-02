---
layout: guide
lang: ru
title: "Бесплатный список прокси по ссылке без ключа"
description: "Постоянные ссылки на проверенные списки прокси (обновление примерно раз в 3 часа) с примерами на curl, Python, Node.js, Go и PowerShell."
entrance: proxies
order: 30
---

# Бесплатный список прокси по ссылке без ключа

[In English](free-proxy-list-api.md)

Проверенные списки прокси можно скачивать прямо с GitHub без регистрации и API-ключа. Как они собираются и подписываются, описано в [списках бесплатных серверов](../vpn/server-lists.ru.md).

| Список | Прямая ссылка | Зеркало (jsDelivr) |
| --- | --- | --- |
| Все HTTP и SOCKS5 прокси | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt` |
| Только HTTP | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies/http.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies/http.txt` |
| Только SOCKS5 | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies/socks5.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies/socks5.txt` |
| Сводка JSON | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.json` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.json` |
| Серверы VPN (все) | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt` |
| Серверы VPN (страна, например DE) | `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/DE.txt` | `https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/DE.txt` |

В списках прокси (`proxies.txt`, `proxies/http.txt`, `proxies/socks5.txt`) записан один полный адрес на строку (`http://IP:PORT` или `socks5://IP:PORT`). Строки с `#` в начале являются комментариями (в том числе строки подписи вроде `# signed 1` в списках VPN-серверов). Всегда пропускайте пустые строки и комментарии. Не передавайте логины, пароли и личные данные через бесплатные прокси: их владельцы видят проходящий трафик.

## curl

```sh
curl -fsSL --max-time 15 https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies/http.txt \
  | grep -v -E '^[[:space:]]*(#|$)' | head -n 5
```

Проверка одной строки на публичной странице (в строках уже есть `http://` или `socks5://`, второй префикс добавлять не нужно):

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

Если берёте файл с зеркала, а не напрямую с GitHub, проверяйте его по `manifest.txt` и `manifest.sig` (подробнее в [английской инструкции](../vpn/server-lists.md#signature-rule-for-mirrors)).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
