package com.minecompanion.client.mc;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Pattern;

/** Session ledger and policy. All operations run on the integrated server thread. */
final class ArchitectService {
    record Pos(int x, int y, int z) {
        List<Integer> vector() { return List.of(x, y, z); }
    }

    record Bounds(Pos min, Pos max) {
        boolean contains(Pos p) {
            return min.x <= p.x && p.x <= max.x && min.y <= p.y && p.y <= max.y
                    && min.z <= p.z && p.z <= max.z;
        }
    }

    record Column(int y, String block, String biome, boolean guarded) {}
    record Cell(String state, boolean guarded, boolean blockEntity, int blockLight, int skyLight) {}
    record Change(Pos pos, String before, String after) {}

    interface World {
        String dimension();
        int dataVersion();
        int minY();
        int maxY();
        Pos player();
        boolean canWrite();
        Column surface(int x, int z); // null iff unknown
        Cell read(Pos pos);           // null iff unknown
        boolean replace(Change change);
    }

    static final class ErrorResponse extends RuntimeException {
        final int status;
        ErrorResponse(int status, String code) {
            super(code);
            this.status = status;
        }
    }

    private static void check(boolean valid, int status, String code) {
        if (!valid) throw new ErrorResponse(status, code);
    }

    private static final class Plan {
        final String dimension;
        final Bounds bounds;
        final int count;
        final Map<Pos, String> placed = new HashMap<>();
        final Set<Pos> removed = new HashSet<>();
        boolean undo;

        Plan(String dimension, Bounds bounds, int count) {
            this.dimension = dimension;
            this.bounds = bounds;
            this.count = count;
        }

        void record(Change change, boolean rollback) {
            if (rollback) {
                undo = true;
                removed.add(change.pos);
            } else {
                placed.put(change.pos, change.after);
            }
        }
    }

    private static final Pattern DIGEST = Pattern.compile("[a-f0-9]{64}");
    private static final Pattern INTEGER = Pattern.compile("-?(0|[1-9][0-9]{0,7})");
    private static final Set<String> MATERIALS = materials();
    private final Map<String, Plan> plans = new HashMap<>();
    private final Map<String, Map<Pos, Plan>> ownership = new HashMap<>();
    private final String world;
    private final String saveKey;
    private int recorded;

    ArchitectService(String world, String saveKey) {
        this.world = world;
        this.saveKey = saveKey;
    }

    private static Set<String> materials() {
        Set<String> names = new TreeSet<>(List.of(
                "sea_lantern", "glowstone", "glass", "bricks", "stone", "smooth_quartz",
                "stone_bricks", "terracotta", "quartz_block", "smooth_sandstone",
                "cut_sandstone", "sandstone", "gold_block", "lapis_block", "iron_block"));
        for (String color : List.of("white", "orange", "magenta", "light_blue", "yellow",
                "lime", "pink", "gray", "light_gray", "cyan", "purple", "blue", "brown",
                "green", "red", "black")) {
            names.add(color + "_concrete");
        }
        for (String wood : List.of("oak", "spruce", "birch", "jungle", "acacia", "dark_oak",
                "mangrove", "cherry", "bamboo", "pale_oak", "crimson", "warped")) {
            names.add(wood + "_planks");
        }
        return Set.copyOf(names);
    }

    private static int number(JsonElement elem) {
        check(elem != null && elem.isJsonPrimitive() && elem.getAsJsonPrimitive().isNumber()
                && INTEGER.matcher(elem.getAsString()).matches(), 400, "integer_required");
        return elem.getAsInt();
    }

    private static String text(JsonElement elem) {
        check(elem != null && elem.isJsonPrimitive() && elem.getAsJsonPrimitive().isString(),
                400, "string_required");
        return elem.getAsString();
    }

    private static JsonArray array(JsonElement elem, int min, int max) {
        check(elem != null && elem.isJsonArray(), 400, "array_required");
        var values = elem.getAsJsonArray();
        check(min <= values.size() && values.size() <= max, 400, "invalid_length");
        return values;
    }

    private static Pos position(JsonArray row, int start) {
        return new Pos(number(row.get(start)), number(row.get(start + 1)), number(row.get(start + 2)));
    }

    private static void fields(JsonObject data, String... names) {
        check(data.keySet().equals(Set.of(names)), 400, "invalid_fields");
    }

    private static void near(World view, int x, int z) {
        Pos player = view.player();
        check(Math.abs(x - player.x) <= 128 && Math.abs(z - player.z) <= 128,
                409, "outside_local_area");
    }

    private static void inside(World view, Pos p) {
        near(view, p.x, p.z);
        check(view.minY() <= p.y && p.y <= view.maxY(), 409, "outside_world_height");
    }

    Map<String, ?> request(String path, JsonObject data, World view) {
        check(world.equals(text(data.get("world"))), 409, "world_changed");
        if (path.equals("/info")) {
            fields(data, "world");
            return Map.of("world", world, "saveKey", saveKey, "dimension", view.dimension(),
                    "player", view.player().vector(), "min_y", view.minY(), "max_y", view.maxY(),
                    "can_write", view.canWrite(), "data_version", view.dataVersion(),
                    "materials", new TreeSet<>(MATERIALS));
        }
        check(view.dimension().equals(text(data.get("dimension"))), 409, "dimension_changed");
        return switch (path) {
            case "/survey" -> survey(data, view);
            case "/read" -> read(data, view);
            case "/authorize", "/apply" -> edit(path, data, view);
            default -> throw new ErrorResponse(404, "unknown_request");
        };
    }

    private Map<String, ?> survey(JsonObject data, World view) {
        fields(data, "world", "dimension", "x", "z", "width", "depth");
        int x = number(data.get("x")), z = number(data.get("z"));
        int width = number(data.get("width")), depth = number(data.get("depth"));
        check(width > 0 && depth > 0 && (long) width * depth <= 16641, 400, "survey_size");
        near(view, x, z);
        near(view, x + width - 1, z + depth - 1);
        var columns = new ArrayList<List<?>>();
        for (int i = x; i < x + width; i++) {
            for (int k = z; k < z + depth; k++) {
                Column top = view.surface(i, k);
                if (top != null) {
                    columns.add(List.of(i, top.y, k, top.block, top.biome, top.guarded));
                }
            }
        }
        return Map.of("columns", columns);
    }

    private Map<String, ?> read(JsonObject data, World view) {
        fields(data, "world", "dimension", "positions");
        var rows = new ArrayList<List<?>>();
        for (JsonElement item : array(data.get("positions"), 1, 1024)) {
            Pos p = position(array(item, 3, 3), 0);
            inside(view, p);
            Cell cell = view.read(p);
            if (cell != null) {
                rows.add(List.of(p.x, p.y, p.z, cell.state, cell.guarded, cell.blockEntity,
                        cell.blockLight, cell.skyLight));
            }
        }
        return Map.of("blocks", rows);
    }

    private Map<String, ?> edit(String path, JsonObject data, World view) {
        check(view.canWrite(), 403, "permission_denied");
        boolean approve = path.equals("/authorize");
        fields(data, "world", "dimension", "plan", "bounds", approve ? "count" : "changes");
        String id = text(data.get("plan"));
        check(DIGEST.matcher(id).matches(), 400, "invalid_plan");
        JsonArray range = array(data.get("bounds"), 6, 6);
        Bounds bounds = new Bounds(position(range, 0), position(range, 3));
        check(bounds.contains(bounds.min), 400, "invalid_bounds");
        inside(view, bounds.min);
        inside(view, bounds.max);
        Plan plan = plans.get(id);
        if (plan != null) {
            check(plan.bounds.equals(bounds) && plan.dimension.equals(view.dimension()),
                    409, "plan_changed");
        }
        if (approve) {
            int count = number(data.get("count"));
            check(count > 0 && count <= 250000, 400, "invalid_count");
            if (plan == null) {
                check(plans.size() < 128, 409, "too_many_plans");
                plans.put(id, new Plan(view.dimension(), bounds, count));
            } else {
                check(plan.count == count, 409, "plan_changed");
            }
            return Map.of("authorized", true);
        }
        check(plan != null, 403, "approval_required");
        var items = array(data.get("changes"), 1, 256);
        var seen = new HashSet<Pos>();
        var edits = new ArrayList<Change>();
        boolean undo = false;
        for (JsonElement item : items) {
            JsonArray row = array(item, 5, 5);
            Pos pos = position(row, 0);
            check(bounds.contains(pos), 409, "outside_plan");
            check(seen.add(pos), 400, "duplicate_position");
            String before = text(row.get(3)), after = text(row.get(4));
            if (seen.size() == 1) undo = after.equals("air");
            check(undo ? after.equals("air") && MATERIALS.contains(before)
                            : before.equals("air") && MATERIALS.contains(after),
                    400, "invalid_transition");
            String owner = plan.placed.get(pos);
            if (owner != null) {
                check(ownership.get(plan.dimension).get(pos) == plan, 409, "ownership_conflict");
            }
            check(undo ? before.equals(owner) : !plan.undo && (owner == null || after.equals(owner)),
                    409, "ownership_conflict");
            Cell cell = view.read(pos);
            check(cell != null, 409, "unknown_block");
            check(!cell.guarded && !cell.blockEntity, 409, "protected_block");
            boolean retry = undo ? plan.removed.contains(pos) : owner != null;
            check(cell.state.equals(retry ? after : before), 409, "block_changed");
            if (!retry) edits.add(new Change(pos, before, after));
        }
        check(undo || plan.placed.size() + edits.size() <= plan.count, 409, "count_exceeded");
        check(undo || recorded + edits.size() <= 500000, 409, "ledger_full");
        commit(view, plan, edits, undo);
        return Map.of("changed", items.size());
    }

    private void remember(Plan plan, Change change, boolean undo) {
        plan.record(change, undo);
        if (!undo) {
            ownership.computeIfAbsent(plan.dimension, key -> new HashMap<>()).put(change.pos, plan);
            recorded++;
        }
    }

    private void commit(World view, Plan plan, List<Change> edits, boolean undo) {
        // Preflight of the whole batch above and conditional writes execute in one server task.
        // If a hook rejects a write, restore only our own intact writes, in reverse order.
        var attempted = new ArrayList<Change>();
        try {
            for (Change change : edits) {
                attempted.add(change);
                check(view.replace(change), 409, "write_failed");
            }
        } catch (RuntimeException failure) {
            boolean partial = false;
            for (Change change : attempted.reversed()) {
                try {
                    var current = view.read(change.pos);
                    if (current != null && current.state.equals(change.before)) continue;
                    if (current != null && current.state.equals(change.after)) {
                        if (view.replace(new Change(change.pos, change.after, change.before))) continue;
                        remember(plan, change, undo);
                    }
                } catch (RuntimeException ignored) {
                    // A read or restore can itself fail. Never claim success in this case.
                }
                partial = true;
            }
            if (partial) throw new ErrorResponse(409, "partial_write_recheck");
            throw failure;
        }
        for (Change change : edits) remember(plan, change, undo);
    }
}
