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
        java.util.LinkedHashSet<Path> dirs = new java.util.LinkedHashSet<>();
        String configured = preferences.credentialPath();
        if (configured != null && !configured.isBlank()) {
            Path p = Path.of(configured.trim());
            if (!p.isAbsolute() && gameDir != null) {
                p = gameDir.resolve(p);
            }
            p = p.toAbsolutePath().normalize();
            if (Files.isDirectory(p)) {
                dirs.add(p);
            } else if (p.getParent() != null && Files.isDirectory(p.getParent())) {
                dirs.add(p.getParent());
            }
        }
        dirs.addAll(CredentialFile.defaultSearchDirectories(gameDir));
        return List.copyOf(dirs);
    }

    public List<CredentialCandidate> discoverCredentials() {
        return CredentialFile.discoverAll(searchDirectories());
    }

    public CredentialFile resolvePreferredCredential() {
        Path gameDir = minecraft.gameDirectory != null ? minecraft.gameDirectory.toPath() : null;
        return CredentialFile.resolvePreferred(
                preferences.credentialPath(),
                gameDir,
                searchDirectories()
        ).orElse(null);
    }

    public void onClientTick() {
        long now = System.currentTimeMillis();
        WsStatus status = store.wsStatus();
        // Opening the panel before the launcher may have produced a missing-file error.
        boolean missing = status == WsStatus.ERROR && apiClient.activeCredential() == null;
        if ((status == WsStatus.DISCONNECTED || missing) && apiClient.canAutoDiscover()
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
        p = p.toAbsolutePath().normalize();
        if (Files.isDirectory(p)) {
            Optional<CredentialFile> found = CredentialFile.discoverLatest(List.of(p));
            if (found.isPresent()) {
                preferences.setCredentialPath(p.toString());
                savePreferences();
                apiClient.connect(found.get());
            } else {
                preferences.setCredentialPath(p.toString());
                savePreferences();
                store.setWsStatus(WsStatus.ERROR, ErrorLocalizer.localizeCredentialMissing());
            }
            return;
        }
        try {
            CredentialFile cred = CredentialFile.load(p);
            preferences.setCredentialPath(p.toString());
            savePreferences();
            apiClient.connect(cred);
        } catch (IOException exc) {
            Optional<CredentialFile> active = CredentialFile.loadActiveClient();
            if (active.isPresent()) {
                preferences.setCredentialPath(active.get().sourcePath().toString());
                savePreferences();
                apiClient.connect(active.get());
                return;
            }
            if (p.getParent() != null && Files.isDirectory(p.getParent())) {
                Optional<CredentialFile> fallback = CredentialFile.discoverLatest(List.of(p.getParent()));
                if (fallback.isPresent()) {
                    preferences.setCredentialPath(p.getParent().toString());
                    savePreferences();
                    apiClient.connect(fallback.get());
                    return;
                }
            }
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
