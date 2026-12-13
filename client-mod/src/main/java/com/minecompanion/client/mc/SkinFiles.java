package com.minecompanion.client.mc;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.Base64;
import java.util.zip.CRC32;

/** Local-only display preferences. No URLs, filenames or credentials in a skin. */
final class SkinFiles {
    record Binding(String session, String world, int port) {}
    record Choice(boolean slim, String png) {}
    static final Choice DEFAULT = new Choice(true, null);

    private static JsonObject read(Path path, int limit) throws IOException {
        if (!Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) throw new IOException();
        try (var stream = Files.newInputStream(path, LinkOption.NOFOLLOW_LINKS)) {
            byte[] bytes = stream.readNBytes(limit + 1);
            if (bytes.length > limit) throw new IOException();
            return JsonParser.parseString(new String(bytes, StandardCharsets.UTF_8)).getAsJsonObject();
        }
    }

    // A missing or stale session must never select an unrelated player. A broken
    // preference in a verified session can safely fall back to the bundled skin.
    static Choice load(Path home, Binding expected) {
        try {
            var live = read(home.resolve("skin-session.json"), 1024);
            String world = live.get("world").getAsString();
            if (expected.session().isBlank() || !expected.session().equals(live.get("session").getAsString())
                    || (!world.isEmpty() && !expected.world().equals(world))
                    || expected.port() <= 0 || expected.port() != live.get("port").getAsInt()) return null;
        } catch (IOException | RuntimeException invalid) {
            return null;
        }
        try {
            var value = read(home.resolve("companion-skin.json"), 32768);
            var model = value.get("model").getAsString();
            if (!model.equals("classic") && !model.equals("slim")) return DEFAULT;
            String png = value.has("png") ? value.get("png").getAsString() : null;
            return new Choice(model.equals("slim"), png);
        } catch (IOException | RuntimeException invalid) {
            return DEFAULT;
        }
    }

    // The launcher re-encodes every import as 8-bit RGBA. Check the bounded
    // container and every chunk before passing any user data to the native decoder.
    static byte[] pixels(String encoded) throws IOException {
        byte[] bytes = Base64.getDecoder().decode(encoded);
        var data = ByteBuffer.wrap(bytes);
        if (bytes.length < 57 || data.getLong() != 0x89504E470D0A1A0AL
                || data.getInt(8) != 13 || data.getInt(12) != 0x49484452
                || data.getInt(16) != 64 || data.getInt(20) != 64
                || data.getShort(24) != 0x0806 || data.getShort(26) != 0 || data.get(28) != 0) {
            throw new IOException();
        }
        boolean payload = false;
        while (data.remaining() >= 12) {
            int length = data.getInt();
            int start = data.position();
            int type = data.getInt();
            if (length < 0 || length > data.remaining() - 4) throw new IOException();
            CRC32 crc = new CRC32();
            crc.update(bytes, start, 4 + length);
            data.position(start + 4 + length);
            if (data.getInt() != (int) crc.getValue()) throw new IOException();
            if (type == 0x49454E44 && !data.hasRemaining() && length == 0 && payload) return bytes;
            if (type == 0x49444154) payload = true;
            else if (start != 12 && type != 0x70485973) throw new IOException(); // Qt pHYs
        }
        throw new IOException();
    }
}
