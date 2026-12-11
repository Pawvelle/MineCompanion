package com.minecompanion.client.core;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonSyntaxException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * Local UI and connection preferences stored under the Minecraft config directory.
 * Never stores bearer tokens or session identifiers.
 */
public final class ClientPreferences {
    public enum ThemeMode {
        DARK,
        LIGHT
    }

    public enum ScaleMode {
        AUTO("自动"),
        COMPACT("紧凑"),
        STANDARD("标准"),
        COMFORTABLE("宽松");

        private final String label;

        ScaleMode(String label) {
            this.label = label;
        }

        public String label() {
            return label;
        }

        public ScaleMode next() {
            ScaleMode[] all = values();
            return all[(ordinal() + 1) % all.length];
        }
    }

    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();

    private String credentialPath = "";
    private boolean autoReconnect = true;
    private boolean hudEnabled = true;
    private long hudDurationMs = 9000L;
    private ThemeMode themeMode = ThemeMode.DARK;
    private ScaleMode scaleMode = ScaleMode.AUTO;
    private boolean profileCollapsed = false;

    public static ClientPreferences load(Path file) {
        ClientPreferences prefs = new ClientPreferences();
        if (file == null || !Files.isRegularFile(file)) {
            return prefs;
        }
        try {
            String raw = Files.readString(file, StandardCharsets.UTF_8);
            JsonObject obj = JsonParser.parseString(raw).getAsJsonObject();
            if (obj.has("credential_path") && obj.get("credential_path").isJsonPrimitive()) {
                prefs.credentialPath = obj.get("credential_path").getAsString();
            }
            if (obj.has("auto_reconnect") && obj.get("auto_reconnect").isJsonPrimitive()) {
                prefs.autoReconnect = obj.get("auto_reconnect").getAsBoolean();
            }
            if (obj.has("hud_enabled") && obj.get("hud_enabled").isJsonPrimitive()) {
                prefs.hudEnabled = obj.get("hud_enabled").getAsBoolean();
            }
            if (obj.has("hud_duration_ms") && obj.get("hud_duration_ms").isJsonPrimitive()) {
                prefs.hudDurationMs = Math.max(3000L, Math.min(30000L, obj.get("hud_duration_ms").getAsLong()));
            }
            if (obj.has("theme_mode") && obj.get("theme_mode").isJsonPrimitive()) {
                prefs.themeMode = "light".equalsIgnoreCase(obj.get("theme_mode").getAsString())
                        ? ThemeMode.LIGHT : ThemeMode.DARK;
            }
            if (obj.has("scale_mode") && obj.get("scale_mode").isJsonPrimitive()) {
                try {
                    prefs.scaleMode = ScaleMode.valueOf(obj.get("scale_mode").getAsString().toUpperCase());
                } catch (IllegalArgumentException ignored) {
                    prefs.scaleMode = ScaleMode.AUTO;
                }
            }
            if (obj.has("profile_collapsed") && obj.get("profile_collapsed").isJsonPrimitive()) {
                prefs.profileCollapsed = obj.get("profile_collapsed").getAsBoolean();
            }
        } catch (IOException | JsonSyntaxException | IllegalStateException ignored) {
            // Fall back to safe defaults on corrupted preferences file.
        }
        return prefs;
    }

    public void save(Path file) throws IOException {
        if (file == null) {
            return;
        }
        if (file.getParent() != null) {
            Files.createDirectories(file.getParent());
        }
        JsonObject obj = new JsonObject();
        obj.addProperty("credential_path", credentialPath == null ? "" : credentialPath);
        obj.addProperty("auto_reconnect", autoReconnect);
        obj.addProperty("hud_enabled", hudEnabled);
        obj.addProperty("hud_duration_ms", hudDurationMs);
        obj.addProperty("theme_mode", themeMode == ThemeMode.LIGHT ? "light" : "dark");
        obj.addProperty("scale_mode", scaleMode.name());
        obj.addProperty("profile_collapsed", profileCollapsed);
        Files.writeString(file, GSON.toJson(obj), StandardCharsets.UTF_8);
    }

    public String credentialPath() {
        return credentialPath;
    }

    public void setCredentialPath(String credentialPath) {
        this.credentialPath = credentialPath == null ? "" : credentialPath.trim();
    }

    public boolean autoReconnect() {
        return autoReconnect;
    }

    public void setAutoReconnect(boolean autoReconnect) {
        this.autoReconnect = autoReconnect;
    }

    public boolean hudEnabled() {
        return hudEnabled;
    }

    public void setHudEnabled(boolean hudEnabled) {
        this.hudEnabled = hudEnabled;
    }

    public long hudDurationMs() {
        return hudDurationMs;
    }

    public void setHudDurationMs(long hudDurationMs) {
        this.hudDurationMs = Math.max(3000L, Math.min(30000L, hudDurationMs));
    }

    public ThemeMode themeMode() {
        return themeMode;
    }

    public void setThemeMode(ThemeMode themeMode) {
        this.themeMode = themeMode == null ? ThemeMode.DARK : themeMode;
    }

    public ScaleMode scaleMode() {
        return scaleMode;
    }

    public void setScaleMode(ScaleMode scaleMode) {
        this.scaleMode = scaleMode == null ? ScaleMode.AUTO : scaleMode;
    }

    public boolean profileCollapsed() {
        return profileCollapsed;
    }

    public void setProfileCollapsed(boolean profileCollapsed) {
        this.profileCollapsed = profileCollapsed;
    }
}
