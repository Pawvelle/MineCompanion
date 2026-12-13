package com.minecompanion.client.mc;

import com.google.gson.Gson;
import com.minecompanion.client.core.CredentialFile;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;
import net.minecraft.client.server.IntegratedServer;
import net.minecraft.world.level.storage.LevelResource;

/** The file worker publishes snapshots. World access always returns to the server thread. */
final class WorldBeacon {
    private record State(long pid, String minecraft, String mod, String world, String player,
                         boolean integrated, boolean published, int port, String saveKey) {}

    private final long pid = ProcessHandle.current().pid();
    private final Path file = CredentialFile.defaultActiveClientFile()
            .resolveSibling("world-" + pid + ".json");
    private final Path architectFile = file.resolveSibling("architect-" + pid + ".json");
    private final String minecraft = version("minecraft");
    private final String mod = version(MineCompanionClientMod.MOD_ID);
    private final Gson gson = new Gson();
    private final java.util.concurrent.ExecutorService writer =
            Executors.newSingleThreadExecutor(Thread.ofPlatform().daemon().factory());
    private final AtomicBoolean pending = new AtomicBoolean();
    private IntegratedServer previous;
    private volatile String world = "";
    private long next;
    // Accessed only on the serialized file writer. Never publish the path or seed.
    private String cachedWorld;
    private String cachedKey;
    private ArchitectHttp architect;

    static String saveKey(Path directory) {
        if (directory == null) return null;
        try {
            Path real = directory.toRealPath();
            var info = Files.readAttributes(real, BasicFileAttributes.class);
            if (!info.isDirectory() || info.creationTime().toMillis() <= 0) return null;
            String input = "MineCompanion/save/v1\0" + real + "\0" + info.creationTime();
            byte[] hash = MessageDigest.getInstance("SHA-256")
                    .digest(input.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(hash);
        } catch (IOException | SecurityException | NoSuchAlgorithmException unavailable) {
            return null;
        }
    }

    private static String version(String id) {
        return FabricLoader.getInstance().getModContainer(id).orElseThrow()
                .getMetadata().getVersion().getFriendlyString();
    }

    String identity() {
        return pid + "/" + world;
    }

    void tick(Minecraft mc) {
        boolean playing = mc.level != null && mc.player != null;
        IntegratedServer server = playing ? mc.getSingleplayerServer() : null;
        if (server != previous || playing != !world.isEmpty()) {
            previous = server;
            world = playing ? UUID.randomUUID().toString() : "";
            next = 0;
        }
        long now = System.currentTimeMillis();
        if (now < next || !pending.compareAndSet(false, true)) return;
        next = now + 1000;
        boolean published = server != null && server.isPublished();
        String session = world;
        String player = playing ? mc.player.getGameProfile().name() : "";
        UUID localPlayer = playing ? mc.player.getUUID() : null;
        int port = published ? server.getPort() : 0;
        Path root = server == null ? null : server.getWorldPath(LevelResource.ROOT);
        writer.execute(() -> {
            try {
                if (!session.equals(cachedWorld)) {
                    closeArchitect();
                    cachedKey = saveKey(root);
                    cachedWorld = session;
                }
                var state = new State(pid, minecraft, mod, session, player, root != null,
                        published, port, cachedKey);
                publish(file, gson.toJson(state));
                if (server != null && cachedKey != null && "26.1".equals(minecraft)
                        && session.equals(world)) {
                    publishArchitect(server, localPlayer, session, root);
                }
            } catch (IOException | SecurityException ignored) {
                // The launcher expires old snapshots and offers manual setup.
            } finally {
                pending.set(false);
            }
        });
    }

    private void publishArchitect(IntegratedServer server, UUID localPlayer, String session, Path root) {
        try {
            if (architect == null) {
                var journal = new ArchitectJournal(architectFile.getParent(), root.toRealPath(),
                        cachedKey, localPlayer);
                var service = new ArchitectService(session, cachedKey, journal);
                architect = new ArchitectHttp((path, data) -> {
                    long received = System.nanoTime();
                    return server.submit(() -> {
                        if (!session.equals(world) || System.nanoTime() - received > 4_000_000_000L) {
                            throw new ArchitectService.ErrorResponse(409, "session_expired");
                        }
                        return service.request(path, data, new ArchitectWorld(server, localPlayer));
                    });
                });
            }
            publish(architectFile, architect.credential(pid, session, cachedKey));
        } catch (IOException | RuntimeException | LinkageError unavailable) {
            // A restricted runtime might omit jdk.httpserver. Keep the chat beacon alive.
            closeArchitect();
        }
    }

    private void closeArchitect() {
        if (architect != null) {
            architect.close();
            architect = null;
        }
        try {
            if (!Files.isSymbolicLink(architectFile.getParent())) Files.deleteIfExists(architectFile);
        } catch (IOException | SecurityException ignored) {
            // Old credentials are unusable once their world session ends.
        }
    }

    static void publish(Path file, String json) throws IOException {
        Path dir = file.getParent();
        if (Files.isSymbolicLink(dir)) return;
        try {
            Files.createDirectories(dir, PosixFilePermissions.asFileAttribute(
                    PosixFilePermissions.fromString("rwx------")));
        } catch (UnsupportedOperationException ignored) {
            Files.createDirectories(dir);
        }
        Path tmp = Files.createTempFile(dir, ".world-", ".tmp");
        try {
            Files.writeString(tmp, json);
            Files.move(tmp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(tmp);
        }
    }

    void close() {
        world = "";
        writer.execute(() -> {
            closeArchitect();
            try {
                Files.deleteIfExists(file);
            } catch (IOException ignored) {
                // Expired or dead PIDs are ignored.
            }
        });
        writer.shutdown();
    }
}
