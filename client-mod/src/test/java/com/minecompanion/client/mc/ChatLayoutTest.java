package com.minecompanion.client.mc;

import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ClientPreferences;
import com.minecompanion.client.core.ClientPreferences.ScaleMode;
import com.minecompanion.client.mc.ui.ChatAvailability;
import com.minecompanion.client.mc.ui.ChatLayout;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import static org.junit.jupiter.api.Assertions.*;

class ChatLayoutTest {
    @Test
    void chatAndInventoryFitAtEveryGuiScale() {
        for (ScaleMode scale : ScaleMode.values()) {
            for (int width = 320; width < 1024; width++) {
                var layout = ChatLayout.measure(width, 240, scale, false, false);
                assertTrue(layout.width() <= width - 16);
                assertTrue(layout.height() >= ChatLayout.HEADER + ChatLayout.COMPOSER + 88);
                assertTrue(layout.height() <= 192);
                assertTrue(layout.chatWidth() >= (layout.narrow() ? 232 : 300));
                if (!layout.narrow()) assertTrue(layout.sideWidth() >= 9 * 18 + 20);
                else assertEquals(0, layout.sideWidth());
                assertTrue(layout.maxBubbleWidth(true, 40) + 40 + 32 < layout.chatWidth());
                assertTrue(layout.maxBubbleWidth(false, 40) + 40 + 32 + 22 < layout.chatWidth());
            }
        }
    }

    @Test
    void automaticChatKeepsTheWorldVisible() {
        for (int width : new int[]{320, 390, 480, 640, 854, 1024, 1920}) {
            for (int height : new int[]{233, 240, 360, 480, 900}) {
                var layout = ChatLayout.measure(width, height, ScaleMode.AUTO, true, false);
                assertTrue(layout.width() <= width * 0.77);
                assertTrue(layout.height() <= height * 0.76);
                assertEquals(0, layout.sideWidth());
                assertTrue(layout.height() >= 176);
            }
        }
    }

    @Test
    void narrowScreensCanReachDetailsWithoutChangingWidePreference() {
        var layout = ChatLayout.measure(320, 240, ScaleMode.AUTO, true, true);
        assertTrue(layout.detailsOnly());
        assertEquals(0, layout.chatWidth());
        var wide = ChatLayout.measure(900, 580, ScaleMode.AUTO, true, true);
        assertFalse(wide.detailsOnly());
        assertEquals(0, wide.sideWidth());
        assertEquals(wide.width(), wide.chatWidth());
    }

    @Test
    void clippedButtonsCannotFireThroughTheHeaderOrComposer() {
        assertTrue(ChatLayout.accessible(42, 15, 42, 80));
        assertTrue(ChatLayout.accessible(107, 15, 42, 80));
        assertFalse(ChatLayout.accessible(41, 15, 42, 80));
        assertFalse(ChatLayout.accessible(108, 15, 42, 80));
    }

    @Test
    void newProfilesStartWithChatAndExistingChoicesSurvive(@TempDir Path dir) throws Exception {
        Path path = dir.resolve("client.json");
        var prefs = ClientPreferences.load(path);
        assertTrue(prefs.profileCollapsed());
        prefs.setProfileCollapsed(false);
        prefs.save(path);
        assertFalse(ClientPreferences.load(path).profileCollapsed());
    }

    @Test
    void reconnectNeverImpliesTheCompanionHasJoined() {
        var empty = AgentSnapshot.empty();
        var task = new TaskState("a", 1, "executing", "goal", "collect_block", null, 1,
                null, null, null, null, null, null, null);
        var joined = new AgentSnapshot("a", 1, "running", "ready", "connected",
                true, true, null, null, null, null, null, null, false, null, task);
        assertEquals(ChatAvailability.OFFLINE, ChatAvailability.of(WsStatus.ERROR, joined));
        assertEquals("连接", ChatAvailability.of(WsStatus.DISCONNECTED, joined).action);
        assertFalse(ChatAvailability.of(WsStatus.RECONNECTING, joined).enabled("hello"));
        assertFalse(ChatAvailability.of(WsStatus.CONNECTED, empty).enabled("hello"));
        var ready = ChatAvailability.of(WsStatus.CONNECTED, joined);
        assertEquals("模拟 · 正在采集", ready.subtitle(joined));
        assertFalse(ready.enabled("  "));
        assertTrue(ready.enabled("你好"));
    }

    @Test
    void packagedBrandIsAvailable() throws Exception {
        try (var in = getClass().getResourceAsStream("/assets/minecompanion_client/icon.png")) {
            assertNotNull(in);
            assertArrayEquals(new byte[]{(byte) 0x89, 'P', 'N', 'G'}, in.readNBytes(4));
        }
    }
}
