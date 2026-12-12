package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CredentialDiscoveryTest {

    @Test
    void ignoresExitedBackend(@TempDir Path tempDir) throws Exception {
        Path stale = tempDir.resolve("client-v1-56123.json");
        Files.writeString(stale, """
                {"host":"127.0.0.1","port":56123,"token":"example","session":"stale","pid":2147483647}
                """);
        org.junit.jupiter.api.Assertions.assertThrows(java.io.IOException.class,
                () -> CredentialFile.load(stale));
    }

    @Test
    void prefersActiveClientAutoDiscoveryAndRedactsToken(@TempDir Path tempDir) throws Exception {
        Path homeDir = tempDir.resolve("mc_home");
        Files.createDirectories(homeDir);
        Path activeFile = homeDir.resolve("active-client.json");
        Files.writeString(
                activeFile,
                """
                {
                  "host": "127.0.0.1",
                  "port": 62123,
                  "token": "secret-bearer-token-999",
                  "session": "sess-v3-active",
                  "bot_username": "MinePartner"
                }
                """,
                StandardCharsets.UTF_8
        );

        Path fallbackDir = tempDir.resolve("local_dir");
        Files.createDirectories(fallbackDir);
        Files.writeString(
                fallbackDir.resolve("client-v1-61000.json"),
                """
                {
                  "host": "127.0.0.1",
                  "port": 61000,
                  "token": "old-token",
                  "session": "sess-old"
                }
                """,
                StandardCharsets.UTF_8
        );

        String previous = System.getProperty("minecompanion.homeDir");
        System.setProperty("minecompanion.homeDir", homeDir.toString());
        try {
            Optional<CredentialFile> resolved = CredentialFile.resolvePreferred(
                    tempDir.resolve("deleted/stale-client.json").toString(),
                    tempDir,
                    List.of(fallbackDir)
            );
            assertTrue(resolved.isPresent());
            assertEquals(62123, resolved.get().port());
            assertEquals("MinePartner", resolved.get().botUsername());
            assertFalse(resolved.get().toString().contains("secret-bearer-token-999"));

            List<CredentialFile.CredentialCandidate> candidates =
                    CredentialFile.discoverAll(List.of(fallbackDir));
            assertEquals(2, candidates.size());
        } finally {
            if (previous == null) {
                System.clearProperty("minecompanion.homeDir");
            } else {
                System.setProperty("minecompanion.homeDir", previous);
            }
        }
    }
}
