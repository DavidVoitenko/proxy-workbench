// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"regexp"
	"slices"
	"sort"
	"strings"
	"testing"
)

var besidePlaceholderRE = regexp.MustCompile(`\{([a-z0-9_]+)\}`)

func besidePlaceholders(s string) []string {
	matches := besidePlaceholderRE.FindAllStringSubmatch(s, -1)
	if len(matches) == 0 {
		return nil
	}
	out := make([]string, len(matches))
	for i, m := range matches {
		out[i] = m[1]
	}
	sort.Strings(out)
	return out
}

func TestBesideAll24CodesAndNativeNames(t *testing.T) {
	want := []string{
		"ar", "az", "bn", "de", "en", "es", "fa", "fr",
		"hi", "in", "it", "ja", "kk", "ko", "my", "pl",
		"pt", "ru", "tr", "uk", "ur", "uz", "vi", "zh",
	}
	got := slices.Clone(besideLangOrder)
	sort.Strings(got)
	if !slices.Equal(got, want) {
		t.Fatalf("language codes mismatch:\n got=%v\nwant=%v", got, want)
	}
	for _, code := range besideLangOrder {
		name := besideLangNames[code]
		if strings.TrimSpace(name) == "" {
			t.Errorf("missing native name for %s", code)
		}
		if strings.Contains(name, "!") || strings.Contains(name, "—") {
			t.Errorf("bad punctuation in native name for %s: %q", code, name)
		}
	}
}

func TestBesideWordsCompleteAndClean(t *testing.T) {
	en, ok := besideWords["en"]
	if !ok || len(en) == 0 {
		t.Fatal("beside_words.json missing non-empty en table")
	}
	for lang, table := range besideWords {
		if !slices.Contains(besideLangOrder, lang) {
			t.Errorf("unexpected language code in beside_words.json: %q", lang)
		}
		if len(table) == 0 {
			t.Errorf("language %q is empty", lang)
		}
	}
	allowedPlaceholders := []string{"address", "app", "port", "url"}
	for _, lang := range besideLangOrder {
		table, present := besideWords[lang]
		if !present {
			continue // Languages not added yet are skipped.
		}
		for key, enText := range en {
			text, exists := table[key]
			if !exists {
				t.Errorf("%s missing key %q", lang, key)
				continue
			}
			if strings.TrimSpace(text) == "" || text != strings.TrimSpace(text) {
				t.Errorf("%s.%s is empty or has surrounding whitespace: %q", lang, key, text)
			}
			if strings.Contains(text, "!") {
				t.Errorf("%s.%s contains exclamation mark: %q", lang, key, text)
			}
			if strings.Contains(text, "—") {
				t.Errorf("%s.%s contains em dash: %q", lang, key, text)
			}
			if strings.Contains(text, "  ") {
				t.Errorf("%s.%s contains double space: %q", lang, key, text)
			}
			if strings.ContainsAny(text, "<>") {
				t.Errorf("%s.%s contains markup angle bracket: %q", lang, key, text)
			}
			gotPH := besidePlaceholders(text)
			wantPH := besidePlaceholders(enText)
			if !slices.Equal(gotPH, wantPH) {
				t.Errorf("%s.%s placeholders=%v, want %v", lang, key, gotPH, wantPH)
			}
			for _, ph := range gotPH {
				if !slices.Contains(allowedPlaceholders, ph) {
					t.Errorf("%s.%s uses unexpected placeholder {%s}", lang, key, ph)
				}
			}
		}
		for key := range table {
			if _, exists := en[key]; !exists {
				t.Errorf("%s has extra key %q not in en", lang, key)
			}
		}
	}
}

func TestBesidePageSizeAndSafetyAllLangsAndDevices(t *testing.T) {
	const maxPageBytes = 40 << 10
	devices := []string{"ios", "android", "windows", "macos", "linux", "chromeos", "tv", "other"}
	langs := besideAvailableLangs()
	if len(langs) == 0 {
		t.Fatal("no available languages")
	}
	for _, lang := range langs {
		wantDir := "ltr"
		if lang == "ar" || lang == "fa" || lang == "ur" {
			wantDir = "rtl"
		}
		for _, dev := range devices {
			body := besidePageHTML("192.168.43.1", 8899, "workbench-vpn-1.2.3-android-arm64.apk", 12345678, "", lang, dev)
			if len(body) >= maxPageBytes {
				t.Errorf("page for lang=%s device=%s is %d bytes (limit < %d)", lang, dev, len(body), maxPageBytes)
			}
			if len(body) > besideMaxSetupPageBytes {
				t.Errorf("page for lang=%s device=%s is %d bytes (limit <= %d)", lang, dev, len(body), besideMaxSetupPageBytes)
			}
			text := string(body)
			if !strings.Contains(text, `<html lang="`+lang+`" dir="`+wantDir+`">`) {
				t.Errorf("page for lang=%s device=%s missing expected html lang/dir (%s)", lang, dev, wantDir)
			}
			if strings.Contains(text, "<script src=") || strings.Contains(text, "<link ") {
				t.Errorf("page for lang=%s device=%s references external asset", lang, dev)
			}
			if strings.Contains(text, "—") {
				t.Errorf("page for lang=%s device=%s contains em dash", lang, dev)
			}
			if strings.Contains(strings.TrimPrefix(text, "<!doctype html>"), "!") {
				t.Errorf("page for lang=%s device=%s contains exclamation mark", lang, dev)
			}
			if !strings.Contains(text, "192.168.43.1") || !strings.Contains(text, "8899") {
				t.Errorf("page for lang=%s device=%s missing host or port", lang, dev)
			}
			for _, other := range langs {
				if !strings.Contains(text, besideLangName(other)) {
					t.Errorf("page for lang=%s device=%s missing language switcher entry %s", lang, dev, other)
				}
			}
		}
	}
}

func TestBesideLangSelectionAndAliases(t *testing.T) {
	// Save and restore besideWords after testing extra language codes.
	saved := make(map[string]map[string]string, len(besideWords))
	for k, v := range besideWords {
		saved[k] = v
	}
	if len(saved) != 24 {
		t.Fatal("languages of the page", len(saved))
	}
	t.Cleanup(func() {
		clear(besideWords)
		for k, v := range saved {
			besideWords[k] = v
		}
	})

	// A file with two languages only: the others fall back.
	for code := range saved {
		if code != "en" && code != "ru" {
			delete(besideWords, code)
		}
	}
	if got := besideLang("ar", ""); got != "en" {
		t.Fatalf("unavailable ar returned %q, want en", got)
	}
	if got := besideLang("id", "ru;q=0.9"); got != "ru" {
		t.Fatalf("unavailable id should fall back to Accept-Language ru, got %q", got)
	}
	if got := besideLang("", "ru;q=0,en;q=0.5"); got != "en" {
		t.Fatalf("q=0 must be ignored, got %q", got)
	}
	if got := besideLang("", "fr;q=0.9,ru;q=0.8,en;q=0.3"); got != "ru" {
		t.Fatalf("expected ru (0.8) over en (0.3), got %q", got)
	}

	// Simulate partial extra languages present in beside_words.json.
	besideWords["in"] = map[string]string{"title": "Bagikan VPN"}
	besideWords["zh"] = map[string]string{"title": "共享 VPN"}
	besideWords["ar"] = map[string]string{"title": "مشاركة VPN"}
	besideWords["fa"] = map[string]string{"title": "اشتراک VPN"}
	besideWords["ur"] = map[string]string{"title": "VPN شیئر کریں"}

	cases := []struct {
		query  string
		accept string
		want   string
	}{
		{"id", "en", "in"},
		{"id-ID", "en", "in"},
		{"in", "en", "in"},
		{"", "id-ID,id;q=0.9,en;q=0.5", "in"},
		{"zh-TW", "en", "zh"},
		{"zh-Hans-CN", "en", "zh"},
		{"", "zh-HK;q=0.8,ru;q=0.7", "zh"},
		{"", "zh_CN;q=0.9,en;q=0.5", "zh"},
		{"ar-EG", "en", "ar"},
		{"fa", "en", "fa"},
		{"ur-PK", "en", "ur"},
	}
	for _, tc := range cases {
		if got := besideLang(tc.query, tc.accept); got != tc.want {
			t.Errorf("besideLang(%q, %q) = %q, want %q", tc.query, tc.accept, got, tc.want)
		}
	}

	// Missing keys fall back to English.
	if got := besideText("ar", "title"); got != "مشاركة VPN" {
		t.Errorf("ar title = %q", got)
	}
	if got := besideText("ar", "lead"); got != besideWords["en"]["lead"] {
		t.Errorf("missing ar.lead should fall back to en, got %q", got)
	}

	// RTL pages keep addresses and ports LTR, and stay under 40 KB.
	for _, rtlLang := range []string{"ar", "fa", "ur"} {
		body := string(besidePageHTML("192.168.43.1", 8899, "", 0, "", rtlLang, "other"))
		if len(body) >= 40<<10 {
			t.Errorf("rtl page %s too large: %d", rtlLang, len(body))
		}
		if !strings.Contains(body, `<html lang="`+rtlLang+`" dir="rtl">`) {
			t.Errorf("rtl page %s missing dir=rtl", rtlLang)
		}
		if !strings.Contains(body, `<code class="val-code" dir="ltr">192.168.43.1</code>`) {
			t.Errorf("rtl page %s address not marked dir=ltr", rtlLang)
		}
		if !strings.Contains(body, `<code class="val-code" dir="ltr">8899</code>`) {
			t.Errorf("rtl page %s port not marked dir=ltr", rtlLang)
		}
		if !strings.Contains(body, `<code class="inline" dir="ltr">192.168.43.1</code>`) {
			t.Errorf("rtl page %s inline address not marked dir=ltr", rtlLang)
		}
		if !strings.Contains(body, `<code class="inline" dir="ltr">8899</code>`) {
			t.Errorf("rtl page %s inline port not marked dir=ltr", rtlLang)
		}
		if !strings.Contains(body, besideWords[rtlLang]["title"]) {
			t.Errorf("rtl page %s missing translated title", rtlLang)
		}
		if !strings.Contains(body, besideWords["en"]["lead"]) {
			t.Errorf("rtl page %s missing English fallback lead", rtlLang)
		}
	}
}

func TestBesidePageEscaping(t *testing.T) {
	origTitle := besideWords["en"]["title"]
	origOther := besideWords["en"]["other_step_3"]
	t.Cleanup(func() {
		besideWords["en"]["title"] = origTitle
		besideWords["en"]["other_step_3"] = origOther
	})
	besideWords["en"]["title"] = `<script>x</script> & "q"`
	besideWords["en"]["other_step_3"] = `A <b>{address}</b> & {port}`

	body := string(besidePageHTML(`192.168.1.1"><img src=x>`, 8899, `a"b.apk`, 1024, "", "en", "other"))
	for _, raw := range []string{`<script>x</script>`, `<img src=x>`, `<b>192.168.1.1`, `href="/a"b.apk"`} {
		if strings.Contains(body, raw) {
			t.Errorf("unescaped content found in page: %q", raw)
		}
	}
	if !strings.Contains(body, `&lt;script&gt;x&lt;/script&gt; &amp; &#34;q&#34;`) {
		t.Error("expected escaped title in page")
	}
	if !strings.Contains(body, `&lt;b&gt;<code class="inline" dir="ltr">192.168.1.1&#34;&gt;&lt;img src=x&gt;</code>&lt;/b&gt; &amp; <code class="inline" dir="ltr">8899</code>`) {
		t.Error("expected escaped other_step_3 template and code value in page")
	}
}
