package com.minecompanion.client.mc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.minecompanion.client.mc.ArchitectService.Cell;
import com.minecompanion.client.mc.ArchitectService.Change;
import com.minecompanion.client.mc.ArchitectService.Column;
import com.minecompanion.client.mc.ArchitectService.ErrorResponse;
import com.minecompanion.client.mc.ArchitectService.Pos;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

/** In-memory world double. The HTTP transport and actual game are tested separately. */
class ArchitectServiceTest {
    private static final String WORLD = "test-world";
    private static final String DIM = "minecraft:overworld";
    private static final String PLAN = "a".repeat(64);
    private static final String BOX = "[0,64,0,3,65,3]";
    private static final String FIRST = "[0,64,0,\"air\",\"blue_concrete\"]";
    private static final String SECOND = "[1,64,0,\"air\",\"glass\"]";
    private static final String REMOVE = "[0,64,0,\"blue_concrete\",\"air\"]";
    private static final Pos A = new Pos(0, 64, 0);
    private static final Pos B = new Pos(1, 64, 0);
    private final ArchitectService service = new ArchitectService(WORLD, "test-save");
    private final MockWorld mock = new MockWorld();

    private static final class MockWorld implements ArchitectService.World {
        boolean writable = true;
        String dimension = DIM;
        Pos guarded, unknown, entity;
        int writes;
        Set<Integer> reject = Set.of();
        final Map<Pos, String> blocks = new HashMap<>();

        public int minY() { return -64; }
        public int maxY() { return 319; }
        public String dimension() { return dimension; }
        public int dataVersion() { return 4786; }
        public boolean canWrite() { return writable; }
        public Pos player() { return new Pos(0, 64, 0); }
        public Column surface(int x, int z) {
            return x == 1 ? null : new Column(63, "stone", "minecraft:plains", false);
        }
        public Cell read(Pos pos) {
            if (pos.equals(unknown)) return null;
            return new Cell(blocks.getOrDefault(pos, "air"), pos.equals(guarded),
                    pos.equals(entity), 7, 13);
        }
        public boolean replace(Change change) {
            if (reject.contains(++writes)) return false;
            if (!read(change.pos()).state().equals(change.before())) return false;
            blocks.put(change.pos(), change.after());
            return true;
        }
    }

    private JsonObject payload(String extra) {
        return JsonParser.parseString("""
                {"world":"%s","dimension":"%s",%s}
                """.formatted(WORLD, DIM, extra)).getAsJsonObject();
    }

    private JsonObject request(String key, String value) {
        return payload("\"plan\":\"" + PLAN + "\",\"bounds\":" + BOX
                + ",\"" + key + "\":" + value);
    }

    private void approve(int count) {
        var reply = service.request("/authorize", request("count", "" + count), mock);
        assertEquals(true, reply.get("authorized"));
    }

    private void apply(String... rows) {
        var args = request("changes", "[" + String.join(",", rows) + "]");
        var reply = service.request("/apply", args, mock);
        assertEquals(rows.length, reply.get("changed"));
    }

    private void denied(String expected, Runnable action) {
        ErrorResponse error = assertThrows(ErrorResponse.class, action::run);
        assertEquals(expected, error.getMessage());
    }

    @Test
    void surveyAndReadDoNotInventUnknownAirOrTouchAnything() {
        mock.writable = false;
        mock.unknown = B;
        var area = payload("\"x\":0,\"z\":0,\"width\":2,\"depth\":1");
        var cols = service.request("/survey", area, mock);
        assertEquals(List.of(List.of(0, 63, 0, "stone", "minecraft:plains", false)),
                cols.get("columns"));
        var cells = service.request("/read", payload("\"positions\":[[0,64,0],[1,64,0]]"), mock);
        assertEquals(List.of(List.of(0, 64, 0, "air", false, false, 7, 13)), cells.get("blocks"));
        area.addProperty("width", 99999999);
        denied("survey_size", () -> service.request("/survey", area, mock));
        denied("outside_local_area", () -> service.request("/read",
                payload("\"positions\":[[129,64,0]]"), mock));
        denied("outside_world_height", () -> service.request("/read",
                payload("\"positions\":[[0,-65,0]]"), mock));
        denied("permission_denied", () -> approve(1));
        assertEquals(0, mock.writes);
    }

    @Test
    void bothApprovalAndEachWriteCheckScopeAndAuthority() {
        denied("approval_required", () -> apply(FIRST));
        approve(1);
        denied("plan_changed", () -> approve(2));
        denied("count_exceeded", () -> apply(FIRST, SECOND));
        denied("duplicate_position", () -> apply(FIRST, FIRST));
        denied("outside_plan", () -> apply(FIRST.replace("64", "66")));
        denied("invalid_transition", () -> apply(FIRST.replace("blue_concrete", "lava")));
        denied("invalid_transition", () -> apply(FIRST.replace("air", "stone")));
        denied("ownership_conflict", () -> apply(REMOVE));
        var body = request("changes", "[" + FIRST + "]");
        body.add("bounds", JsonParser.parseString("[0,64,0,4,65,3]"));
        denied("plan_changed", () -> service.request("/apply", body, mock));
        body.addProperty("world", "different");
        denied("world_changed", () -> service.request("/apply", body, mock));
        mock.dimension = "minecraft:the_end";
        denied("dimension_changed", () -> apply(FIRST));
        body.addProperty("world", WORLD);
        body.addProperty("dimension", mock.dimension);
        denied("plan_changed", () -> service.request("/apply", body, mock));
        mock.dimension = DIM;
        mock.writable = false;
        denied("permission_denied", () -> apply(FIRST));
        assertEquals(0, mock.writes);
    }

    @Test
    void preflightProtectsUnknownsEntitiesAndConcurrentChangesAcrossWholeBatch() {
        approve(2);
        mock.unknown = B;
        denied("unknown_block", () -> apply(FIRST, SECOND));
        mock.unknown = null;
        mock.entity = B;
        denied("protected_block", () -> apply(FIRST, SECOND));
        mock.entity = null;
        mock.guarded = B;
        denied("protected_block", () -> apply(FIRST, SECOND));
        mock.guarded = null;
        mock.blocks.put(B, "glass");
        denied("block_changed", () -> apply(FIRST, SECOND));
        assertEquals(0, mock.writes);
    }

    @Test
    void idempotentRetriesAndReauthorizationNeverResetTheLedger() {
        approve(2);
        apply(FIRST);
        approve(2);
        apply(FIRST, SECOND);
        assertEquals(2, mock.writes);
        mock.blocks.put(A, "glass");
        denied("block_changed", () -> apply(REMOVE));
        mock.blocks.put(A, "blue_concrete");
        apply(REMOVE);
        apply(REMOVE);
        assertEquals(3, mock.writes);
        assertEquals("air", mock.read(A).state());
        denied("ownership_conflict", () -> apply(FIRST));
        assertEquals("glass", mock.read(B).state());
    }

    @Test
    void rollbackAlreadyRemovedByAnotherPartyIsNotReportedAsSuccess() {
        approve(1);
        apply(FIRST);
        mock.blocks.remove(A);
        denied("block_changed", () -> apply(REMOVE));
        assertEquals(1, mock.writes);
    }

    @Test
    void rollbackCannotEraseTheSameMaterialPlacedLaterByAnotherPlan() {
        approve(1);
        apply(FIRST);
        mock.blocks.remove(A);
        var next = request("count", "1");
        var placement = request("changes", "[" + FIRST + "]");
        next.addProperty("plan", "b".repeat(64));
        placement.addProperty("plan", "b".repeat(64));
        service.request("/authorize", next, mock);
        service.request("/apply", placement, mock);
        denied("ownership_conflict", () -> apply(REMOVE));
        assertEquals("blue_concrete", mock.read(A).state());
    }

    @Test
    void interruptedBatchCompensatesAndAllowsRetry() {
        approve(2);
        mock.reject = Set.of(2);
        denied("write_failed", () -> apply(FIRST, SECOND));
        assertEquals("air", mock.read(A).state());
        assertEquals("air", mock.read(B).state());
        apply(FIRST, SECOND);
        assertEquals("blue_concrete", mock.read(A).state());
        assertEquals("glass", mock.read(B).state());
    }

    @Test
    void failedCompensationPreservesIntactWriteForExplicitRollback() {
        approve(2);
        mock.reject = Set.of(2, 3);
        denied("partial_write_recheck", () -> apply(FIRST, SECOND));
        assertEquals("blue_concrete", mock.read(A).state());
        assertEquals("air", mock.read(B).state());
        apply(REMOVE);
        assertTrue(mock.blocks.values().stream().allMatch("air"::equals));
    }
}
