package com.minecompanion.client.mc.ui;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.PlayerFaceExtractor;
import net.minecraft.client.multiplayer.ClientPacketListener;
import net.minecraft.client.multiplayer.PlayerInfo;

/**
 * Shared Minecraft 26.1 drawing helpers for rounded panels, pills, buttons, toggles,
 * status dots, and companion avatars.
 */
public final class UiDraw {
    private static final String[] MARK = {
        "    lllllllllll ", "   lllhhllhhllls", "  llllllllllllss", " ggggggggggggsss",
        "gggggggggggggsss", "ggggggwwgggggsss", "wwggwwwwwwwggssa", "wwwwwwwwwwwwwaaa",
        "wwwddwwwddwwwaaa", "wwwddwwwddwwwaaa", "wwwddwwwddwwwaaa", "wwwwwwwwwwwwwaa ",
        "wwwwwwwwwwwwwa  ", " wwwwwwwwwww    ", "  www           ", "  ww            "
    };

    private UiDraw() {}

    public static void drawText(
            GuiGraphicsExtractor g,
            Font font,
            String text,
            int x,
            int y,
            int argb,
            boolean shadow
    ) {
        if (text == null || text.isEmpty()) {
            return;
        }
        // Guard against Minecraft font renderer bug where alpha < 4 renders at full opacity.
        if (((argb >>> 24) & 0xFF) < 8) {
            return;
        }
        g.text(font, text, x, y, argb, shadow);
    }

    public static void fillRoundedRect(
            GuiGraphicsExtractor g,
            int x,
            int y,
            int w,
            int h,
            int radius,
            int argb
    ) {
        if (w <= 0 || h <= 0 || ((argb >>> 24) & 0xFF) == 0) {
            return;
        }
        int r = Math.max(0, Math.min(radius, Math.min(w, h) / 2));
        if (r == 0) {
            g.fill(x, y, x + w, y + h, argb);
            return;
        }
        // Central horizontal band
        g.fill(x, y + r, x + w, y + h - r, argb);
        // Top and bottom rounded scan rows
        for (int dy = 0; dy < r; dy++) {
            double dist = r - dy - 0.5;
            int inset = r - (int) Math.floor(Math.sqrt(Math.max(0.0, r * r - dist * dist)) + 0.35);
            inset = Math.max(0, Math.min(r, inset));
            g.fill(x + inset, y + dy, x + w - inset, y + dy + 1, argb);
            g.fill(x + inset, y + h - 1 - dy, x + w - inset, y + h - dy, argb);
        }
    }

    public static void outlineRoundedRect(
            GuiGraphicsExtractor g,
            int x,
            int y,
            int w,
            int h,
            int radius,
            int argb
    ) {
        if (w <= 1 || h <= 1 || ((argb >>> 24) & 0xFF) == 0) {
            return;
        }
        int r = Math.max(0, Math.min(radius, Math.min(w, h) / 2));
        if (r == 0) {
            g.fill(x, y, x + w, y + 1, argb);
            g.fill(x, y + h - 1, x + w, y + h, argb);
            g.fill(x, y + 1, x + 1, y + h - 1, argb);
            g.fill(x + w - 1, y + 1, x + w, y + h - 1, argb);
            return;
        }
        g.fill(x, y + r, x + 1, y + h - r, argb);
        g.fill(x + w - 1, y + r, x + w, y + h - r, argb);
        int prevInset = r;
        for (int dy = 0; dy < r; dy++) {
            double dist = r - dy - 0.5;
            int inset = r - (int) Math.floor(Math.sqrt(Math.max(0.0, r * r - dist * dist)) + 0.35);
            inset = Math.max(0, Math.min(r, inset));
            if (dy == 0) {
                g.fill(x + inset, y, x + w - inset, y + 1, argb);
                g.fill(x + inset, y + h - 1, x + w - inset, y + h, argb);
            } else {
                int span = Math.max(1, prevInset - inset);
                g.fill(x + inset, y + dy, x + inset + span, y + dy + 1, argb);
                g.fill(x + w - inset - span, y + dy, x + w - inset, y + dy + 1, argb);
                g.fill(x + inset, y + h - 1 - dy, x + inset + span, y + h - dy, argb);
                g.fill(x + w - inset - span, y + h - 1 - dy, x + w - inset, y + h - dy, argb);
            }
            prevInset = inset;
        }
    }

    public static void drawCard(
            GuiGraphicsExtractor g,
            int x,
            int y,
            int w,
            int h,
            int radius,
            int fillArgb,
            int borderArgb
    ) {
        fillRoundedRect(g, x, y, w, h, radius, fillArgb);
        outlineRoundedRect(g, x, y, w, h, radius, borderArgb);
    }

    public static void drawButton(
            GuiGraphicsExtractor g,
            Font font,
            int x,
            int y,
            int w,
            int h,
            String label,
            boolean hovered,
            boolean enabled,
            int fillArgb,
            int borderArgb,
            int textArgb
    ) {
        int bg = !enabled ? withMulAlpha(fillArgb, 0.45f)
                : (hovered ? brighten(fillArgb, 18) : fillArgb);
        int fg = !enabled ? withMulAlpha(textArgb, 0.50f) : textArgb;
        fillRoundedRect(g, x, y, w, h, 4, bg);
        if (((borderArgb >>> 24) & 0xFF) > 0) {
            outlineRoundedRect(g, x, y, w, h, 4, borderArgb);
        }
        int tw = font.width(label);
        int tx = x + Math.max(4, (w - tw) / 2);
        int ty = y + (h - 8) / 2;
        drawText(g, font, label, tx, ty, fg, false);
    }

    public static void drawToggle(
            GuiGraphicsExtractor g,
            int x,
            int y,
            boolean on,
            boolean hovered,
            McTheme theme
    ) {
        int w = 24;
        int h = 12;
        int track = on ? theme.accent() : (hovered ? theme.s3() : theme.s2());
        fillRoundedRect(g, x, y, w, h, 6, track);
        if (!on) {
            outlineRoundedRect(g, x, y, w, h, 6, theme.hair());
        }
        int knobX = on ? x + w - 10 : x + 2;
        int knobColor = on ? theme.onAccent() : theme.text();
        fillRoundedRect(g, knobX, y + 2, 8, 8, 4, knobColor);
    }

    public static void drawStatusDot(GuiGraphicsExtractor g, int cx, int cy, int size, int argb) {
        int r = size / 2;
        fillRoundedRect(g, cx - r, cy - r, size, size, r, argb);
    }

    public static void drawProgressBar(
            GuiGraphicsExtractor g,
            int x,
            int y,
            int w,
            int h,
            double value,
            double max,
            int trackArgb,
            int fillArgb
    ) {
        fillRoundedRect(g, x, y, w, h, h / 2, trackArgb);
        double ratio = max <= 0 ? 0.0 : Math.max(0.0, Math.min(1.0, value / max));
        int fillW = (int) Math.round(w * ratio);
        if (fillW > 0) {
            fillRoundedRect(g, x, y, Math.max(h, Math.min(w, fillW)), h, h / 2, fillArgb);
        }
    }

    public static void drawCompanionAvatar(
            GuiGraphicsExtractor g,
            Minecraft mc,
            Font font,
            String companionName,
            int x,
            int y,
            int size,
            McTheme theme
    ) {
        PlayerInfo botInfo = findPlayerInfo(mc, companionName);
        if (botInfo != null) {
            PlayerFaceExtractor.extractRenderState(g, botInfo.getSkin(), x, y, size);
            outlineRoundedRect(g, x, y, size, size, 2, theme.outline());
            return;
        }
        drawMark(g, x, y, size);
    }

    /** Pixel-sized variant of the launcher speech block. No skin or network required. */
    public static void drawMark(GuiGraphicsExtractor g, int x, int y, int size) {
        int u = Math.max(1, size / 16);
        int left = x + (size - 16 * u) / 2;
        int top = y + (size - 16 * u) / 2;
        for (int row = 0; row < MARK.length; row++) {
            for (int col = 0; col < 16;) {
                char tone = MARK[row].charAt(col);
                int end = col + 1;
                while (end < 16 && MARK[row].charAt(end) == tone) end++;
                int color = switch (tone) {
                    case 'l' -> 0xFFB7ECAB;
                    case 'h' -> 0xFFE6FFD4;
                    case 'g' -> 0xFF88D18D;
                    case 's' -> 0xFF6BB882;
                    case 'a' -> 0xFF9AC1AA;
                    case 'w' -> 0xFFE5F2DE;
                    case 'd' -> 0xFF19372F;
                    default -> 0;
                };
                if (color != 0) {
                    g.fill(left + col * u, top + row * u, left + end * u, top + (row + 1) * u, color);
                }
                col = end;
            }
        }
    }

    private static PlayerInfo findPlayerInfo(Minecraft mc, String username) {
        if (mc == null || username == null || username.isBlank()) {
            return null;
        }
        ClientPacketListener conn = mc.getConnection();
        if (conn == null) {
            return null;
        }
        for (PlayerInfo info : conn.getOnlinePlayers()) {
            if (info.getProfile() != null && username.equalsIgnoreCase(info.getProfile().name())) {
                return info;
            }
        }
        return null;
    }

    public static boolean hit(double mx, double my, int x, int y, int w, int h) {
        return mx >= x && mx < x + w && my >= y && my < y + h;
    }

    private static int brighten(int argb, int delta) {
        int a = (argb >>> 24) & 0xFF;
        int r = Math.min(255, ((argb >>> 16) & 0xFF) + delta);
        int g = Math.min(255, ((argb >>> 8) & 0xFF) + delta);
        int b = Math.min(255, (argb & 0xFF) + delta);
        return (a << 24) | (r << 16) | (g << 8) | b;
    }

    private static int withMulAlpha(int argb, float factor) {
        int a = Math.max(0, Math.min(255, Math.round(((argb >>> 24) & 0xFF) * factor)));
        return (a << 24) | (argb & 0x00FFFFFF);
    }
}
