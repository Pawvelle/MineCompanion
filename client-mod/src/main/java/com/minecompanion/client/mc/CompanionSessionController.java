package com.minecompanion.client.mc;

import com.minecompanion.client.core.ClientModels.CommandOutcome;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ClientPreferences;
import com.minecompanion.client.core.CompanionApiClient;
import com.minecompanion.client.core.CompanionStore;
import com.minecompanion.client.core.CredentialFile;
import com.minecompanion.client.core.CredentialFile.CredentialCandidate;
import com.minecompanion.client.core.ErrorLocalizer;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.CompletableFuture;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;

/**
 * Coordinates lifecycle, credential discovery, preferences, and API operations for the MC client.
 */
public final class CompanionSessionController {
    private static final long AUTO_DISCOVER_INTERVAL_MS = 2500L;

    private final Minecraft minecraft;
    private final CompanionStore store;
    private final ClientPreferences preferences;
    private final Path preferencesPath;
    private final CompanionApiClient apiClient;
    private long lastDiscoverAttemptMs = 0L;

    public CompanionSessionController(Minecraft minecraft) {
        this.minecraft = minecraft;
        this.store = new CompanionStore();
        this.preferencesPath = FabricLoader.getInstance().getConfigDir().resolve("minecompanion-client.json");
        this.preferences = ClientPreferences.load(preferencesPath);
        this.apiClient = new CompanionApiClient(store, minecraft::execute, this::resolvePreferredCredential);
        this.apiClient.setAutoReconnect(preferences.autoReconnect());
    }

    public CompanionStore store() {
        return store;
    }

    public ClientPreferences preferences() {
        return preferences;
    }

    public CompanionApiClient apiClient() {
        return apiClient;
    }

    public List<Path> searchDirectories() {
        Path gameDir = minecraft.gameDirectory != null ? minecraft.gameDirectory.toPath() : null;
        return CredentialFile.defaultSearchDirectories(gameDir);
    }

    public List<CredentialCandidate> discoverCredentials() {
        return CredentialFile.discoverAll(searchDirectories());
    }

    public CredentialFile resolvePreferredCredential() {
        String configured = preferences.credentialPath();
        if (configured != null && !configured.isBlank()) {
            Path p = Path.of(configured);
            if (!p.isAbsolute() && minecraft.gameDirectory != null) {
                p = minecraft.gameDirectory.toPath().resolve(p);
            }
            if (Files.isRegularFile(p)) {
                try {
                    return CredentialFile.load(p);
                } catch (IOException ignored) {
                }
            }
        }
        Optional<CredentialFile> latest = CredentialFile.discoverLatest(searchDirectories());
        return latest.orElse(null);
    }

    public void onClientTick() {
        long now = System.currentTimeMillis();
        WsStatus status = store.wsStatus();
        if (status == WsStatus.DISCONNECTED && preferences.autoReconnect()
                && now - lastDiscoverAttemptMs >= AUTO_DISCOVER_INTERVAL_MS) {
            lastDiscoverAttemptMs = now;
            CredentialFile cred = resolvePreferredCredential();
            if (cred != null) {
                apiClient.connect(cred);
            }
        }
    }

    public void connectAutoOrLatest() {
        CredentialFile cred = resolvePreferredCredential();
        if (cred == null) {
            store.setWsStatus(WsStatus.ERROR, ErrorLocalizer.localizeCredentialMissing());
            return;
        }
        apiClient.connect(cred);
    }

    public void connectCredential(CredentialFile cred) {
        if (cred == null) {
            return;
        }
        if (cred.sourcePath() != null) {
            preferences.setCredentialPath(cred.sourcePath().toString());
            savePreferences();
        }
        apiClient.connect(cred);
    }

    public void connectFromPath(String pathInput) {
        if (pathInput == null || pathInput.isBlank()) {
            preferences.setCredentialPath("");
            savePreferences();
            connectAutoOrLatest();
            return;
        }
        Path p = Path.of(pathInput.trim());
        if (!p.isAbsolute() && minecraft.gameDirectory != null) {
            p = minecraft.gameDirectory.toPath().resolve(p);
        }
        try {
            CredentialFile cred = CredentialFile.load(p);
            preferences.setCredentialPath(p.toAbsolutePath().normalize().toString());
            savePreferences();
            apiClient.connect(cred);
        } catch (IOException exc) {
            store.setWsStatus(WsStatus.ERROR, "无法读取凭证文件：" + exc.getMessage());
        }
    }

    public void disconnect() {
        apiClient.disconnect(true);
    }

    public CompletableFuture<CommandOutcome> sendChat(String text) {
        if (apiClient.activeCredential() == null) {
            CredentialFile cred = resolvePreferredCredential();
            if (cred != null) {
                apiClient.connect(cred);
            }
        }
        return apiClient.sendChat(text);
    }

    public CompletableFuture<CommandOutcome> stopTask() {
        return apiClient.stopTask();
    }

    public CompletableFuture<CommandOutcome> resumeTask() {
        return apiClient.resumeTask();
    }

    public CompletableFuture<CommandOutcome> updateBackendConfig(Map<String, Object> fields) {
        return apiClient.updateConfig(fields);
    }

    public void savePreferences() {
        apiClient.setAutoReconnect(preferences.autoReconnect());
        try {
            preferences.save(preferencesPath);
        } catch (IOException ignored) {
        }
    }

    public void shutdown() {
        apiClient.close();
    }
}
