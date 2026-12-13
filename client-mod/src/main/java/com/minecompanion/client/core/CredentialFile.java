package com.minecompanion.client.core;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonSyntaxException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/**
 * Local loopback credential loaded from {@code .local/client-v1-<port>.json}.
 * The bearer token is excluded from {@link #toString()}.
 */
public final class CredentialFile {
    private static final Pattern CREDENTIAL_NAME = Pattern.compile("client-v1-\\d+\\.json");

    private final Path sourcePath;
    private final String host;
    private final int port;
    private final String token;
    private final String session;
    private final String botUsername;

    public CredentialFile(Path sourcePath, String host, int port, String token, String session) {
        this(sourcePath, host, port, token, session, "");
    }

    public CredentialFile(
            Path sourcePath,
            String host,
            int port,
            String token,
            String session,
            String botUsername
    ) {
        if (!"127.0.0.1".equals(host)) {
            throw new IllegalArgumentException("仅允许本机回环地址 127.0.0.1");
        }
        if (port < 1 || port > 65535) {
            throw new IllegalArgumentException("无效端口号: " + port);
        }
        if (token == null || token.isBlank()) {
            throw new IllegalArgumentException("凭证缺少有效 token");
        }
        if (session == null || session.isBlank()) {
            throw new IllegalArgumentException("凭证缺少有效 session");
        }
        this.sourcePath = sourcePath;
        this.host = host;
        this.port = port;
        this.token = token;
        this.session = session;
        this.botUsername = botUsername == null ? "" : botUsername.trim();
    }

    public static CredentialFile load(Path path) throws IOException {
        String content = Files.readString(path, StandardCharsets.UTF_8);
        try {
            JsonObject obj = JsonParser.parseString(content).getAsJsonObject();
            if (obj.has("pid") && !obj.get("pid").isJsonNull()) {
                long pid = obj.get("pid").getAsLong();
                if (pid <= 0 || ProcessHandle.of(pid).filter(ProcessHandle::isAlive).isEmpty()) {
                    throw new IOException("凭证属于已退出的后端");
                }
            }
            String host = obj.has("host") && !obj.get("host").isJsonNull() ? obj.get("host").getAsString() : "";
            int port = obj.has("port") && !obj.get("port").isJsonNull() ? obj.get("port").getAsInt() : -1;
            String token = obj.has("token") && !obj.get("token").isJsonNull() ? obj.get("token").getAsString() : "";
            String session = obj.has("session") && !obj.get("session").isJsonNull() ? obj.get("session").getAsString() : "";
            String botUsername = obj.has("bot_username") && !obj.get("bot_username").isJsonNull()
                    ? obj.get("bot_username").getAsString()
                    : "";
            return new CredentialFile(
                    path.toAbsolutePath().normalize(),
                    host,
                    port,
                    token,
                    session,
                    botUsername
            );
        } catch (JsonSyntaxException | IllegalStateException | ClassCastException | UnsupportedOperationException exc) {
            throw new IOException("凭证文件格式无效: " + path.getFileName(), exc);
        } catch (IllegalArgumentException exc) {
            throw new IOException("凭证字段无效", exc);
        }
    }

    public static Path defaultActiveClientFile() {
        String homeProp = System.getProperty("minecompanion.homeDir");
        String homeEnv = System.getenv("MINECOMPANION_HOME");
        Path base;
        if (homeProp != null && !homeProp.isBlank()) {
            base = Path.of(homeProp.trim());
        } else if (homeEnv != null && !homeEnv.isBlank()) {
            base = Path.of(homeEnv.trim());
        } else {
            base = Path.of(System.getProperty("user.home", "."), ".minecompanion");
        }
        return base.toAbsolutePath().normalize().resolve("active-client.json");
    }

    public static Optional<CredentialFile> loadActiveClient() {
        Path active = defaultActiveClientFile();
        if (!Files.isRegularFile(active)) {
            return Optional.empty();
        }
        try {
            return Optional.of(load(active));
        } catch (IOException ignored) {
            return Optional.empty();
        }
    }

    public static List<Path> defaultSearchDirectories(Path gameDir) {
        Set<Path> dirs = new LinkedHashSet<>();
        addConfiguredDir(dirs, System.getProperty("minecompanion.localDir"));
        addConfiguredDir(dirs, System.getenv("MINECOMPANION_LOCAL_DIR"));
        if (gameDir != null) {
            Path abs = gameDir.toAbsolutePath().normalize();
            dirs.add(abs.resolve(".local"));
            if (abs.getParent() != null) {
                dirs.add(abs.getParent().resolve(".local"));
                if (abs.getParent().getParent() != null) {
                    dirs.add(abs.getParent().getParent().resolve(".local"));
                }
            }
        }
        Path cwd = Path.of("").toAbsolutePath().normalize();
        dirs.add(cwd.resolve(".local"));
        if (cwd.getParent() != null) {
            dirs.add(cwd.getParent().resolve(".local"));
        }
        return List.copyOf(dirs);
    }

    private static void addConfiguredDir(Set<Path> dirs, String raw) {
        if (raw == null || raw.isBlank()) {
            return;
        }
        Path p = Path.of(raw.trim()).toAbsolutePath().normalize();
        if (Files.isDirectory(p) && Files.isDirectory(p.resolve(".local")) && !".".equals(p.getFileName().toString())
                && !".local".equals(p.getFileName().toString())) {
            dirs.add(p.resolve(".local"));
        }
        dirs.add(p);
    }

    /**
     * Resolves a credential from an explicitly configured path (either a {@code client-v1-*.json}
     * file, a directory containing {@code client-v1-*.json} files, or a stale file whose parent
     * directory holds a newer credential), falling back to {@code fallbackDirs}.
     */
    public static Optional<CredentialFile> resolvePreferred(
            String configuredPath,
            Path baseDir,
            List<Path> fallbackDirs
    ) {
        if (configuredPath != null && !configuredPath.isBlank()) {
            Path p = Path.of(configuredPath.trim());
            if (!p.isAbsolute() && baseDir != null) {
                p = baseDir.resolve(p);
            }
            p = p.toAbsolutePath().normalize();
            if (Files.isRegularFile(p)) {
                try {
                    return Optional.of(load(p));
                } catch (IOException ignored) {
                }
            } else if (Files.isDirectory(p)) {
                Optional<CredentialFile> inDir = discoverLatest(List.of(p));
                if (inDir.isPresent()) {
                    return inDir;
                }
            } else if (p.getParent() != null && Files.isDirectory(p.getParent())) {
                Optional<CredentialFile> inParent = discoverLatest(List.of(p.getParent()));
                if (inParent.isPresent()) {
                    return inParent;
                }
            }
        }
        Optional<CredentialFile> active = loadActiveClient();
        if (active.isPresent()) {
            return active;
        }
        return discoverLatest(fallbackDirs);
    }

    public static List<CredentialCandidate> discoverAll(List<Path> searchDirs) {
        List<CredentialCandidate> found = new ArrayList<>();
        Set<Path> seen = new LinkedHashSet<>();
        Path activeFile = defaultActiveClientFile();
        if (Files.isRegularFile(activeFile)) {
            Path normalizedActive = activeFile.toAbsolutePath().normalize();
            try {
                CredentialFile cred = load(normalizedActive);
                FileTime modified = Files.getLastModifiedTime(normalizedActive);
                seen.add(normalizedActive);
                found.add(new CredentialCandidate(cred, modified.toMillis()));
            } catch (IOException ignored) {
            }
        }
        for (Path dir : searchDirs) {
            if (dir == null || !Files.isDirectory(dir)) {
                continue;
            }
            try (Stream<Path> files = Files.list(dir)) {
                List<Path> candidates = files
                        .filter(Files::isRegularFile)
                        .filter(p -> CREDENTIAL_NAME.matcher(p.getFileName().toString()).matches())
                        .toList();
                for (Path p : candidates) {
                    Path normalized = p.toAbsolutePath().normalize();
                    if (!seen.add(normalized)) {
                        continue;
                    }
                    try {
                        CredentialFile cred = load(normalized);
                        FileTime modified = Files.getLastModifiedTime(normalized);
                        found.add(new CredentialCandidate(cred, modified.toMillis()));
                    } catch (IOException ignored) {
                        // Ignore unreadable or half-written credential files during discovery.
                    }
                }
            } catch (IOException ignored) {
                // Ignore inaccessible search directories.
            }
        }
        found.sort(Comparator.comparingLong(CredentialCandidate::lastModifiedMs).reversed());
        return List.copyOf(found);
    }

    public static Optional<CredentialFile> discoverLatest(List<Path> searchDirs) {
        List<CredentialCandidate> all = discoverAll(searchDirs);
        return all.isEmpty() ? Optional.empty() : Optional.of(all.getFirst().credential());
    }

    public Path sourcePath() {
        return sourcePath;
    }

    public String host() {
        return host;
    }

    public int port() {
        return port;
    }

    public String token() {
        return token;
    }

    public String session() {
        return session;
    }

    public String botUsername() {
        return botUsername;
    }

    public String hostHeader() {
        return host + ":" + port;
    }

    public String httpBaseUrl() {
        return "http://" + host + ":" + port;
    }

    public String wsBaseUrl() {
        return "ws://" + host + ":" + port;
    }

    @Override
    public String toString() {
        return "CredentialFile{host='" + host + "', port=" + port
                + ", session='" + SecretRedactor.shortSession(session)
                + "', path=" + (sourcePath == null ? "memory" : sourcePath.getFileName()) + "}";
    }

    @Override
    public boolean equals(Object other) {
        if (this == other) {
            return true;
        }
        if (!(other instanceof CredentialFile that)) {
            return false;
        }
        return port == that.port
                && Objects.equals(host, that.host)
                && Objects.equals(token, that.token)
                && Objects.equals(session, that.session);
    }

    @Override
    public int hashCode() {
        return Objects.hash(host, port, token, session);
    }

    public record CredentialCandidate(CredentialFile credential, long lastModifiedMs) {}
}
