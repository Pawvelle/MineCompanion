package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.*;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatHistoryPage;
import com.minecompanion.client.core.ClientModels.ChatMessage;
import com.minecompanion.client.core.ClientModels.InventoryViewModel;
import com.minecompanion.client.core.ClientModels.MessageRole;
import com.minecompanion.client.core.ClientModels.MessageStatus;
import com.minecompanion.client.core.ClientModels.WsEvent;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CompanionStoreSyncTest {

    private static WsEvent ev(String session, long seq, String type, JsonObject data) {
        return new WsEvent(session, seq, type, data);
    }

    @Test
    void historySeqDoesNotOverwriteWsCursorAndDuplicatesAreDropped() {
        CompanionStore store = new CompanionStore();
        JsonObject snap = new JsonObject();
        snap.addProperty("session", "sess-1");
        snap.addProperty("seq", 10);
        store.applyWsEvent(ev("sess-1", 10L, "state.snapshot", snap));
        assertEquals(10L, store.lastAppliedWsSeq());

        // History reports seq=100, must NOT advance lastAppliedWsSeq
        JsonObject histObj = new JsonObject();
        histObj.addProperty("session", "sess-1");
        histObj.addProperty("seq", 100);
        histObj.add("messages", new JsonArray());
        ChatHistoryPage page = ClientJsonParser.parseChatHistory(histObj);
        store.mergeChatHistory(page);
        assertEquals(10L, store.lastAppliedWsSeq());
        assertEquals(100L, store.historySeq());

        // Duplicate seq 10 or 9 must be ignored
        JsonObject unknown = new JsonObject();
        unknown.addProperty("future_field", "ok");
        store.applyWsEvent(ev("sess-1", 10L, "future.event", unknown));
        assertEquals(10L, store.lastAppliedWsSeq());

        // Forward-compatible unknown event at seq 11 advances cursor cleanly
        store.applyWsEvent(ev("sess-1", 11L, "future.event", unknown));
        assertEquals(11L, store.lastAppliedWsSeq());
    }

    @Test
    void deltaCompletedInterruptedAndProactiveMessagesHandledCleanly() {
        Clock fixed = Clock.fixed(Instant.parse("2026-12-11T12:00:00Z"), ZoneOffset.UTC);
        CompanionStore store = new CompanionStore(fixed);

        JsonObject snap = new JsonObject();
        snap.addProperty("session", "s1");
        snap.addProperty("seq", 1);
        store.applyWsEvent(ev("s1", 1L, "state.snapshot", snap));

        store.beginLocalOutgoingMessage("cmd00001", "Player", "你好");
        JsonObject rx = new JsonObject();
        rx.addProperty("id", "cmd00001");
        rx.addProperty("from", "Player");
        rx.addProperty("origin", "client");
        rx.addProperty("text", "你好");
        store.applyWsEvent(ev("s1", 2L, "chat.received", rx));

        JsonObject delta = new JsonObject();
        delta.addProperty("id", "cmd00001");
        delta.addProperty("text", "你好，我在附近等你。");
        store.applyWsEvent(ev("s1", 3L, "chat.delta", delta));

        JsonObject completed = new JsonObject();
        completed.addProperty("id", "cmd00001");
        completed.addProperty("status", "completed");
        completed.addProperty("text", "你好，我在附近等你。");
        store.applyWsEvent(ev("s1", 4L, "chat.completed", completed));

        // Interrupted without text must NOT append empty bubble
        JsonObject interrupted = new JsonObject();
        interrupted.addProperty("id", "cmd00002");
        interrupted.addProperty("status", "interrupted");
        store.applyWsEvent(ev("s1", 5L, "chat.completed", interrupted));

        // Proactive companion message without prior chat.received
        JsonObject proactive = new JsonObject();
        proactive.addProperty("id", "auto0001");
        proactive.addProperty("status", "completed");
        proactive.addProperty("text", "我有点饿了，先吃点面包。");
        store.applyWsEvent(ev("s1", 6L, "chat.completed", proactive));

        List<ChatMessage> list = store.messages();
        assertEquals(3, list.size());
        assertEquals(MessageRole.PLAYER, list.get(0).role());
        assertEquals(MessageStatus.RECEIVED, list.get(0).status());
        assertEquals(MessageRole.COMPANION, list.get(1).role());
        assertFalse(list.get(1).proactive());
        assertEquals(MessageRole.COMPANION, list.get(2).role());
        assertTrue(list.get(2).proactive());
    }

    @Test
    void nullVsZeroHealthAndMissingInventorySlotsFallback() {
        JsonObject zeroObj = ClientJsonParser.parseObject("""
                {
                  "session": "s2",
                  "seq": 5,
                  "lifecycle": "running",
                  "model": "ready",
                  "auth": "connected",
                  "connected": true,
                  "health": 0.0,
                  "food": 0.0,
                  "inventory": [{"name": "bread", "count": 3}],
                  "equipment": {}
                }
                """);
        AgentSnapshot zeroSnap = ClientJsonParser.parseSnapshot(zeroObj);
        assertEquals(0.0, zeroSnap.health());
        assertEquals(0.0, zeroSnap.food());
        assertFalse(zeroSnap.hasInventorySlotsField());

        CompanionStore store = new CompanionStore();
        store.applyHttpSnapshot(zeroSnap);
        InventoryViewModel vm = store.inventoryView();
        assertFalse(vm.slotMode());
        assertEquals(1, vm.aggregatedItems().size());
        assertEquals("bread", vm.aggregatedItems().getFirst().name());

        JsonObject nullObj = ClientJsonParser.parseObject("""
                {
                  "session": "s2",
                  "seq": 6,
                  "lifecycle": "starting",
                  "model": "loading",
                  "auth": "connecting",
                  "connected": false,
                  "health": null,
                  "food": null,
                  "position": null,
                  "dimension": null,
                  "inventory": [],
                  "inventory_slots": [],
                  "equipment": {}
                }
                """);
        AgentSnapshot nullSnap = ClientJsonParser.parseSnapshot(nullObj);
        assertNull(nullSnap.health());
        assertNull(nullSnap.food());
        assertNull(nullSnap.position());
        assertNull(nullSnap.dimension());
        assertTrue(nullSnap.hasInventorySlotsField());
    }

    @Test
    void credentialRedactionAndDiscovery(@TempDir Path tempDir) throws IOException {
        Path localDir = tempDir.resolve(".local");
        Files.createDirectories(localDir);
        Path credPath = localDir.resolve("client-v1-54321.json");
        Files.writeString(credPath, """
                {"host":"127.0.0.1","port":54321,"token":"super_secret_tok_999","session":"abcdef1234567890"}
                """);
        CredentialFile loaded = CredentialFile.discoverLatest(List.of(localDir)).orElseThrow();
        assertEquals(54321, loaded.port());
        assertFalse(loaded.toString().contains("super_secret_tok_999"));
        assertFalse(SecretRedactor.redact("Authorization: Bearer super_secret_tok_999", loaded.token())
                .contains("super_secret_tok_999"));
    }

    @Test
    void resolvesDirectoryAndMissingFileParentAndLocalDirProperty(@TempDir Path tempDir) throws IOException {
        Path localDir = tempDir.resolve(".local");
        Files.createDirectories(localDir);
        Path newer = localDir.resolve("client-v1-61234.json");
        Files.writeString(newer, """
                {"host":"127.0.0.1","port":61234,"token":"tok_new","session":"sess_new"}
                """);

        // Directory path picks latest credential inside directory
        CredentialFile fromDir = CredentialFile.resolvePreferred(localDir.toString(), tempDir, List.of()).orElseThrow();
        assertEquals(61234, fromDir.port());

        // Stale missing file falls back to parent directory's latest credential
        Path staleFile = localDir.resolve("client-v1-50000.json");
        CredentialFile fromStale = CredentialFile.resolvePreferred(staleFile.toString(), tempDir, List.of()).orElseThrow();
        assertEquals(61234, fromStale.port());

        // -Dminecompanion.localDir points search directories at explicit .local directory
        String prev = System.getProperty("minecompanion.localDir");
        System.setProperty("minecompanion.localDir", localDir.toString());
        try {
            List<Path> dirs = CredentialFile.defaultSearchDirectories(null);
            assertTrue(dirs.contains(localDir.toAbsolutePath().normalize()));
            assertEquals(61234, CredentialFile.discoverLatest(dirs).orElseThrow().port());
        } finally {
            if (prev == null) {
                System.clearProperty("minecompanion.localDir");
            } else {
                System.setProperty("minecompanion.localDir", prev);
            }
        }
    }

    @Test
    void gapTriggersCallbackWithoutAdvancingSeq() {
        CompanionStore store = new CompanionStore();
        AtomicInteger gaps = new AtomicInteger();
        store.setSyncCallbacks(new CompanionStore.SyncCallbacks() {
            @Override
            public void onSeqGap(String session, long lastAppliedSeq) {
                assertEquals(2L, lastAppliedSeq);
                gaps.incrementAndGet();
            }
        });
        JsonObject snap = new JsonObject();
        snap.addProperty("session", "s9");
        snap.addProperty("seq", 2);
        store.applyWsEvent(ev("s9", 2L, "state.snapshot", snap));
        store.applyWsEvent(ev("s9", 4L, "agent.health", new JsonObject()));
        assertEquals(1, gaps.get());
        assertEquals(2L, store.lastAppliedWsSeq());
    }
}
