package com.minecompanion.client.mc.ui;

import com.minecompanion.client.core.ClientPreferences.ThemeMode;

/**
 * Low-saturation modern color palette inspired by clean layered desktop chat workspaces.
 * All colors are explicit 32-bit ARGB integers.
 */
public record McTheme(
        boolean dark,
        int scrim,
        int panelBg,
        int panelSolid,
        int s1,
        int s2,
        int s3,
        int hair,
        int outline,
        int text,
        int text2,
        int text3,
        int accent,
        int accentSoft,
        int onAccent,
        int ok,
        int waiting,
        int err,
        int playerBubble,
        int companionBubble,
        int helpCardBg,
        int helpCardBorder
) {
    public static final McTheme DARK = new McTheme(
            true,
            0x66000000,
            0xF01C1C1F,
            0xFF1C1C1F,
            0x12FFFFFF,
            0x1DFFFFFF,
            0x2EFFFFFF,
            0x1AFFFFFF,
            0x20FFFFFF,
            0xFFF3F3F5,
            0xFFA6A6B0,
            0xFF70707A,
            0xFF2F80ED,
            0x2E2F80ED,
            0xFFFFFFFF,
            0xFF32D74B,
            0xFFFF9F0A,
            0xFFFF453A,
            0xFF254C82,
            0xFF26272C,
            0x28FF9F0A,
            0x80FF9F0A
    );

    public static final McTheme LIGHT = new McTheme(
            false,
            0x44000000,
            0xF2F7F7FA,
            0xFFF7F7FA,
            0x0C000000,
            0x15000000,
            0x24000000,
            0x18000000,
            0x1E000000,
            0xFF121216,
            0xFF5D5D66,
            0xFF8C8C96,
            0xFF0A84FF,
            0x240A84FF,
            0xFFFFFFFF,
            0xFF28B446,
            0xFFE68600,
            0xFFE53935,
            0xFF1A73E8,
            0xFFE9EBEF,
            0x22E68600,
            0x88E68600
    );

    public static McTheme of(ThemeMode mode) {
        return mode == ThemeMode.LIGHT ? LIGHT : DARK;
    }

    public int withAlpha(int argb, float alpha01) {
        int a = Math.max(0, Math.min(255, Math.round(((argb >>> 24) & 0xFF) * alpha01)));
        return (a << 24) | (argb & 0x00FFFFFF);
    }
}
