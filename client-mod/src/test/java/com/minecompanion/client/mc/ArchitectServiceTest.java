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
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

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
    private static final String SAVE = "b".repeat(64);
    private final UUID owner = UUID.randomUUID();
    @TempDir Path root;
    private ArchitectService service;
    private final MockWorld mock = new MockWorld();

    private ArchitectService open(String session, UUID local, String save) {
        return new ArchitectService(session, save,
                new ArchitectJournal(root, root.resolve("save"), save, local));
    }

    @BeforeEach
    void setup() throws IOException {
        Files.createDirectory(root.resolve("save"));
        service = open(WORLD, owner, SAVE);
    }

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

    private Map<String, ?> info(ArchitectService server, String session) {
        var args = new JsonObject();
        args.addProperty("world", session);
        return server.request("/info", args, mock);
    }

    @Test
    void openingAndPlanningNeverCreateMetadataOrGrantAccess() throws IOException {
        assertEquals(List.of(), info(service, WORLD).get("resumed_plans"));
        var resume = request("count", "1");
        resume.addProperty("resume", true);
        denied("resume_mismatch", () -> service.request("/authorize", resume, mock));
        try (var files = Files.walk(root)) {
            assertEquals(0, files.filter(Files::isRegularFile).count());
        }
    }

    @Test
    void gameRestartRequiresNewWorldIdAndExplicitReapprovalToUndo() {
        approve(1);
        apply(FIRST);
        var restarted = open("next", owner, SAVE);
        assertEquals(List.of(PLAN), info(restarted, "next").get("resumed_plans"));
        var approve = request("count", "1");
        var undo = request("changes", "[" + REMOVE + "]");
        denied("world_changed", () -> restarted.request("/authorize", approve, mock));
        undo.addProperty("world", "next");
        approve.addProperty("world", "next");
        denied("approval_required", () -> restarted.request("/apply", undo, mock));
        denied("resume_mismatch", () -> restarted.request("/authorize", approve, mock));
        approve.addProperty("resume", true);
        restarted.request("/authorize", approve, mock);
        restarted.request("/apply", undo, mock);
        assertEquals("air", mock.read(A).state());
        service = open(WORLD, owner, SAVE);
        approve.addProperty("world", WORLD);
        service.request("/authorize", approve, mock);
        apply(REMOVE);
        assertEquals(2, mock.writes);
    }

    @Test
    void foreignOwnerMovedWorldOrTamperedRecordCannotConferOwnership() throws IOException {
        approve(1);
        apply(FIRST);
        for (var changed : List.of(open(WORLD, UUID.randomUUID(), SAVE),
                open(WORLD, owner, "c".repeat(64)))) {
            assertEquals(false, info(changed, WORLD).get("can_write"));
            assertEquals(List.of(), info(changed, WORLD).get("resumed_plans"));
        }
        Path ledger = root.resolve("architect-v1-" + SAVE + ".ledger");
        byte[] bytes = Files.readAllBytes(ledger);
        bytes[bytes.length - 1] ^= 1;
        Files.write(ledger, bytes);
        service = open(WORLD, owner, SAVE);
        denied("journal_unavailable", () -> approve(1));
        assertEquals(List.of(), info(service, WORLD).get("resumed_plans"));
    }

    @Test
    void changedDirectoryContentsOrMissingLocalKeyNeverRegenerateProof() throws IOException {
        approve(1);
        apply(FIRST);
        Path marker = root.resolve("save/.minecompanion-architect-v1");
        byte[] original = Files.readAllBytes(marker);
        Files.write(marker, new byte[32]);
        assertEquals(false, info(open(WORLD, owner, SAVE), WORLD).get("can_write"));
        Files.write(marker, original);
        Files.delete(root.resolve("architect-v1.key"));
        service = open(WORLD, owner, SAVE);
        denied("journal_unavailable", () -> approve(1));
        assertTrue(Files.notExists(root.resolve("architect-v1.key")));
    }

    @Test
    void persistenceFailureCompensatesBeforeReportingAnError() throws IOException {
        approve(1);
        Files.delete(root.resolve("architect-v1-" + SAVE + ".ledger"));
        denied("journal_unavailable", () -> apply(FIRST));
        assertEquals("air", mock.read(A).state());
        assertEquals(false, info(service, WORLD).get("can_write"));
    }

    private String exchange(String original, String target) {
        return "[0,64,0,\"" + original + "\",\"" + target + "\"]";
    }

    @Test
    void dryShapeOverCoverRequiresExactSignedPreimageEvenAfterRestart() {
        String grass = "snow[layers=3]";
        String step = "stone_brick_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]";
        mock.blocks.put(A, grass);
        approve(1);
        denied("invalid_transition", () -> apply(exchange(grass,
                step.replace("waterlogged=false", "waterlogged=true"))));
        denied("block_changed", () -> apply(exchange("snow[layers=1]", step)));
        apply(exchange(grass, step));
        apply(exchange(grass, step));
        assertEquals(step, mock.read(A).state());
        denied("original_conflict", () -> apply(exchange(step, "air")));
        denied("original_conflict", () -> apply(exchange("air", step)));
        service = open(WORLD, owner, SAVE);
        var resume = request("count", "1");
        resume.addProperty("resume", true);
        service.request("/authorize", resume, mock);
        denied("original_conflict", () -> apply(exchange(step, "short_grass")));
        apply(exchange(step, grass));
        apply(exchange(step, grass));
        assertEquals(grass, mock.read(A).state());
        assertEquals(2, mock.writes);
        assertEquals(List.of(PLAN), info(open(WORLD, owner, SAVE), WORLD).get("resumed_plans"));
    }

    @Test
    void removalOnlyCoversWhitelistedVegetationAndCannotMintPlants() {
        approve(2);
        denied("ownership_conflict", () -> apply(exchange("air", "dandelion")));
        denied("invalid_transition", () -> apply(exchange("grass_block[snowy=false]", "air")));
        denied("invalid_transition", () -> apply(exchange("chest", "stone")));
        denied("invalid_transition", () -> apply(exchange("water", "stone")));
        denied("invalid_transition", () -> apply(exchange("dirt", "sand")));
        mock.blocks.put(A, "short_grass");
        mock.guarded = A;
        denied("protected_block", () -> apply(exchange("short_grass", "air")));
        mock.guarded = null;
        apply(exchange("short_grass", "air"), SECOND);
        assertEquals("air", mock.read(A).state());
        apply(exchange("air", "short_grass"), "[1,64,0,\"glass\",\"air\"]");
        assertEquals("short_grass", mock.read(A).state());
    }

    @Test
    void failureMidBatchRestoresNonAirWithoutIssuingReceipts() {
        String soil = "grass_block[snowy=true]";
        mock.blocks.put(A, soil);
        approve(2);
        mock.reject = Set.of(2);
        denied("write_failed", () -> apply(exchange(soil, "stone"), SECOND));
        assertEquals(soil, mock.read(A).state());
        assertEquals(List.of(), info(open(WORLD, owner, SAVE), WORLD).get("resumed_plans"));
    }
}
