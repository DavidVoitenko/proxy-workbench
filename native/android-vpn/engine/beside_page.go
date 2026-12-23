// SPDX-License-Identifier: GPL-3.0-only
// Setup web page, PAC file, language and device detection, and embedded
// translations for local-network VPN sharing (beside.go).

package main

import (
	_ "embed"
	"encoding/json"
	"html"
	"strconv"
	"strings"
)

const (
	besidePhoneAppName   = "Workbench VPN"
	besideDesktopAppName = "Proxy Workbench"
)

//go:embed beside_words.json
var packedBesideWords []byte

// besideLangOrder matches Locales.CODES in the Android app.
var besideLangOrder = []string{
	"en", "ru", "de", "es", "fr", "it", "ja", "pl", "pt", "tr", "uk", "zh",
	"ar", "fa", "hi", "in", "ko", "vi", "ur", "bn", "uz", "kk", "az", "my",
}

var besideLangNames = map[string]string{
	"en": "English",
	"ru": "Русский",
	"de": "Deutsch",
	"es": "Español",
	"fr": "Français",
	"it": "Italiano",
	"ja": "日本語",
	"pl": "Polski",
	"pt": "Português",
	"tr": "Türkçe",
	"uk": "Українська",
	"zh": "中文",
	"ar": "العربية",
	"fa": "فارسی",
	"hi": "हिन्दी",
	"in": "Bahasa Indonesia",
	"ko": "한국어",
	"vi": "Tiếng Việt",
	"ur": "اردو",
	"bn": "বাংলা",
	"uz": "Oʻzbekcha",
	"kk": "Қазақша",
	"az": "Azərbaycan",
	"my": "မြန်မာ",
}

var besideWords = func() map[string]map[string]string {
	var words map[string]map[string]string
	if err := json.Unmarshal(packedBesideWords, &words); err != nil {
		return map[string]map[string]string{}
	}
	return words
}()

func besideIsRTL(lang string) bool {
	return lang == "ar" || lang == "fa" || lang == "ur"
}

func besideDir(lang string) string {
	if besideIsRTL(lang) {
		return "rtl"
	}
	return "ltr"
}

func besideAvailableLangs() []string {
	out := make([]string, 0, len(besideLangOrder))
	for _, code := range besideLangOrder {
		if _, ok := besideWords[code]; ok {
			out = append(out, code)
		}
	}
	return out
}

func besideLangName(code string) string {
	if name, ok := besideLangNames[code]; ok {
		return name
	}
	return code
}

func besideText(lang, key string) string {
	if table, ok := besideWords[lang]; ok {
		if val, ok := table[key]; ok {
			return val
		}
	}
	return besideWords["en"][key]
}

func besideFill(text string, values map[string]string) string {
	if len(values) == 0 {
		return text
	}
	pairs := make([]string, 0, len(values)*2)
	for k, v := range values {
		pairs = append(pairs, "{"+k+"}", v)
	}
	return strings.NewReplacer(pairs...).Replace(text)
}

func besideHTMLText(lang, key string, values map[string]string) string {
	esc := html.EscapeString(besideText(lang, key))
	if len(values) == 0 {
		return esc
	}
	pairs := make([]string, 0, len(values)*2)
	for k, v := range values {
		pairs = append(pairs, "{"+k+"}", html.EscapeString(v))
	}
	return strings.NewReplacer(pairs...).Replace(esc)
}

func besideHTMLCodeText(lang, key string, values map[string]string) string {
	esc := html.EscapeString(besideText(lang, key))
	if len(values) == 0 {
		return esc
	}
	pairs := make([]string, 0, len(values)*2)
	for k, v := range values {
		pairs = append(pairs, "{"+k+"}", `<code class="inline" dir="ltr">`+html.EscapeString(v)+`</code>`)
	}
	return strings.NewReplacer(pairs...).Replace(esc)
}

func besidePacBody(host string, port int) string {
	proxy := "PROXY " + host + ":" + strconv.Itoa(port)
	return "function FindProxyForURL(url, host) {\n" +
		"  var h = (host || \"\").toLowerCase();\n" +
		"  if (h.charAt(0) === \"[\" && h.charAt(h.length - 1) === \"]\") {\n" +
		"    h = h.slice(1, -1);\n" +
		"  }\n" +
		"  if (h.charAt(h.length - 1) === \".\") {\n" +
		"    h = h.slice(0, -1);\n" +
		"  }\n" +
		"  if (h.indexOf(\":\") >= 0) {\n" +
		"    if (h === \"::1\") {\n" +
		"      return \"DIRECT\";\n" +
		"    }\n" +
		"    var mapped = h.match(/^::ffff:(\\d+\\.\\d+\\.\\d+\\.\\d+)$/);\n" +
		"    if (mapped) {\n" +
		"      h = mapped[1];\n" +
		"    } else {\n" +
		"      var first = h.split(\":\")[0];\n" +
		"      if (/^[0-9a-f]{1,4}$/.test(first)) {\n" +
		"        var val = parseInt(first, 16);\n" +
		"        if ((val >= 0xfc00 && val <= 0xfdff) || (val >= 0xfe80 && val <= 0xfebf)) {\n" +
		"          return \"DIRECT\";\n" +
		"        }\n" +
		"      }\n" +
		"      return \"" + proxy + "\";\n" +
		"    }\n" +
		"  }\n" +
		"  if (isPlainHostName(h) || h === \"localhost\" ||\n" +
		"      shExpMatch(h, \"*.localhost\") || shExpMatch(h, \"*.local\") ||\n" +
		"      shExpMatch(h, \"*.localdomain\") || shExpMatch(h, \"*.lan\") ||\n" +
		"      shExpMatch(h, \"*.home\") || shExpMatch(h, \"*.home.arpa\") ||\n" +
		"      shExpMatch(h, \"*.internal\") || shExpMatch(h, \"*.corp\") ||\n" +
		"      shExpMatch(h, \"*.invalid\")) {\n" +
		"    return \"DIRECT\";\n" +
		"  }\n" +
		"  var m = h.match(/^(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})$/);\n" +
		"  if (m) {\n" +
		"    var a = parseInt(m[1], 10), b = parseInt(m[2], 10);\n" +
		"    var c = parseInt(m[3], 10), d = parseInt(m[4], 10);\n" +
		"    if (a <= 255 && b <= 255 && c <= 255 && d <= 255) {\n" +
		"      if (a === 0 || a === 10 || a === 127 ||\n" +
		"          (a === 100 && b >= 64 && b <= 127) ||\n" +
		"          (a === 169 && b === 254) ||\n" +
		"          (a === 172 && b >= 16 && b <= 31) ||\n" +
		"          (a === 192 && b === 168)) {\n" +
		"        return \"DIRECT\";\n" +
		"      }\n" +
		"    }\n" +
		"  }\n" +
		"  return \"" + proxy + "\";\n" +
		"}\n"
}

func besidePwbBody(host string, port int, lang string, udp bool) []byte {
	name := besideFill(besideText(lang, "pwb_name"), map[string]string{"address": host})
	node := map[string]any{
		"name":   name,
		"type":   "socks5",
		"server": host,
		"port":   port,
	}
	if udp {
		node["udp"] = true
	}
	doc := map[string]any{
		"pwbpool": 2,
		"nodes":   []map[string]any{node},
	}
	body, err := json.Marshal(doc)
	if err != nil {
		return nil
	}
	return body
}

func matchBesideLang(raw string) (string, bool) {
	tag := strings.ReplaceAll(strings.ToLower(strings.TrimSpace(raw)), "_", "-")
	if tag == "" {
		return "", false
	}
	primary := tag
	if base, _, ok := strings.Cut(tag, "-"); ok {
		primary = base
	}
	if primary == "id" {
		primary = "in"
	}
	if _, ok := besideWords[primary]; ok {
		return primary, true
	}
	return "", false
}

func besideLang(queryLang, acceptLang string) string {
	if lang, ok := matchBesideLang(queryLang); ok {
		return lang
	}
	best := "en"
	bestQ := -1.0
	for _, part := range strings.Split(acceptLang, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		tag := part
		q := 1.0
		if t, params, ok := strings.Cut(part, ";"); ok {
			tag = strings.TrimSpace(t)
			for _, p := range strings.Split(params, ";") {
				p = strings.TrimSpace(strings.ToLower(p))
				if strings.HasPrefix(p, "q=") {
					v, err := strconv.ParseFloat(strings.TrimSpace(p[2:]), 64)
					if err != nil || v < 0 || v > 1 {
						q = -1
						break
					}
					q = v
				}
			}
		}
		if q <= 0 {
			continue
		}
		lang, ok := matchBesideLang(tag)
		if !ok {
			continue
		}
		if q > bestQ {
			bestQ = q
			best = lang
		}
	}
	return best
}

func detectBesideDevice(ua string) string {
	u := strings.ToLower(ua)
	tvMarks := []string{
		"playstation", "ps4", "ps5", "nintendo", "switch", "xbox",
		"smart-tv", "smarttv", "tizen", "web0s", "webos", "appletv",
		"aftm", "aftb", "afts", "aftt", "bravia", "hbbtv", "netcast",
		"viera", "roku", "googletv", "android tv", "crkey", "dtv",
	}
	for _, m := range tvMarks {
		if strings.Contains(u, m) {
			return "tv"
		}
	}
	for _, m := range []string{"iphone", "ipad", "ipod", "cpu os", "cpu iphone os"} {
		if strings.Contains(u, m) {
			return "ios"
		}
	}
	if strings.Contains(u, "cros") {
		return "chromeos"
	}
	if strings.Contains(u, "android") {
		return "android"
	}
	for _, m := range []string{"windows", "win64", "win32", "wow64"} {
		if strings.Contains(u, m) {
			return "windows"
		}
	}
	for _, m := range []string{"macintosh", "mac os x", "macos"} {
		if strings.Contains(u, m) {
			return "macos"
		}
	}
	for _, m := range []string{"linux", "x11", "ubuntu", "fedora", "debian", "arch"} {
		if strings.Contains(u, m) {
			return "linux"
		}
	}
	return "other"
}

func validBesideDevice(dev string) string {
	switch strings.ToLower(strings.TrimSpace(dev)) {
	case "ios", "android", "windows", "macos", "linux", "chromeos", "tv", "other":
		return strings.ToLower(strings.TrimSpace(dev))
	default:
		return ""
	}
}

func besideFormatBytes(size int64) string {
	if size <= 0 {
		return ""
	}
	mb := float64(size) / (1024.0 * 1024.0)
	if mb >= 1 {
		return strconv.FormatFloat(mb, 'f', 1, 64) + " MB"
	}
	kb := size / 1024
	if kb < 1 {
		kb = 1
	}
	return strconv.FormatInt(kb, 10) + " KB"
}

func besideDeviceLabel(dev, lang string) string {
	switch dev {
	case "ios", "android", "windows", "macos", "linux", "chromeos", "tv":
		return besideText(lang, "dev_"+dev)
	default:
		return besideText(lang, "dev_other")
	}
}

func besideSwitchHref(dev, lang string, explicitDev bool) string {
	if explicitDev && dev != "" {
		return "/?device=" + dev + "&lang=" + lang
	}
	return "/?lang=" + lang
}

func besideCopyRow(label, value, copyLabel, copiedLabel string) string {
	escLabel := html.EscapeString(label)
	escVal := html.EscapeString(value)
	escCopy := html.EscapeString(copyLabel)
	escCopied := html.EscapeString(copiedLabel)
	return `<div class="val-row"><div class="val-text"><span class="val-label">` + escLabel +
		`</span><code class="val-code" dir="ltr">` + escVal +
		`</code></div><button type="button" class="btn copy" data-copy="` + escVal +
		`" data-ok="` + escCopied + `">` + escCopy + `</button></div>`
}

func besideStepsList(items []string) string {
	var b strings.Builder
	b.WriteString(`<ol class="steps">`)
	for _, item := range items {
		b.WriteString(`<li>`)
		b.WriteString(item)
		b.WriteString(`</li>`)
	}
	b.WriteString(`</ol>`)
	return b.String()
}

func besidePageHTML(host string, port int, apkName string, apkSize int64, ua, lang, queryDevice string) []byte {
	explicitDev := validBesideDevice(queryDevice)
	dev := explicitDev
	if dev == "" {
		dev = detectBesideDevice(ua)
	}
	portStr := strconv.Itoa(port)
	pacURL := "http://" + host + ":" + portStr + "/proxy.pac"
	socksURL := "socks5://" + host + ":" + portStr
	showPac := dev == "ios" || dev == "windows" || dev == "macos" || dev == "linux"
	dir := besideDir(lang)

	copyLabel := besideText(lang, "copy")
	copiedLabel := besideText(lang, "copied")
	allowOnce := besideHTMLText(lang, "allow_once", nil)
	phoneApp := map[string]string{"app": besidePhoneAppName}
	desktopApp := map[string]string{"app": besideDesktopAppName}

	var b strings.Builder
	b.Grow(6144)
	b.WriteString(`<!doctype html><html lang="` + html.EscapeString(lang) + `" dir="` + dir + `"><head><meta charset="utf-8">` +
		`<meta name="viewport" content="width=device-width,initial-scale=1">` +
		`<meta name="color-scheme" content="dark light">` +
		`<title>` + html.EscapeString(besidePhoneAppName) + `</title>` +
		`<style>` +
		`:root{color-scheme:dark light;--bg:#0b1116;--card:#141d25;--line:#25333f;--text:#f0f5f9;--muted:#9fb0be;--accent:#4bf0ae;--accent-ink:#06281c;--btn:#1f2c38;--btn-text:#f0f5f9;--ok-bg:#144d38;--ok-text:#6ef5be;--warn-bg:#2a2214;--warn-line:#5e4a20;--warn-text:#f5cc74}` +
		`@media (prefers-color-scheme:light){:root{--bg:#f4f7f6;--card:#ffffff;--line:#d8e3df;--text:#12241f;--muted:#4f6860;--accent:#0a7c56;--accent-ink:#ffffff;--btn:#e8f0ed;--btn-text:#12241f;--ok-bg:#d6f5e6;--ok-text:#06573b;--warn-bg:#fff8e6;--warn-line:#ead296;--warn-text:#6b4b08}}` +
		`*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}` +
		`.wrap{max-width:640px;margin:0 auto;padding:16px 16px 32px}` +
		`.top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:14px}` +
		`.brand{font-size:18px;font-weight:700;letter-spacing:-.01em}` +
		`.top-r{display:flex;align-items:center;gap:8px;flex-wrap:wrap}` +
		`.pill{font-size:13px;font-weight:600;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:4px 10px;background:var(--card)}` +
		`.lang-pick{position:relative;margin-top:0}` +
		`.lang-pick summary{min-height:0;padding:4px 10px;font-size:13px;font-weight:600;color:var(--text);border:1px solid var(--line);border-radius:999px;background:var(--card);gap:6px}` +
		`.lang-pick summary::after{content:"▾";margin-inline-start:0;font-size:12px;color:var(--muted)}` +
		`.lang-pick[open] summary::after{content:"▴"}` +
		`.lang-menu{position:absolute;inset-inline-end:0;top:calc(100% + 6px);min-width:180px;max-height:60vh;overflow:auto;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:6px;display:flex;flex-direction:column;gap:2px;z-index:20;box-shadow:0 8px 24px rgba(0,0,0,.28)}` +
		`.lang-menu a{padding:8px 10px;font-size:14px;font-weight:500;text-decoration:none;color:var(--text);border-radius:9px;white-space:nowrap}` +
		`.lang-menu a:hover,.lang-menu a.on{background:var(--accent);color:var(--accent-ink)}` +
		`h1{font-size:24px;line-height:1.2;margin:4px 0 6px}h2{font-size:17px;line-height:1.25;margin:0 0 10px}` +
		`.lead{margin:0 0 16px;color:var(--muted)}` +
		`.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;margin:12px 0}` +
		`.val-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 0}` +
		`.val-row+.val-row{border-top:1px solid var(--line)}` +
		`.val-text{min-width:0;flex:1}.val-label{display:block;font-size:13px;color:var(--muted);margin-bottom:2px}` +
		`.val-code{display:block;font:700 20px/1.25 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;overflow-wrap:anywhere;word-break:break-word;direction:ltr;unicode-bidi:isolate;text-align:left}` +
		`.val-row.small .val-code{font-size:15px}` +
		`.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:10px 16px;border-radius:12px;border:1px solid var(--line);background:var(--btn);color:var(--btn-text);font:600 15px/1.2 inherit;text-decoration:none;cursor:pointer;text-align:center}` +
		`.btn.copy{flex-shrink:0;min-width:108px}` +
		`.btn.primary{display:flex;width:100%;background:var(--accent);color:var(--accent-ink);border-color:transparent;margin:10px 0}` +
		`.btn.full{display:flex;width:100%;margin:8px 0}` +
		`.btn.ok{background:var(--ok-bg);color:var(--ok-text);border-color:transparent}` +
		`.btn:active{opacity:.85}` +
		`.steps{margin:0;padding-inline-start:20px}.steps li{margin:8px 0;overflow-wrap:anywhere}` +
		`.note{font-size:14px;color:var(--muted);margin:8px 0 0}` +
		`.warn{background:var(--warn-bg);border:1px solid var(--warn-line);color:var(--warn-text);border-radius:14px;padding:12px 14px;font-size:14px;margin:12px 0}` +
		`details{margin-top:10px}details.card{padding:12px 14px}` +
		`summary{cursor:pointer;font-weight:600;min-height:36px;display:flex;align-items:center;list-style:none}` +
		`summary::-webkit-details-marker{display:none}summary::after{content:"+";margin-inline-start:auto;color:var(--muted);font-size:18px}details[open] summary::after{content:"-"}` +
		`.dev-links{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}` +
		`.dev-links a{font-size:14px;text-decoration:none;color:var(--text);background:var(--btn);border:1px solid var(--line);border-radius:999px;padding:7px 12px}` +
		`.dev-links a.on{border-color:var(--accent);color:var(--accent)}` +
		`code.inline{font:600 14px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--btn);padding:2px 6px;border-radius:6px;direction:ltr;unicode-bidi:isolate;display:inline-block;overflow-wrap:anywhere}` +
		`@media (max-width:430px){.val-row{flex-direction:column;align-items:stretch}.btn.copy{width:100%}.val-code{font-size:21px}}` +
		`</style></head><body><div class="wrap">`)

	// Header
	b.WriteString(`<header class="top"><span class="brand" dir="ltr">` + html.EscapeString(besidePhoneAppName) + `</span><div class="top-r"><span class="pill">`)
	b.WriteString(html.EscapeString(besideDeviceLabel(dev, lang)))
	b.WriteString(`</span><details class="lang-pick"><summary aria-label="` + besideHTMLText(lang, "lang_label", nil) + `">` +
		html.EscapeString(besideLangName(lang)) + `</summary><nav class="lang-menu" aria-label="` +
		besideHTMLText(lang, "lang_label", nil) + `">`)
	for _, code := range besideAvailableLangs() {
		href := html.EscapeString(besideSwitchHref(explicitDev, code, explicitDev != ""))
		b.WriteString(`<a href="` + href + `" hreflang="` + html.EscapeString(code) + `" lang="` +
			html.EscapeString(code) + `" dir="` + besideDir(code) + `"`)
		if code == lang {
			b.WriteString(` class="on"`)
		}
		b.WriteString(`>` + html.EscapeString(besideLangName(code)) + `</a>`)
	}
	b.WriteString(`</nav></details></div></header>`)

	b.WriteString(`<h1>` + besideHTMLText(lang, "title", nil) + `</h1><p class="lead">` + besideHTMLText(lang, "lead", nil) + `</p>`)

	// Values card
	b.WriteString(`<section class="card">`)
	b.WriteString(besideCopyRow(besideText(lang, "address"), host, copyLabel, copiedLabel))
	b.WriteString(besideCopyRow(besideText(lang, "port"), portStr, copyLabel, copiedLabel))
	if showPac {
		b.WriteString(strings.Replace(besideCopyRow(besideText(lang, "pac"), pacURL, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
	}
	b.WriteString(`</section>`)

	// Device-specific section
	b.WriteString(`<section class="card"><h2>` + besideHTMLText(lang, "setup_title", nil) + `</h2>`)
	var offKey string
	switch dev {
	case "ios":
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "ios_step_1", nil),
			besideHTMLText(lang, "ios_step_2", nil),
			besideHTMLText(lang, "ios_step_3", nil),
			besideHTMLText(lang, "ios_step_4", nil),
			allowOnce,
		}))
		b.WriteString(`<details><summary>` + besideHTMLText(lang, "ios_manual_summary", nil) + `</summary>`)
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "ios_manual_1", nil),
			besideHTMLText(lang, "ios_manual_2", nil),
			besideHTMLText(lang, "ios_manual_3", nil),
		}))
		b.WriteString(`</details>`)
		offKey = "ios_off"
	case "android":
		apkHref := besideReleasesURL
		apkBtn := besideFill(besideText(lang, "android_dl"), phoneApp)
		if apkName != "" {
			apkHref = "/" + apkName
			apkBtn = besideFill(besideText(lang, "android_dl_local"), phoneApp)
			if sizeStr := besideFormatBytes(apkSize); sizeStr != "" {
				apkBtn += " (" + sizeStr + ")"
			}
		}
		pwbHref := "/" + besidePwbName + "?lang=" + lang
		b.WriteString(`<p class="note" style="margin:0 0 10px">` + besideHTMLText(lang, "android_lead", nil) + `</p>`)
		b.WriteString(`<a class="btn full" href="` + html.EscapeString(apkHref) + `">` + html.EscapeString(apkBtn) + `</a>`)
		b.WriteString(`<a class="btn primary" href="` + html.EscapeString(pwbHref) + `">` + besideHTMLText(lang, "android_connect", nil) + `</a>`)
		b.WriteString(`<p class="note" style="margin:0 0 8px">` + besideHTMLText(lang, "android_open_note", phoneApp) + `</p>`)
		b.WriteString(`<details><summary>` + besideHTMLText(lang, "android_link_summary", nil) + `</summary>`)
		b.WriteString(strings.Replace(besideCopyRow("SOCKS5", socksURL, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
		b.WriteString(`</details>`)
		b.WriteString(`<details><summary>` + besideHTMLText(lang, "android_wifi_summary", nil) + `</summary>`)
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "android_wifi_1", nil),
			besideHTMLText(lang, "android_wifi_2", nil),
			besideHTMLText(lang, "android_wifi_3", nil),
			besideHTMLText(lang, "android_wifi_4", nil),
			allowOnce,
		}))
		b.WriteString(`</details>`)
		offKey = "android_off"
	case "windows":
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "win_step_1", nil),
			besideHTMLText(lang, "win_step_2", nil),
			besideHTMLText(lang, "win_step_3", nil),
			allowOnce,
		}))
		b.WriteString(`<details><summary>` + besideHTMLText(lang, "manual_summary", nil) + `</summary>`)
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "win_manual_1", nil),
			besideHTMLText(lang, "win_manual_2", nil),
		}))
		b.WriteString(`</details>`)
		b.WriteString(`<p class="note">` + besideHTMLText(lang, "desktop_app_note", desktopApp) + `</p>`)
		offKey = "win_off"
	case "macos":
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "mac_step_1", nil),
			besideHTMLText(lang, "mac_step_2", nil),
			besideHTMLText(lang, "mac_step_3", nil),
			allowOnce,
		}))
		b.WriteString(`<details><summary>` + besideHTMLText(lang, "manual_summary", nil) + `</summary>`)
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "mac_manual_1", nil),
			besideHTMLText(lang, "mac_manual_2", nil),
		}))
		b.WriteString(`</details>`)
		b.WriteString(`<p class="note">` + besideHTMLText(lang, "desktop_app_note", desktopApp) + `</p>`)
		offKey = "mac_off"
	case "linux":
		exportCmd := "export http_proxy=http://" + host + ":" + portStr + " https_proxy=http://" + host + ":" + portStr
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "linux_gnome", nil),
			besideHTMLText(lang, "linux_kde", nil),
			allowOnce,
		}))
		b.WriteString(`<details><summary>` + besideHTMLText(lang, "linux_manual_summary", nil) + `</summary>`)
		b.WriteString(`<p class="note">` + besideHTMLText(lang, "linux_manual_note", nil) + `</p>`)
		b.WriteString(strings.Replace(besideCopyRow(besideText(lang, "linux_terminal"), exportCmd, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
		b.WriteString(`</details>`)
		b.WriteString(`<p class="note">` + besideHTMLText(lang, "desktop_app_note", desktopApp) + `</p>`)
		offKey = "linux_off"
	case "chromeos":
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "cros_step_1", nil),
			besideHTMLText(lang, "cros_step_2", nil),
			besideHTMLText(lang, "cros_step_3", nil),
			besideHTMLText(lang, "cros_step_4", nil),
			allowOnce,
		}))
		offKey = "cros_off"
	case "tv":
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "tv_step_1", nil),
			besideHTMLText(lang, "tv_step_2", nil),
			besideHTMLText(lang, "tv_step_3", nil),
			besideHTMLText(lang, "tv_step_4", nil),
			besideHTMLText(lang, "tv_step_5", nil),
		}))
		b.WriteString(`<p class="note">` + besideHTMLText(lang, "tv_app_note", phoneApp) + `</p>`)
		offKey = "tv_off"
	default:
		b.WriteString(besideStepsList([]string{
			besideHTMLText(lang, "other_step_1", nil),
			besideHTMLText(lang, "other_step_2", nil),
			besideHTMLCodeText(lang, "other_step_3", map[string]string{"address": host, "port": portStr}),
			allowOnce,
		}))
		offKey = "other_off"
	}
	b.WriteString(`</section>`)

	// Turn off card
	b.WriteString(`<section class="card"><h2>` + besideHTMLText(lang, "off_title", nil) + `</h2><p class="note" style="margin:0">` + besideHTMLText(lang, offKey, nil) + `</p></section>`)

	// Honest limitation
	b.WriteString(`<p class="warn">` + besideHTMLText(lang, "honest", nil) + `</p>`)

	// Collapsed switcher for another device
	b.WriteString(`<details class="card"><summary>` + besideHTMLText(lang, "other_device", nil) + `</summary><div class="dev-links">`)
	for _, d := range []string{"ios", "android", "windows", "macos", "linux", "chromeos", "tv"} {
		href := html.EscapeString("/?device=" + d + "&lang=" + lang)
		b.WriteString(`<a href="` + href + `"`)
		if d == dev {
			b.WriteString(` class="on"`)
		}
		b.WriteString(`>` + html.EscapeString(besideDeviceLabel(d, lang)) + `</a>`)
	}
	b.WriteString(`</div></details>`)

	// Inline copy helper (works on plain HTTP LAN without navigator.clipboard)
	b.WriteString(`<script>(function(){function m(b){var o=b.getAttribute('data-label')||b.textContent;b.setAttribute('data-label',o);b.textContent=b.getAttribute('data-ok');b.classList.add('ok');setTimeout(function(){b.textContent=o;b.classList.remove('ok');},2000);}function f(t,b){var a=document.createElement('textarea');a.value=t;a.setAttribute('readonly','');a.style.position='fixed';a.style.top='-9999px';document.body.appendChild(a);a.select();try{a.setSelectionRange(0,t.length);}catch(e){}try{if(document.execCommand('copy'))m(b);}catch(e){}document.body.removeChild(a);}var s=document.querySelectorAll('[data-copy]');for(var i=0;i<s.length;i++){s[i].addEventListener('click',function(){var b=this,t=b.getAttribute('data-copy');if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(function(){m(b);},function(){f(t,b);});}else{f(t,b);}});}})();</script>`)
	b.WriteString(`</div></body></html>`)
	return []byte(b.String())
}
