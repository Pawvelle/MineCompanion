package com.minecompanion.client.mc;

import com.minecompanion.client.mc.ArchitectService.Cell;
import com.minecompanion.client.mc.ArchitectService.Change;
import com.minecompanion.client.mc.ArchitectService.Column;
import com.minecompanion.client.mc.ArchitectService.ErrorResponse;
import com.minecompanion.client.mc.ArchitectService.Pos;
import java.util.UUID;
import java.util.stream.Collectors;
import net.minecraft.SharedConstants;
import net.minecraft.client.server.IntegratedServer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.permissions.Permissions;
import net.minecraft.server.players.NameAndId;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.LightLayer;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;

/** A fresh, server-thread-only view of the integrated server's local owner. */
final class ArchitectWorld implements ArchitectService.World {
    private final ServerPlayer owner;
    private final ServerLevel level;
    private final Pos player;

    ArchitectWorld(IntegratedServer server, UUID localPlayer) {
        if (!server.isSameThread() || !server.isRunning() || server.isStopped()
                || !server.isSingleplayer() || !"26.1".equals(server.getServerVersion())) {
            throw new ErrorResponse(409, "server_unavailable");
        }
        owner = server.getPlayerList().getPlayer(localPlayer);
        if (owner == null || !owner.isAlive() || owner.isRemoved()
                || !server.isSingleplayerOwner(new NameAndId(owner.getGameProfile()))) {
            throw new ErrorResponse(409, "owner_unavailable");
        }
        level = owner.level();
        var feet = owner.blockPosition();
        player = new Pos(feet.getX(), feet.getY(), feet.getZ());
    }

    public Pos player() { return player; }
    public String dimension() { return level.dimension().identifier().toString(); }
    public int dataVersion() { return SharedConstants.getCurrentVersion().dataVersion().version(); }
    public int minY() { return level.getMinY(); }
    public int maxY() { return level.getMaxY(); }

    public boolean canWrite() {
        return owner.isCreative() && owner.mayBuild() && !owner.isSpectator()
                && owner.permissions().hasPermission(Permissions.COMMANDS_ADMIN);
    }

    private static String name(BlockState state) {
        var id = BuiltInRegistries.BLOCK.getKey(state.getBlock());
        return "minecraft".equals(id.getNamespace()) ? id.getPath() : id.toString();
    }

    private static String describe(BlockState state) {
        if (state.getProperties().isEmpty()) return name(state);
        return name(state) + state.getValues()
                .map(value -> value.property().getName() + "=" + value.valueName())
                .sorted().collect(Collectors.joining(",", "[", "]"));
    }

    private LevelChunk loaded(int x, int z) {
        return level.getChunkSource().getChunkNow(x >> 4, z >> 4);
    }

    private boolean guarded(BlockPos pos, BlockState state) {
        return state.hasBlockEntity() || !owner.mayInteract(level, pos)
                || !level.getWorldBorder().isWithinBounds(pos)
                || !level.getEntities((Entity) null, new AABB(pos)).isEmpty();
    }

    public Column surface(int x, int z) {
        LevelChunk chunk = loaded(x, z);
        if (chunk == null) return null;
        int y = chunk.getHeight(Heightmap.Types.WORLD_SURFACE, x, z);
        var pos = new BlockPos(x, y, z);
        if (!level.isInsideBuildHeight(pos)) return null;
        var state = chunk.getBlockState(pos);
        if (state.isAir()) return null;
        // Read the containing quart only. No biome interpolation into absent neighbours.
        String biome = chunk.getNoiseBiome(x >> 2, y >> 2, z >> 2).unwrapKey()
                .map(key -> key.identifier().toString()).orElse("unknown");
        return new Column(y, name(state), biome, guarded(pos, state));
    }

    public Cell read(Pos p) {
        LevelChunk chunk = loaded(p.x(), p.z());
        var pos = new BlockPos(p.x(), p.y(), p.z());
        if (chunk == null || !level.isInsideBuildHeight(pos)) return null;
        var state = chunk.getBlockState(pos);
        return new Cell(describe(state), guarded(pos, state), state.hasBlockEntity(),
                level.getBrightness(LightLayer.BLOCK, pos), level.getBrightness(LightLayer.SKY, pos));
    }

    public boolean replace(Change change) {
        Pos p = change.pos();
        var pos = new BlockPos(p.x(), p.y(), p.z());
        var chunk = loaded(p.x(), p.z());
        if (!canWrite() || chunk == null || !level.isInsideBuildHeight(pos)) return false;
        var before = chunk.getBlockState(pos);
        if (!describe(before).equals(change.before()) || guarded(pos, before)) return false;
        var target = BuiltInRegistries.BLOCK.getOptional(
                Identifier.fromNamespaceAndPath("minecraft", change.after())).orElseThrow()
                .defaultBlockState();
        if (!describe(target).equals(change.after()) || target.hasBlockEntity()
                || !target.getProperties().isEmpty() || !target.getFluidState().isEmpty()) return false;
        // The palette has no dependent shapes. Don't cascade neighbour or shape changes
        // into cells outside the plan, and never generate drops during conditional undo.
        int flags = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE | Block.UPDATE_SUPPRESS_DROPS;
        return level.setBlock(pos, target, flags) && chunk.getBlockState(pos).equals(target);
    }
}
