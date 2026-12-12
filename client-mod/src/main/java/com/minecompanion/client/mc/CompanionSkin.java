package com.minecompanion.client.mc;

import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.CredentialFile;
import com.minecompanion.client.mc.SkinFiles.Binding;
import com.minecompanion.client.mc.SkinFiles.Choice;
import com.mojang.blaze3d.platform.NativeImage;
import java.io.IOException;
import java.util.concurrent.CompletableFuture;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.PlayerInfo;
import net.minecraft.client.renderer.texture.DynamicTexture;
import net.minecraft.core.ClientAsset;
import net.minecraft.core.UUIDUtil;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.player.PlayerModelType;
import net.minecraft.world.entity.player.PlayerSkin;

/** One identity-scoped visual override, owned entirely by the game client thread. */
public final class CompanionSkin {
    private static PlayerInfo target;
    private static PlayerSkin skin;
    private Binding binding;
    private PlayerInfo candidate;
    private Choice current;
    private Identifier dynamic;
    private CompletableFuture<Choice> read;
    private long nextCheck;
    private long revision;

    public static PlayerSkin override(PlayerInfo player) {
        return player == target ? skin : null;
    }

    public static PlayerInfo activePlayer() {
        return target;
    }

    void tick(Minecraft mc, CompanionSessionController controller, WorldBeacon beacon) {
        var server = mc.getSingleplayerServer();
        var connection = mc.getConnection();
        var auth = controller.apiClient().activeCredential();
        var state = controller.store().snapshot();
        if (server == null || !server.isPublished() || connection == null || mc.player == null
                || auth == null || auth.botUsername() == null || auth.botUsername().isBlank()
                || controller.store().wsStatus() != WsStatus.CONNECTED || state == null
                || !state.connected() || state.simulated() || !auth.session().equals(state.session())) {
            clear(mc);
            return;
        }
        var name = auth.botUsername();
        var uuid = UUIDUtil.createOfflinePlayerUUID(name);
        var player = connection.getPlayerInfo(uuid);
        if (player == null || uuid.equals(mc.player.getUUID()) || !player.getProfile().name().equals(name)) {
            clear(mc);
            return;
        }
        update(mc, player, new Binding(auth.session(), beacon.identity(), server.getPort()));
    }

    void update(Minecraft mc, PlayerInfo player, Binding expected) {
        if (candidate != player || !expected.equals(binding)) {
            clear(mc);
            candidate = player;
            binding = expected;
        }
        if (read != null && read.isDone()) {
            Choice choice = read.getNow(null);
            read = null;
            if (choice == null) {
                release(mc);
            } else if (!choice.equals(current)) {
                apply(mc, choice);
                current = choice;
                target = candidate;
            }
        }
        long now = System.nanoTime();
        if (read == null && (nextCheck == 0 || now - nextCheck >= 0)) {
            nextCheck = now + 750_000_000L;
            read = CompletableFuture.supplyAsync(() -> SkinFiles.load(
                    CredentialFile.defaultActiveClientFile().getParent(), expected))
                    .exceptionally(error -> null);
        }
    }

    private static Identifier id(String name) {
        return Identifier.fromNamespaceAndPath(MineCompanionClientMod.MOD_ID, name);
    }

    private void apply(Minecraft mc, Choice choice) {
        var model = choice.slim() ? PlayerModelType.SLIM : PlayerModelType.WIDE;
        var builtin = id("entity/companion_" + (choice.slim() ? "slim" : "classic"));
        ClientAsset.Texture texture = new ClientAsset.ResourceTexture(builtin);
        Identifier previous = dynamic;
        dynamic = null;
        if (choice.png() != null) {
            try {
                byte[] bytes = SkinFiles.pixels(choice.png());
                var key = id("local/companion_" + (++revision));
                var image = NativeImage.read(bytes);
                try {
                    mc.getTextureManager().register(key, new DynamicTexture(() -> "Companion", image));
                } catch (RuntimeException error) {
                    image.close();
                    throw error;
                }
                texture = new ClientAsset.ResourceTexture(key, key);
                dynamic = key;
            } catch (IOException | RuntimeException ignored) {
                MineCompanionClientMod.LOGGER.warn("Cannot load local companion skin; using built-in texture.");
            }
        }
        skin = PlayerSkin.insecure(texture, null, null, model);
        if (previous != null) mc.getTextureManager().release(previous);
    }

    private void release(Minecraft mc) {
        target = null;
        skin = null;
        current = null;
        if (dynamic != null) {
            mc.getTextureManager().release(dynamic);
            dynamic = null;
        }
    }

    void clear(Minecraft mc) {
        if (candidate == null) return;
        release(mc);
        if (read != null) read.cancel(false);
        read = null;
        candidate = null;
        binding = null;
        nextCheck = 0;
    }
}
