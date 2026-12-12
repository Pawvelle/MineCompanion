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
            true, 0x68090C0B, 0xFB1A1C1D, 0xFF1A1C1D,
            0xFF242728, 0xFF303434, 0xFF59605D, 0xFF323637, 0xFF424745,
            0xFFF1F3F1, 0xFFBBC4C0, 0xFF9CA5A1,
            0xFFBDE9BB, 0xFF334438, 0xFF16291B,
            0xFFA6D8AA, 0xFFECC689, 0xFFFFABA2,
            0xFF34483C, 0xFF242728, 0xFF332F26, 0xFF66563F
    );

    public static final McTheme LIGHT = new McTheme(
            false, 0x530F1513, 0xFCF9FAF7, 0xFFF9FAF7,
            0xFFEEF0ED, 0xFFE4E8E4, 0xFFB0BCB4, 0xFFDFE5DF, 0xFFCAD4CA,
            0xFF18231E, 0xFF44554B, 0xFF647269,
            0xFF275E42, 0xFFD8E9D9, 0xFFFFFFFF,
            0xFF276445, 0xFF855313, 0xFFAD3931,
            0xFFDDECDD, 0xFFEDF1EC, 0xFFFBF2DF, 0xFFDAC9AC
    );

    public static McTheme of(ThemeMode mode) {
        return mode == ThemeMode.LIGHT ? LIGHT : DARK;
    }

    public int withAlpha(int argb, float alpha01) {
        int a = Math.max(0, Math.min(255, Math.round(((argb >>> 24) & 0xFF) * alpha01)));
        return (a << 24) | (argb & 0x00FFFFFF);
    }
}
