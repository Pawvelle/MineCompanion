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
            true, 0x65000000, 0xFC1C1C1D, 0xFF1C1C1D,
            0xFF252526, 0xFF323233, 0xFF555557, 0xFF343435, 0xFF404042,
            0xFFF3F3F2, 0xFFC2C2C4, 0xFF9C9CA0,
            0xFFF3F3F2, 0xFF353536, 0xFF202021,
            0xFFFFADC7, 0xFFD6BC8E, 0xFFEBA79D,
            0xFF323233, 0xFF252526, 0xFF292928, 0xFF494641
    );

    public static final McTheme LIGHT = new McTheme(
            false, 0x55000000, 0xFDFDFDFD, 0xFFFDFDFD,
            0xFFF6F6F6, 0xFFEDEDEE, 0xFFB6B6B8, 0xFFE8E8E8, 0xFFD9D9DB,
            0xFF202021, 0xFF555558, 0xFF6A6A6E,
            0xFF212122, 0xFFE9E9EA, 0xFFFFFFFF,
            0xFFB04770, 0xFF88632A, 0xFFAA493F,
            0xFFEFEFF0, 0xFFF6F6F6, 0xFFF6F5F3, 0xFFE5E1DB
    );

    public static McTheme of(ThemeMode mode) {
        return mode == ThemeMode.LIGHT ? LIGHT : DARK;
    }

    public int withAlpha(int argb, float alpha01) {
        int a = Math.max(0, Math.min(255, Math.round(((argb >>> 24) & 0xFF) * alpha01)));
        return (a << 24) | (argb & 0x00FFFFFF);
    }
}
