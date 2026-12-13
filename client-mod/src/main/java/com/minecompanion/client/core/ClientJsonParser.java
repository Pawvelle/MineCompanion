package com.minecompanion.client.core;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatHistoryPage;
import com.minecompanion.client.core.ClientModels.ConfigEnvelope;
import com.minecompanion.client.core.ClientModels.HelpRequest;
import com.minecompanion.client.core.ClientModels.ItemEntry;
import com.minecompanion.client.core.ClientModels.Position;
import com.minecompanion.client.core.ClientModels.PublicConfig;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsEvent;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Tolerant JSON parser for {@code client-api-v1} HTTP responses and WebSocket frames.
 * Preserves null vs zero values and ignores unknown fields for forward compatibility.
 */
public final class ClientJsonParser {
    private ClientJsonParser() {}

    public static JsonObject parseObject(String json) {
        JsonElement el = JsonParser.parseString(json);
        if (!el.isJsonObject()) {
            throw new IllegalArgumentException("Expected JSON object");
        }
        return el.getAsJsonObject();
    }

    public static AgentSnapshot parseSnapshot(JsonObject obj) {
        String session = strOrEmpty(obj, "session");
        long seq = longOrZero(obj, "seq");
        String lifecycle = strOrDefault(obj, "lifecycle", "idle");
        String model = strOrDefault(obj, "model", "idle");
        String auth = strOrDefault(obj, "auth", "idle");
        boolean simulated = boolOrFalse(obj, "simulated");
        boolean connected = boolOrFalse(obj, "connected");
        Position pos = parsePosition(obj.get("position"));
        String dimension = nullableStr(obj, "dimension");
        Double health = nullableDouble(obj, "health");
        Double food = nullableDouble(obj, "food");
        List<ItemEntry> inventory = parseItemList(obj.get("inventory"), false);
        boolean hasSlots = obj.has("inventory_slots") && !obj.get("inventory_slots").isJsonNull();
        List<ItemEntry> inventorySlots = hasSlots ? parseItemList(obj.get("inventory_slots"), true) : List.of();
        Map<String, ItemEntry> equipment = parseEquipment(obj.get("equipment"));
        TaskState task = parseTask(obj.get("task"));
        return new AgentSnapshot(
                session, seq, lifecycle, model, auth, simulated, connected,
                pos, dimension, health, food, inventory, inventorySlots, hasSlots, equipment, task
        );
    }

    public static ConfigEnvelope parseConfigEnvelope(JsonObject obj) {
        String session = strOrEmpty(obj, "session");
        PublicConfig config = parsePublicConfig(obj.get("config"));
        return new ConfigEnvelope(session, config);
    }

    public static PublicConfig parsePublicConfig(JsonElement el) {
        if (el == null || !el.isJsonObject()) {
            return PublicConfig.defaults();
        }
        JsonObject obj = el.getAsJsonObject();
        boolean nativeChat = boolOrFalse(obj, "native_chat");
        int maxSteps = obj.has("max_steps") && obj.get("max_steps").isJsonPrimitive()
                ? obj.get("max_steps").getAsInt() : 28;
        double eatThreshold = obj.has("eat_threshold") && obj.get("eat_threshold").isJsonPrimitive()
                ? obj.get("eat_threshold").getAsDouble() : 12.0;
        return new PublicConfig(nativeChat, maxSteps, eatThreshold);
    }

    public static ChatHistoryPage parseChatHistory(JsonObject obj) {
        String session = strOrEmpty(obj, "session");
        long seq = longOrZero(obj, "seq");
        List<WsEvent> events = new ArrayList<>();
        if (obj.has("messages") && obj.get("messages").isJsonArray()) {
            for (JsonElement el : obj.getAsJsonArray("messages")) {
                if (el != null && el.isJsonObject()) {
                    events.add(parseWsEvent(el.getAsJsonObject()));
                }
            }
        }
        return new ChatHistoryPage(session, seq, events);
    }

    public static WsEvent parseWsEvent(JsonObject obj) {
        String session = strOrEmpty(obj, "session");
        long seq = longOrZero(obj, "seq");
        String type = strOrEmpty(obj, "type");
        JsonObject data = obj.has("data") && obj.get("data").isJsonObject()
                ? obj.getAsJsonObject("data")
                : new JsonObject();
        return new WsEvent(session, seq, type, data);
    }

    public static Position parsePosition(JsonElement el) {
        if (el == null || !el.isJsonObject()) {
            return null;
        }
        JsonObject obj = el.getAsJsonObject();
        Double x = nullableDouble(obj, "x");
        Double y = nullableDouble(obj, "y");
        Double z = nullableDouble(obj, "z");
        if (x == null || y == null || z == null) {
            return null;
        }
        return new Position(x, y, z);
    }

    public static List<ItemEntry> parseItemList(JsonElement el, boolean expectSlot) {
        if (el == null || !el.isJsonArray()) {
            return List.of();
        }
        JsonArray arr = el.getAsJsonArray();
        List<ItemEntry> items = new ArrayList<>(arr.size());
        for (JsonElement itemEl : arr) {
            if (itemEl == null || !itemEl.isJsonObject()) {
                continue;
            }
            ItemEntry parsed = parseItemEntry(itemEl.getAsJsonObject(), expectSlot);
            if (!parsed.name().isEmpty() && parsed.count() > 0) {
                items.add(parsed);
            }
        }
        return List.copyOf(items);
    }

    public static Map<String, ItemEntry> parseEquipment(JsonElement el) {
        if (el == null || !el.isJsonObject()) {
            return Map.of();
        }
        JsonObject obj = el.getAsJsonObject();
        Map<String, ItemEntry> map = new LinkedHashMap<>();
        for (Map.Entry<String, JsonElement> entry : obj.entrySet()) {
            if (entry.getValue() != null && entry.getValue().isJsonObject()) {
                ItemEntry parsed = parseItemEntry(entry.getValue().getAsJsonObject(), false);
                if (!parsed.name().isEmpty() && parsed.count() > 0) {
                    map.put(entry.getKey(), parsed);
                }
            }
        }
        return map;
    }

    public static ItemEntry parseItemEntry(JsonObject obj, boolean expectSlot) {
        Integer slot = expectSlot ? nullableInt(obj, "slot") : nullableInt(obj, "slot");
        String name = strOrEmpty(obj, "name");
        int count = obj.has("count") && obj.get("count").isJsonPrimitive() ? obj.get("count").getAsInt() : 0;
        Integer durability = nullableInt(obj, "durability_remaining");
        if (durability != null && durability < 0) {
            durability = 0;
        }
        return new ItemEntry(slot, name, count, durability);
    }

    public static TaskState parseTask(JsonElement el) {
        if (el == null || el.isJsonNull() || !el.isJsonObject()) {
            return null;
        }
        JsonObject obj = el.getAsJsonObject();
        return new TaskState(
                nullableStr(obj, "id"),
                nullableInt(obj, "run"),
                nullableStr(obj, "status"),
                nullableStr(obj, "goal"),
                nullableStr(obj, "skill"),
                nullableStr(obj, "phase"),
                nullableInt(obj, "steps"),
                nullableStr(obj, "text"),
                parseHelp(obj.get("help")),
                nullableLong(obj, "model_calls"),
                nullableLong(obj, "recoveries"),
                nullableLong(obj, "prompt_tokens"),
                nullableLong(obj, "completion_tokens"),
                nullableBoolean(obj, "received")
        );
    }

    public static HelpRequest parseHelp(JsonElement el) {
        if (el == null || el.isJsonNull() || !el.isJsonObject()) {
            return null;
        }
        JsonObject obj = el.getAsJsonObject();
        String kind = strOrDefault(obj, "kind", "player");
        String target = nullableStr(obj, "target");
        List<String> options = new ArrayList<>();
        if (obj.has("options") && obj.get("options").isJsonArray()) {
            for (JsonElement opt : obj.getAsJsonArray("options")) {
                if (opt != null && opt.isJsonPrimitive()) {
                    String value = opt.getAsString();
                    if (!value.isBlank()) {
                        options.add(value);
                    }
                }
            }
        }
        int count = obj.has("count") && obj.get("count").isJsonPrimitive() ? obj.get("count").getAsInt() : 1;
        return new HelpRequest(kind, target, options, count);
    }

    public static String strOrEmpty(JsonObject obj, String key) {
        String s = nullableStr(obj, key);
        return s == null ? "" : s;
    }

    public static String strOrDefault(JsonObject obj, String key, String fallback) {
        String s = nullableStr(obj, key);
        return s == null ? fallback : s;
    }

    public static String nullableStr(JsonObject obj, String key) {
        if (obj == null || !obj.has(key) || obj.get(key).isJsonNull()) {
            return null;
        }
        JsonElement el = obj.get(key);
        return el.isJsonPrimitive() ? el.getAsString() : null;
    }

    public static boolean boolOrFalse(JsonObject obj, String key) {
        Boolean b = nullableBoolean(obj, key);
        return b != null && b;
    }

    public static Boolean nullableBoolean(JsonObject obj, String key) {
        if (obj == null || !obj.has(key) || obj.get(key).isJsonNull()) {
            return null;
        }
        JsonElement el = obj.get(key);
        return el.isJsonPrimitive() && el.getAsJsonPrimitive().isBoolean() ? el.getAsBoolean() : null;
    }

    public static long longOrZero(JsonObject obj, String key) {
        Long l = nullableLong(obj, key);
        return l == null ? 0L : l;
    }

    public static Long nullableLong(JsonObject obj, String key) {
        if (obj == null || !obj.has(key) || obj.get(key).isJsonNull()) {
            return null;
        }
        JsonElement el = obj.get(key);
        if (!el.isJsonPrimitive() || !el.getAsJsonPrimitive().isNumber()) {
            return null;
        }
        return el.getAsLong();
    }

    public static Integer nullableInt(JsonObject obj, String key) {
        if (obj == null || !obj.has(key) || obj.get(key).isJsonNull()) {
            return null;
        }
        JsonElement el = obj.get(key);
        if (!el.isJsonPrimitive() || !el.getAsJsonPrimitive().isNumber()) {
            return null;
        }
        return el.getAsInt();
    }

    public static Double nullableDouble(JsonObject obj, String key) {
        if (obj == null || !obj.has(key) || obj.get(key).isJsonNull()) {
            return null;
        }
        JsonElement el = obj.get(key);
        if (!el.isJsonPrimitive() || !el.getAsJsonPrimitive().isNumber()) {
            return null;
        }
        return el.getAsDouble();
    }
}
