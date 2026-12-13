package com.minecompanion.client.mc;

import com.minecompanion.client.mc.SkinFiles.Binding;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Base64;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import static org.junit.jupiter.api.Assertions.*;

class SkinFilesTest {
    private static final Binding BINDING = new Binding("session", "pid/world", 54321);

    private static void bind(Path root) throws IOException {
        Files.writeString(root.resolve("skin-session.json"),
                "{\"session\":\"session\",\"world\":\"pid/world\",\"port\":54321}");
    }

    @Test
    void bindingIsScopedAndExpires(@TempDir Path root) throws Exception {
        assertNull(SkinFiles.load(root, BINDING));
        bind(root);
        assertNull(SkinFiles.load(root, new Binding("other", "pid/world", 54321)));
        assertNull(SkinFiles.load(root, new Binding("session", "pid/world", 54322)));
        assertNull(SkinFiles.load(root, new Binding("session", "pid/other", 54321)));
        assertNull(SkinFiles.load(root, new Binding("session", "other/world", 54321)));
        assertEquals(SkinFiles.DEFAULT, SkinFiles.load(root, BINDING));
        assertTrue(SkinFiles.DEFAULT.slim());
        Files.delete(root.resolve("skin-session.json"));
        assertNull(SkinFiles.load(root, BINDING));
    }

    @Test
    void invalidOrOversizedDataFallsBackWithoutFollowingLinks(@TempDir Path root) throws Exception {
        bind(root);
        Path file = root.resolve("companion-skin.json");
        for (var raw : new String[]{"null", "{", "[]", "{\"model\":\"other\"}",
                " ".repeat(32769) + "{\"model\":\"classic\"}"}) {
            Files.writeString(file, raw);
            assertEquals(SkinFiles.DEFAULT, SkinFiles.load(root, BINDING));
        }
        Path original = Files.move(file, root.resolve("other"));
        Files.writeString(original, "{\"model\":\"classic\"}");
        if (!System.getProperty("os.name").startsWith("Windows")) {
            Files.createSymbolicLink(file, original);
            assertEquals(SkinFiles.DEFAULT, SkinFiles.load(root, BINDING));
        }
    }

    @Test
    void nativeDecoderOnlyReceivesCompleteBoundedRgbaSheets(@TempDir Path root) throws Exception {
        bind(root);
        var file = root.resolve("companion-skin.json");
        for (var name : new String[]{"slim", "classic"}) {
            var resource = "/assets/minecompanion_client/textures/entity/companion_" + name + ".png";
            byte[] data;
            try (var stream = getClass().getResourceAsStream(resource)) {
                assertNotNull(stream);
                data = stream.readAllBytes();
            }
            String encoded = Base64.getEncoder().encodeToString(data);
            Files.writeString(file, "{\"model\":\"" + name + "\",\"png\":\"" + encoded + "\"}");
            var value = SkinFiles.load(root, BINDING);
            assertEquals(name.equals("slim"), value.slim());
            assertArrayEquals(data, SkinFiles.pixels(value.png()));
            for (int pos : new int[]{0, 19, 23, 25, 35, data.length - 1}) {
                byte[] changed = data.clone();
                changed[pos] ^= 1;
                assertThrows(IOException.class,
                        () -> SkinFiles.pixels(Base64.getEncoder().encodeToString(changed)));
            }
            byte[] cut = Arrays.copyOf(data, data.length - 12);
            assertThrows(IOException.class, () -> SkinFiles.pixels(Base64.getEncoder().encodeToString(cut)));
        }
    }
}
