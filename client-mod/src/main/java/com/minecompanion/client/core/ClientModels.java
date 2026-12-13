package com.minecompanion.client.core;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Immutable data records mirroring the frozen {@code client-api-v1} contract.
 */
public final class ClientModels {
    private ClientModels() {}

    public enum WsStatus {
        DISCONNECTED,
        CONNECTING,
        CONNECTED,
        RECONNECTING,
        ERROR
    }

    public enum MessageRole {
        PLAYER,
        COMPANION,
        SYSTEM
    }

    public enum MessageStatus {
        SENDING,
        RECEIVED,
        STREAMING,
        COMPLETED,
        INTERRUPTED,
        FAILED
    }

    public record Position(double x, double y, double z) {}

    public record ItemEntry(Integer slot, String name, int count, Integer durabilityRemaining) {
        public ItemEntry {
            name = name == null ? "" : name;
            count = Math.max(0, count);
        }
    }

    public record HelpRequest(String kind, String target, List<String> options, int count) {
        public HelpRequest {
            kind = kind == null ? "player" : kind;
            options = options == null ? List.of() : List.copyOf(options);
            count = Math.max(1, count);
        }
    }

    public record TaskState(
            String id,
            Integer run,
            String status,
            String goal,
            String skill,
            String phase,
            Integer steps,
            String progressText,
            HelpRequest help,
            Long modelCalls,
            Long recoveries,
            Long promptTokens,
            Long completionTokens,
            Boolean received
    ) {
        public boolean isActive() {
            if (status == null) {
                return false;
            }
            return switch (status) {
                case "planning", "executing", "running" -> true;
                default -> false;
            };
        }

        public boolean isPausedOrWaiting() {
            return "paused".equals(status) || "waiting_for_player".equals(status);
        }

        public boolean isWaitingForPlayer() {
            return "waiting_for_player".equals(status);
        }
    }

    public record AgentSnapshot(
            String session,
            long seq,
            String lifecycle,
            String model,
            String auth,
            boolean simulated,
            boolean connected,
            Position position,
            String dimension,
            Double health,
            Double food,
            List<ItemEntry> inventory,
            List<ItemEntry> inventorySlots,
            boolean hasInventorySlotsField,
            Map<String, ItemEntry> equipment,
            TaskState task
    ) {
        public AgentSnapshot {
            inventory = inventory == null ? List.of() : List.copyOf(inventory);
            inventorySlots = inventorySlots == null ? List.of() : List.copyOf(inventorySlots);
            equipment = equipment == null ? Map.of() : Collections.unmodifiableMap(new LinkedHashMap<>(equipment));
        }

        public static AgentSnapshot empty() {
            return new AgentSnapshot(
                    "", 0L, "idle", "idle", "idle", false, false,
                    null, null, null, null, List.of(), List.of(), false, Map.of(), null
            );
        }
    }

    public record PublicConfig(boolean nativeChat, int maxSteps, double eatThreshold) {
        public static PublicConfig defaults() {
            return new PublicConfig(false, 28, 12.0);
        }
    }

    public record ChatMessage(
            String id,
            long seq,
            MessageRole role,
            String from,
            String origin,
            String text,
            MessageStatus status,
            long createdAtMs,
            long completedAtMs,
            boolean proactive,
            String linkedHelpTaskId,
            String errorText
    ) {
        public ChatMessage withTextAndStatus(String newText, MessageStatus newStatus, long newSeq, long completedAt) {
            return new ChatMessage(
                    id, Math.max(seq, newSeq), role, from, origin,
                    newText, newStatus, createdAtMs, completedAt, proactive, linkedHelpTaskId, errorText
            );
        }

        public ChatMessage withSeqAndStatus(long newSeq, MessageStatus newStatus) {
            return new ChatMessage(
                    id, Math.max(seq, newSeq), role, from, origin,
                    text, newStatus, createdAtMs, completedAtMs, proactive, linkedHelpTaskId, errorText
            );
        }

        public ChatMessage withError(String message) {
            return new ChatMessage(
                    id, seq, role, from, origin,
                    text, MessageStatus.FAILED, createdAtMs, completedAtMs, proactive, linkedHelpTaskId, message
            );
        }
    }

    public record ChatHistoryPage(String session, long seq, List<WsEvent> messages) {
        public ChatHistoryPage {
            messages = messages == null ? List.of() : List.copyOf(messages);
        }
    }

    public record ConfigEnvelope(String session, PublicConfig config) {}

    public record CommandOutcome(
            String id,
            boolean accepted,
            boolean duplicate,
            Boolean confirmed,
            PublicConfig config,
            String errorCode,
            String updatedSession,
            String localizedMessage
    ) {
        public boolean isOk() {
            return errorCode == null && accepted;
        }
    }

    public record WsEvent(String session, long seq, String type, com.google.gson.JsonObject data) {}

    /**
     * Read-only view model derived exclusively from backend inventory_slots / inventory / equipment.
     * Slot ranges follow Minecraft Player Inventory window conventions:
     * 0: crafting output, 1-4: crafting grid, 5-8: head/torso/legs/feet,
     * 9-35: main inventory (27), 36-44: hotbar (9), 45: off-hand.
     */
    public record InventoryViewModel(
            boolean slotMode,
            Map<Integer, ItemEntry> slots,
            List<ItemEntry> aggregatedItems,
            Map<String, ItemEntry> equipment
    ) {
        public ItemEntry slot(int index) {
            return slots.get(index);
        }

        public ItemEntry mainHand() {
            return equipment.get("hand");
        }

        public ItemEntry offHand() {
            ItemEntry bySlot = slots.get(45);
            return bySlot != null ? bySlot : equipment.get("off-hand");
        }
    }
}
