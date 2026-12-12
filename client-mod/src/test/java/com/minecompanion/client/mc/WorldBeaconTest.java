package com.minecompanion.client.mc;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class WorldBeaconTest {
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
