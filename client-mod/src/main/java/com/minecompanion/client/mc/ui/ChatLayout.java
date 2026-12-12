package com.minecompanion.client.mc.ui;

import com.minecompanion.client.core.ClientPreferences.ScaleMode;

/** Dimensions are Minecraft GUI units, independent of the physical pixel ratio. */
public record ChatLayout(int width, int height, int sideWidth, boolean detailsOnly) {
    public static final int HEADER = 36;
    public static final int COMPOSER = 42;
    private static final int TWO_COLUMNS = 490;

    public static ChatLayout measure(int screenW, int screenH, ScaleMode scale,
                                     boolean collapsed, boolean narrowDetails) {
        int maxW = switch (scale) {
            case COMPACT -> 520;
            case STANDARD -> 640;
            case COMFORTABLE -> 760;
            case AUTO -> 680;
        };
        int maxH = switch (scale) {
            case COMPACT -> 300;
            case STANDARD -> 360;
            case COMFORTABLE -> 440;
            case AUTO -> 390;
        };
        int w = Math.min(maxW, screenW - (screenW < 540 ? 16 : 40));
        int h = Math.min(maxH, screenH - (screenH < 320 ? 16 : 40));
        boolean narrow = w < TWO_COLUMNS;
        int side = narrow ? (narrowDetails ? w : 0)
                : (collapsed ? 0 : Math.clamp(w / 3, 190, 212));
        return new ChatLayout(w, h, side, narrow && narrowDetails);
    }

    public boolean narrow() { return width < TWO_COLUMNS; }
    public int chatWidth() { return width - sideWidth; }

    public int contentWidth() { return Math.min(514, chatWidth()); }

    /** Reserve space beside either role for the copy affordance. */
    public int maxBubbleWidth(boolean player, int copyWidth) {
        int textArea = contentWidth() - 32 - copyWidth - 6;
        return Math.min(player ? contentWidth() * 3 / 4 : 390, textArea - (player ? 0 : 22));
    }

    public static boolean accessible(int y, int h, int top, int height) {
        return y >= top && y + h <= top + height;
    }
}
