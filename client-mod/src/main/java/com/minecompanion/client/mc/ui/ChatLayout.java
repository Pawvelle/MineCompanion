package com.minecompanion.client.mc.ui;

import com.minecompanion.client.core.ClientPreferences.ScaleMode;

/** Dimensions are Minecraft GUI units, independent of the physical pixel ratio. */
public record ChatLayout(int width, int height, int sideWidth, boolean detailsOnly) {
    public static final int HEADER = 36;
    public static final int COMPOSER = 42;
    private static final int TWO_COLUMNS = 490;

    public static ChatLayout measure(int screenW, int screenH, ScaleMode scale,
                                     boolean collapsed, boolean narrowDetails) {
        // Minecraft's GUI scale can leave only 320 x 240 logical pixels.
        // Leave a view of the world on every edge, including at high GUI scales.
        int w = switch (scale) {
            case COMPACT -> dimension(screenW, 54, 232, 456);
            case STANDARD -> dimension(screenW, 65, 252, 600);
            case COMFORTABLE -> dimension(screenW, 73, 272, 710);
            case AUTO -> dimension(screenW, 60, 244, 550);
        };
        int h = switch (scale) {
            case COMPACT -> dimension(screenH, 60, 166, 270);
            case STANDARD -> dimension(screenH, 72, 180, 350);
            case COMFORTABLE -> dimension(screenH, 80, 192, 420);
            case AUTO -> dimension(screenH, 68, 176, 320);
        };
        boolean narrow = w < TWO_COLUMNS;
        int side = narrow ? (narrowDetails ? w : 0)
                : (collapsed ? 0 : Math.clamp(w / 3, 190, 212));
        return new ChatLayout(w, h, side, narrow && narrowDetails);
    }

    private static int dimension(int available, int percent, int minimum, int maximum) {
        return Math.min(available - 16, Math.clamp(available * percent / 100, minimum, maximum));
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
