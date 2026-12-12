package com.minecompanion.client.mc;

import com.google.gson.Gson;
import com.minecompanion.client.core.CredentialFile;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;
import net.minecraft.client.server.IntegratedServer;

/** Only immutable public game state crosses from the client thread to the file writer. */
final class WorldBeacon {
    private record State(long pid, String minecraft, String mod, String world, String player,
                         boolean integrated, boolean published, int port) {}

    private final long pid = ProcessHandle.current().pid();
    private final Path file = CredentialFile.defaultActiveClientFile()
            .resolveSibling("world-" + pid + ".json");
    private final String minecraft = version("minecraft");
    private final String mod = version(MineCompanionClientMod.MOD_ID);
    private final Gson gson = new Gson();
    private final java.util.concurrent.ExecutorService writer =
            Executors.newSingleThreadExecutor(Thread.ofPlatform().daemon().factory());
    private final AtomicBoolean pending = new AtomicBoolean();
    private IntegratedServer previous;
    private String world = "";
    private long next;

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
        var state = new State(pid, minecraft, mod, world,
                playing ? mc.player.getGameProfile().name() : "",
                server != null, published, published ? server.getPort() : 0);
        writer.execute(() -> {
            try {
                publish(file, gson.toJson(state));
            } catch (IOException | SecurityException ignored) {
                // The launcher expires old snapshots and offers manual setup.
            } finally {
                pending.set(false);
            }
        });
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
        writer.execute(() -> {
            try {
                Files.deleteIfExists(file);
            } catch (IOException ignored) {
                // Expired or dead PIDs are ignored.
            }
        });
        writer.shutdown();
    }
}
