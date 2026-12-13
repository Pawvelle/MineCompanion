package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.*;

import com.minecompanion.client.core.ClientModels.HelpRequest;
import com.minecompanion.client.core.ClientModels.ItemEntry;
import com.minecompanion.client.core.ClientModels.TaskState;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class InventoryAndHelpViewModelTest {

    @Test
    void buildsReadOnlySlotsWithoutDuplicatingOffhandOrArmor() {
        CompanionStore store = new CompanionStore();
        ClientModels.AgentSnapshot snap = new ClientModels.AgentSnapshot(
                "sess-inv",
                12L,
                "running",
                "ready",
                "connected",
                false,
                true,
                new ClientModels.Position(1.0, 64.0, 2.0),
                "overworld",
                20.0,
                20.0,
                List.of(
                        new ItemEntry(null, "iron_helmet", 1, 140),
                        new ItemEntry(null, "stone_pickaxe", 1, 110)
                ),
                List.of(
                        new ItemEntry(5, "iron_helmet", 1, 140),
                        new ItemEntry(36, "stone_pickaxe", 1, 110),
                        new ItemEntry(45, "torch", 12, null)
                ),
                true,
                Map.of(
                        "head", new ItemEntry(null, "iron_helmet", 1, 140),
                        "hand", new ItemEntry(null, "stone_pickaxe", 1, 110),
                        "off-hand", new ItemEntry(null, "torch", 12, null)
                ),
                null
        );
        store.applyHttpSnapshot(snap);
        ClientModels.InventoryViewModel vm = store.inventoryView();
        assertTrue(vm.slotMode());
        assertEquals(3, vm.slots().size());
        assertEquals("iron_helmet", vm.slot(5).name());
        assertEquals("stone_pickaxe", vm.mainHand().name());
        assertEquals(12, vm.offHand().count());
        assertNull(vm.offHand().durabilityRemaining());
    }

    @Test
    void helpCardLogicHandlesAllSixKinds() {
        for (String kind : List.of("tool", "materials", "mine", "route", "player", "safety")) {
            TaskState task = new TaskState(
                    "t1", 1, "waiting_for_player", "协助目标", null, null, 0, null,
                    new HelpRequest(kind, "raw_iron", List.of("stone_pickaxe"), 1),
                    null, null, null, null, null
            );
            HelpCardLogic.HelpCardModel card = HelpCardLogic.fromTask(task);
            assertNotNull(card);
            assertEquals(kind, card.kind());
            boolean expectedFollow = switch (kind) {
                case "mine", "route", "player", "safety" -> true;
                default -> false;
            };
            assertEquals(expectedFollow, card.showFollowMeAction());
        }
    }
}
