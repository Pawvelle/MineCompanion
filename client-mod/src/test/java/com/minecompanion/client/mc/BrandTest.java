package com.minecompanion.client.mc;

import com.minecompanion.client.core.ClientPreferences.ScaleMode;
import com.minecompanion.client.mc.ui.AvatarStyle;
import com.minecompanion.client.mc.ui.ChatLayout;
import com.minecompanion.client.mc.ui.McTheme;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import javax.imageio.ImageIO;

import static org.junit.jupiter.api.Assertions.*;

class BrandTest {
    @Test
    void invalidOrAbsentPreferencesAlwaysUseTheBundledMark(@TempDir Path root) throws Exception {
        Path path = root.resolve("appearance.json");
        assertEquals(AvatarStyle.MARK, AvatarStyle.read(path));
        for (String raw : new String[]{"{", "null", "{}", "{\"game_skin\":\"true\"}",
                "{\"game_skin\":false}", " ".repeat(4096) + "{\"game_skin\":true}"}) {
            Files.writeString(path, raw);
            assertEquals(AvatarStyle.MARK, AvatarStyle.read(path));
        }
        Files.writeString(path, "{\"theme\":\"light\",\"game_skin\":true}");
        assertEquals(AvatarStyle.PLAYER, AvatarStyle.read(path));
    }

    @Test
    void avatarsAndControlsHaveTransparentBackgroundsAndExpectedBounds() throws Exception {
        String root = "/assets/minecompanion_client/textures/gui/";
        for (String name : new String[]{"companion_dark", "companion_dark_small", "companion_light",
                "companion_light_small", "controls"}) {
            try (var stream = getClass().getResourceAsStream(root + name + ".png")) {
                assertNotNull(stream);
                var image = ImageIO.read(stream);
                int height = name.endsWith("_small") || name.equals("controls") ? 64 : 128;
                assertEquals(height, image.getHeight());
                assertEquals(name.equals("controls") ? 384 : height, image.getWidth());
                assertEquals(0, image.getRGB(0, 0) >>> 24);
                for (int col = 0; col < image.getWidth(); col += height) {
                    int count = 0;
                    for (int y = 0; y < height; y++) {
                        for (int x = col; x < col + height; x++) {
                            if ((image.getRGB(x, y) >>> 24) > 128) count++;
                        }
                    }
                    assertTrue(count > 100 && count < height * height / 2);
                }
            }
        }
    }

    @Test
    void bothAvatarSizesUseTheSameRoseAsTheirStatusIndicator() throws Exception {
        for (var theme : new McTheme[]{McTheme.DARK, McTheme.LIGHT}) {
            assertEquals(theme.dark() ? 0xFFFFADC7 : 0xFFB04770, theme.ok());
            assertNotEquals(theme.err(), theme.ok());
            for (var suffix : new String[]{"", "_small"}) {
                String path = "/assets/minecompanion_client/textures/gui/companion_"
                        + (theme.dark() ? "dark" : "light") + suffix + ".png";
                try (var stream = getClass().getResourceAsStream(path)) {
                    assertNotNull(stream);
                    var image = ImageIO.read(stream);
                    int rose = 0;
                    for (int y = 0; y < image.getHeight(); y++) {
                        for (int x = image.getWidth() / 2; x < image.getWidth(); x++) {
                            if (image.getRGB(x, y) == theme.ok()) rose++;
                        }
                    }
                    assertTrue(rose > 0, "missing rose barrette on " + path);
                }
            }
        }
    }

    @Test
    void readableColumnStillFitsBetweenSidebarAndPanelEdge() {
        for (var scale : ScaleMode.values()) {
            for (int width : new int[]{320, 506, 640, 1280}) {
                for (boolean collapsed : new boolean[]{true, false}) {
                    var layout = ChatLayout.measure(width, 420, scale, collapsed, false);
                    assertTrue(layout.contentWidth() <= 514);
                    assertTrue(layout.contentWidth() + layout.sideWidth() <= layout.width());
                    assertTrue(layout.maxBubbleWidth(false, 40) + 94 <= layout.contentWidth());
                }
            }
        }
    }
}
