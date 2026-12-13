package com.minecompanion.client.mc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class WorldBeaconTest {
    @Test
    void saveIdentitySurvivesWritesButIsLocalToOneDirectory(@TempDir Path home) throws IOException {
        Path a = Files.createDirectories(home.resolve("a/saves/World"));
        Path b = Files.createDirectories(home.resolve("b/saves/World"));
        String key = WorldBeacon.saveKey(a);
        assertTrue(key.matches("[0-9a-f]{64}"));
        try (var contents = Files.list(a)) {
            assertEquals(0L, contents.count());
        }
        Files.writeString(a.resolve("level.dat"), "changed");
        assertEquals(key, WorldBeacon.saveKey(a.resolve(".")));
        assertNotEquals(key, WorldBeacon.saveKey(b));
        assertNull(WorldBeacon.saveKey(null));
        assertNull(WorldBeacon.saveKey(home.resolve("absent")));
        assertNull(WorldBeacon.saveKey(a.resolve("level.dat")));
    }

    @Test
    void replacesPrivateSnapshot(@TempDir Path root) throws IOException {
        Path target = root.resolve("private/world-1.json");
        WorldBeacon.publish(target, "{\"port\":12345}");
        WorldBeacon.publish(target, "{\"world\":\"\"}");
        assertEquals("{\"world\":\"\"}", Files.readString(target));
        if (target.getFileSystem().supportedFileAttributeViews().contains("posix")) {
            assertEquals("rw-------", PosixFilePermissions.toString(
                    Files.getPosixFilePermissions(target)));
        }
        try (var files = Files.list(target.getParent())) {
            assertEquals(1, files.count());
        }
    }
}
