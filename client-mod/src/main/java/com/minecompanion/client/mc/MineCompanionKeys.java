package com.minecompanion.client.mc;

import com.mojang.blaze3d.platform.InputConstants;
import net.fabricmc.fabric.api.client.keymapping.v1.KeyMappingHelper;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.resources.Identifier;

/**
 * Registers MineCompanion client keybindings without interfering with vanilla controls.
 */
public final class MineCompanionKeys {
    public static final KeyMapping.Category CATEGORY = KeyMapping.Category.register(
            Identifier.fromNamespaceAndPath(MineCompanionClientMod.MOD_ID, "general")
    );

    public static KeyMapping OPEN_CHAT;
    public static KeyMapping QUICK_CHAT;

    private MineCompanionKeys() {}

    public static void register() {
        OPEN_CHAT = KeyMappingHelper.registerKeyMapping(new KeyMapping(
                "key.minecompanion_client.open_chat",
                InputConstants.Type.KEYSYM,
                InputConstants.KEY_G,
                CATEGORY
        ));
        QUICK_CHAT = KeyMappingHelper.registerKeyMapping(new KeyMapping(
                "key.minecompanion_client.quick_chat",
                InputConstants.Type.KEYSYM,
                InputConstants.KEY_Y,
                CATEGORY
        ));
    }

    public static void handleTick(Minecraft mc, Runnable openFullChat, Runnable openQuickChat) {
        if (mc.screen != null || mc.player == null) {
            return;
        }
        while (OPEN_CHAT != null && OPEN_CHAT.consumeClick()) {
            openFullChat.run();
        }
        while (QUICK_CHAT != null && QUICK_CHAT.consumeClick()) {
            openQuickChat.run();
        }
    }
}
