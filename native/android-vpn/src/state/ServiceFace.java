// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.List;
import java.util.Locale;
import org.proxyworkbench.vpn.check.Services;

/** Which sign, badge and summary a service has. No Android imports. */
public final class ServiceFace {
    public enum Badge { OPENED, SLOW, CLOSED, CHECKING, NOT_CHECKED }

    public enum Mark { DRAWABLE, LETTER, CALL }

    public static final class Sign {
        public final String id;          // canonical key or null for unknown sites
        public final String drawable;    // nullable; one of the site_* drawables, see packaging/icon/services.py
        public final String glyph;       // short monogram for LETTER/fallback
        public final int fillDark;
        public final int fillLight;
        public final int fgColor;
        public final Mark mark;

        Sign(String id, String drawable, String glyph, int fillDark, int fillLight, int fgColor, Mark mark) {
            this.id = id;
            this.drawable = drawable;
            this.glyph = glyph;
            this.fillDark = fillDark;
            this.fillLight = fillLight;
            this.fgColor = fgColor;
            this.mark = mark;
        }

        public static Sign of(String idOrHostOrName) {
            String raw = idOrHostOrName == null ? "" : idOrHostOrName.trim();
            String key = normalize(raw);
            switch (key) {
                case "youtube":
                case "youtube.com":
                case "youtu.be":
                    return new Sign("youtube", "site_youtube", "YT", 0xFFFF2E2E, 0xFFFF2E2E, 0xFFFFFFFF, Mark.DRAWABLE);
                case "instagram":
                case "instagram.com":
                    return new Sign("instagram", "site_instagram", "IG", 0xFFD6298F, 0xFFD6298F, 0xFFFFFFFF, Mark.DRAWABLE);
                case "x":
                case "x.com":
                case "twitter.com":
                    return new Sign("x", "site_x", "X", 0xFF05070A, 0xFF05070A, 0xFFFFFFFF, Mark.DRAWABLE);
                case "chatgpt":
                case "chatgpt.com":
                case "openai.com":
                    return new Sign("chatgpt", "site_chatgpt", "AI", 0xFF10A37F, 0xFF10A37F, 0xFFFFFFFF, Mark.DRAWABLE);
                case "tiktok":
                case "tiktok.com":
                    return new Sign("tiktok", "site_tiktok", "T", 0xFF171C24, 0xFF1D2430, 0xFFFFFFFF, Mark.DRAWABLE);
                case "facebook":
                case "facebook.com":
                case "fb.com":
                    return new Sign("facebook", "site_facebook", "f", 0xFF1877F2, 0xFF1465CC, 0xFFFFFFFF, Mark.DRAWABLE);
                case "telegram":
                case "telegram.org":
                case "t.me":
                    return new Sign("telegram", "site_telegram", "Tg", 0xFF1F96D1, 0xFF1279AD, 0xFFFFFFFF, Mark.DRAWABLE);
                case "whatsapp":
                case "whatsapp.com":
                case "wa.me":
                    return new Sign("whatsapp", "site_whatsapp", "W", 0xFF1D9E52, 0xFF137D3E, 0xFFFFFFFF, Mark.DRAWABLE);
                case "discord":
                case "discord.com":
                case "discord.gg":
                    return new Sign("discord", "site_discord", "D", 0xFF5865F2, 0xFF4752C4, 0xFFFFFFFF, Mark.DRAWABLE);
                case "claude":
                case "claude.ai":
                    return new Sign("claude", "site_claude", "C", 0xFFC45E37, 0xFFA84925, 0xFFFFFFFF, Mark.DRAWABLE);
                case "gemini":
                case "gemini.google.com":
                    return new Sign("gemini", "site_gemini", "G", 0xFF3B6CF5, 0xFF2855CC, 0xFFFFFFFF, Mark.DRAWABLE);
                case "copilot":
                case "copilot.microsoft.com":
                    return new Sign("copilot", "site_copilot", "Co", 0xFF2563EB, 0xFF1D4ED8, 0xFFFFFFFF, Mark.DRAWABLE);
                case "grok":
                case "grok.com":
                    return new Sign("grok", "site_grok", "Gr", 0xFF2B3645, 0xFF1F2937, 0xFFFFFFFF, Mark.DRAWABLE);
                case "perplexity":
                case "perplexity.ai":
                    return new Sign("perplexity", "site_perplexity", "P", 0xFF1B7F8E, 0xFF146673, 0xFFFFFFFF, Mark.DRAWABLE);
                case "deepseek":
                case "deepseek.com":
                    return new Sign("deepseek", "site_deepseek", "DS", 0xFF4355E8, 0xFF3343C4, 0xFFFFFFFF, Mark.DRAWABLE);
                case "midjourney":
                case "midjourney.com":
                    return new Sign("midjourney", "site_midjourney", "M", 0xFF6D42C7, 0xFF5832A6, 0xFFFFFFFF, Mark.DRAWABLE);
                case "mistral":
                case "mistral.ai":
                    return new Sign("mistral", "site_mistral", "Mi", 0xFFC95D12, 0xFFA3470A, 0xFFFFFFFF, Mark.DRAWABLE);
                case "games":
                case "calls":
                    return new Sign("games", null, "G", 0xFF0E7490, 0xFF0B5C73, 0xFFFFFFFF, Mark.CALL);
                default:
                    return fallback(key.isEmpty() ? raw : key);
            }
        }

        private static String normalize(String input) {
            String value = input.toLowerCase(Locale.ROOT);
            int scheme = value.indexOf("://");
            if (scheme >= 0) value = value.substring(scheme + 3);
            int slash = value.indexOf('/');
            if (slash >= 0) value = value.substring(0, slash);
            int query = value.indexOf('?');
            if (query >= 0) value = value.substring(0, query);
            int hash = value.indexOf('#');
            if (hash >= 0) value = value.substring(0, hash);
            while (value.startsWith("www.") || value.startsWith("m.") || value.startsWith("web.")) {
                if (value.startsWith("www.")) value = value.substring(4);
                else if (value.startsWith("m.")) value = value.substring(2);
                else value = value.substring(4);
            }
            return value.trim();
        }

        private static final int[] PALETTE_DARK = {
            0xFF0F766E, 0xFF1D4ED8, 0xFF6D28D9, 0xFFBE185D,
            0xFFB45309, 0xFF15803D, 0xFF334155, 0xFF0369A1
        };
        private static final int[] PALETTE_LIGHT = {
            0xFF0D635C, 0xFF1E40AF, 0xFF5B21B6, 0xFF9D174D,
            0xFF92400E, 0xFF166534, 0xFF334155, 0xFF075985
        };

        private static Sign fallback(String text) {
            String glyph = "?";
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                if (Character.isLetterOrDigit(c)) {
                    glyph = String.valueOf(Character.toUpperCase(c));
                    break;
                }
            }
            int hash = 0;
            for (int i = 0; i < text.length(); i++) hash = hash * 31 + text.charAt(i);
            int index = (hash & 0x7FFFFFFF) % PALETTE_DARK.length;
            return new Sign(null, null, glyph, PALETTE_DARK[index], PALETTE_LIGHT[index], 0xFFFFFFFF, Mark.LETTER);
        }
    }

    public static final class Summary {
        public final int opened;
        public final int checked;
        public final int total;
        public final boolean asking;

        public Summary(int opened, int checked, int total, boolean asking) {
            this.opened = opened;
            this.checked = checked;
            this.total = total;
            this.asking = asking;
        }

        public String text() {
            if (total <= 0) return "";
            if (checked == 0) return asking ? Lang.t("polish_checking") : "";
            return Lang.t("polish_opens_summary", opened, total);
        }
    }

    private ServiceFace() { }

    public static Badge badge(Services.Answer answer, boolean asking) {
        if (answer == null) return asking ? Badge.CHECKING : Badge.NOT_CHECKED;
        switch (answer) {
            case WORKS: return Badge.OPENED;
            case HUMAN: return Badge.SLOW;
            default: return Badge.CLOSED;
        }
    }

    public static Badge badgeForCalls(Calls.Level level, boolean measuring) {
        if (measuring) return Badge.CHECKING;
        if (level == null) return Badge.NOT_CHECKED;
        switch (level) {
            case GOOD:
            case CALLS: return Badge.OPENED;
            case SLOW: return Badge.SLOW;
            default: return Badge.CLOSED;
        }
    }

    public static Badge badgeForSite(boolean opens, String code) {
        if (opens) return Badge.OPENED;
        if ("site_rate_limited".equals(code) || "unknown".equals(code)) return Badge.SLOW;
        return Badge.CLOSED;
    }

    public static String statusText(Services.Answer answer, boolean asking) {
        if (answer != null) return answer.text();
        if (asking) return Lang.t("polish_checking");
        return Lang.t("check_not_yet");
    }

    public static Summary summarize(List<Services.Row> rows, boolean asking) {
        if (rows == null || rows.isEmpty()) return new Summary(0, 0, 0, asking);
        int opened = 0, checked = 0;
        for (Services.Row row : rows) {
            if (row != null && row.answer != null) {
                checked++;
                if (row.answer == Services.Answer.WORKS) opened++;
            }
        }
        return new Summary(opened, checked, rows.size(), asking);
    }
}
