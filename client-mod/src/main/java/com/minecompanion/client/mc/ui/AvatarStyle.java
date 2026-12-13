package com.minecompanion.client.mc.ui;

import com.google.gson.JsonParser;
import com.minecompanion.client.core.CredentialFile;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;

/** Read the optional, display-only choice once per chat opening, never per frame. */
public enum AvatarStyle {
    MARK, PLAYER;

    public static AvatarStyle current() {
        return read(CredentialFile.defaultActiveClientFile().resolveSibling("appearance.json"));
    }

    public static AvatarStyle read(Path path) {
        try {
            if (!Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS) || Files.size(path) > 4096) {
                return MARK;
            }
            var value = JsonParser.parseString(Files.readString(path)).getAsJsonObject().get("game_skin");
            if (value != null && value.isJsonPrimitive() && value.getAsJsonPrimitive().isBoolean()
                    && value.getAsBoolean()) {
                return PLAYER;
            }
        } catch (IOException | RuntimeException ignored) {
            // A missing or malformed preference must never prevent opening chat.
        }
        return MARK;
    }
}
