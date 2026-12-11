package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.*;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatHistoryPage;
import com.minecompanion.client.core.ClientModels.ChatMessage;
import com.minecompanion.client.core.ClientModels.ConfigEnvelope;
import com.minecompanion.client.core.ClientModels.InventoryViewModel;
import com.minecompanion.client.core.ClientModels.MessageRole;
import com.minecompanion.client.core.ClientModels.MessageStatus;
import com.minecompanion.client.core.ClientModels.WsEvent;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class ContractExamplesReplayTest {

    private static JsonObject loadExamples() throws IOException {
        Path path = Path.of("..", "contracts", "client-api-v1.examples.json").toAbsolutePath().normalize();
        assertTrue(Files.isRegularFile(path), "Missing contract examples at " + path);
        String raw = Files.readString(path, StandardCharsets.UTF_8);
        return ClientJsonParser.parseObject(raw);
    }

    @Test
    void replaysMainSessionConfigSnapshotHistoryAndWsEvents() throws IOException {
        JsonObject root = loadExamples();

        ConfigEnvelope cfg = ClientJsonParser.parseConfigEnvelope(
                root.getAsJsonObject("GET /v1/config").getAsJsonObject("response")
        );
        assertEquals("b0cbb8a89506496dadb958e9e5c1d41e", cfg.session());
        assertFalse(cfg.config().nativeChat());
        assertEquals(28, cfg.config().maxSteps());
        assertEquals(12.0, cfg.config().eatThreshold());

        CompanionStore store = new CompanionStore();
        AtomicInteger snapshotResets = new AtomicInteger();
        AtomicInteger seqGaps = new AtomicInteger();
        store.setSyncCallbacks(new CompanionStore.SyncCallbacks() {
            @Override
            public void onSnapshotReset(String session) {
                snapshotResets.incrementAndGet();
            }

            @Override
            public void onSeqGap(String session, long lastAppliedSeq) {
                seqGaps.incrementAndGet();
            }
        });

        JsonArray wsFrames = root.getAsJsonArray("WS /v1/events");
        // Replay frames 5..15 (seq 16..24 are omitted in main example per spec)
        for (int i = 0; i < wsFrames.size(); i++) {
            WsEvent ev = ClientJsonParser.parseWsEvent(wsFrames.get(i).getAsJsonObject());
            if (ev.seq() == 25L) {
                // Verify gap detection between seq 15 and 25
                store.applyWsEvent(ev);
                assertEquals(1, seqGaps.get());
                assertEquals(15L, store.lastAppliedWsSeq());
                // Simulate catching up via snapshot before resuming from 25
                AgentSnapshot midSnap = ClientJsonParser.parseSnapshot(
                        root.getAsJsonObject("GET /v1/snapshot").getAsJsonObject("follow").getAsJsonObject("response")
                );
                assertEquals(14L, midSnap.seq());
                // A stale snapshot (14 < 15) must NOT overwrite WS cursor/state
                store.applyHttpSnapshot(midSnap);
                assertEquals(15L, store.lastAppliedWsSeq());
                // Reset cursor to 24 as if re-snapshotted at 24 to continue replaying 25..36
                store.applyWsEvent(new WsEvent(ev.session(), 24L, "state.snapshot",
                        wsFrames.get(0).getAsJsonObject().getAsJsonObject("data")));
            }
            store.applyWsEvent(ev);
        }

        assertEquals(36L, store.lastAppliedWsSeq());
        assertEquals(2, snapshotResets.get());
        AgentSnapshot finalSnap = store.snapshot();
        assertNotNull(finalSnap.task());
        assertEquals("waiting_for_player", finalSnap.task().status());
        assertNotNull(finalSnap.task().help());
        assertEquals("tool", finalSnap.task().help().kind());
        assertEquals("raw_iron", finalSnap.task().help().target());
        assertEquals(List.of(
                "stone_pickaxe", "copper_pickaxe", "iron_pickaxe", "diamond_pickaxe", "netherite_pickaxe"
        ), finalSnap.task().help().options());
        assertEquals(1, finalSnap.task().help().count());

        // Check chat messages merged chat.delta + chat.completed without duplication
        List<ChatMessage> msgs = store.messages();
        long assistantMineIronCount = msgs.stream()
                .filter(m -> m.id().equals("mine-iron-01") && m.role() == MessageRole.COMPANION)
                .count();
        assertEquals(1L, assistantMineIronCount);
        ChatMessage mineReply = msgs.stream()
                .filter(m -> m.id().equals("mine-iron-01") && m.role() == MessageRole.COMPANION)
                .findFirst()
                .orElseThrow();
        assertEquals(MessageStatus.COMPLETED, mineReply.status());
        assertEquals("挖铁矿石得用石镐或者更好的镐。能给我一把吗？", mineReply.text());
        assertEquals("5c13d9e33fc644488ba75d2fefdc4e59", mineReply.linkedHelpTaskId());

        // Merge GET /v1/chat/history and confirm no duplicates and ws cursor intact
        ChatHistoryPage history = ClientJsonParser.parseChatHistory(
                root.getAsJsonObject("GET /v1/chat/history").getAsJsonObject("response")
        );
        store.mergeChatHistory(history);
        assertEquals(36L, store.lastAppliedWsSeq());
        assertEquals(7, store.messages().size());

        // Also parse waiting snapshot directly
        AgentSnapshot waitingSnap = ClientJsonParser.parseSnapshot(
                root.getAsJsonObject("GET /v1/snapshot").getAsJsonObject("waiting").getAsJsonObject("response")
        );
        assertEquals("waiting_for_player", waitingSnap.task().status());
        assertEquals("帮我挖一块铁矿。", waitingSnap.task().goal());
    }

    @Test
    void replaysEquipmentSessionWithoutDuplicateCounting() throws IOException {
        JsonObject root = loadExamples();
        JsonObject eqSession = root.getAsJsonObject("equipment_session");
        AgentSnapshot snap = ClientJsonParser.parseSnapshot(
                eqSession.getAsJsonObject("GET /v1/snapshot").getAsJsonObject("response")
        );
        assertEquals("fd02cc607351403cadf0406032d8341f", snap.session());
        assertEquals(12.166667938232422, snap.health(), 1e-6);
        assertEquals(19.0, snap.food(), 1e-6);
        assertTrue(snap.hasInventorySlotsField());

        CompanionStore store = new CompanionStore();
        store.applyHttpSnapshot(snap);
        InventoryViewModel inv = store.inventoryView();
        assertTrue(inv.slotMode());
        assertEquals("cobblestone", inv.slot(9).name());
        assertEquals("jungle_planks", inv.slot(10).name());
        assertEquals("stone_pickaxe", inv.slot(11).name());
        assertEquals(131, inv.slot(11).durabilityRemaining());
        assertEquals("wooden_pickaxe", inv.slot(37).name());
        assertEquals(47, inv.slot(37).durabilityRemaining());
        assertEquals("dirt", inv.slot(45).name());
        assertEquals(15, inv.slot(45).count());
        assertEquals("wooden_pickaxe", inv.mainHand().name());
        assertEquals("dirt", inv.offHand().name());
        // Slot 45 and off-hand refer to the same off-hand item, not two separate stacks
        assertEquals(5, inv.slots().size());
    }

    @Test
    void replaysReturnSessionJournalAndClearsTaskOnCompletion() throws IOException {
        JsonObject root = loadExamples();
        JsonObject ret = root.getAsJsonObject("return_session");
        CompanionStore store = new CompanionStore();
        AtomicInteger reconciles = new AtomicInteger();
        store.setSyncCallbacks(new CompanionStore.SyncCallbacks() {
            @Override
            public void onSnapshotReconcileNeeded(String reason) {
                reconciles.incrementAndGet();
            }
        });

        // Seed session at seq 8
        JsonObject seedSnap = new JsonObject();
        seedSnap.addProperty("session", "1e00b2ad3ce54115bec1d48174dfe99b");
        seedSnap.addProperty("seq", 8);
        seedSnap.addProperty("lifecycle", "running");
        seedSnap.addProperty("model", "ready");
        seedSnap.addProperty("auth", "connected");
        seedSnap.addProperty("connected", true);
        store.applyWsEvent(new WsEvent("1e00b2ad3ce54115bec1d48174dfe99b", 8L, "state.snapshot", seedSnap));

        JsonArray journal = ret.getAsJsonArray("journal");
        long last = 8L;
        for (JsonElement el : journal) {
            WsEvent ev = ClientJsonParser.parseWsEvent(el.getAsJsonObject());
            if (ev.seq() > last + 1) {
                // Fill omitted intermediate seqs from server as simulated reconnect catchup
                for (long s = last + 1; s < ev.seq(); s++) {
                    store.applyWsEvent(new WsEvent(ev.session(), s, "agent.status", new JsonObject()));
                }
            }
            store.applyWsEvent(ev);
            last = ev.seq();
        }
        assertEquals(19L, store.lastAppliedWsSeq());
        assertNull(store.snapshot().task());
        assertNotNull(store.lastTerminalTask());
        assertEquals("completed", store.lastTerminalTask().status());
        assertEquals(1, reconciles.get());

        AgentSnapshot endSnap = ClientJsonParser.parseSnapshot(
                ret.getAsJsonObject("GET /v1/snapshot").getAsJsonObject("response")
        );
        store.applyHttpSnapshot(endSnap);
        assertNull(store.snapshot().task());
        assertEquals(119, store.inventoryView().slot(37).durabilityRemaining());
    }
}
