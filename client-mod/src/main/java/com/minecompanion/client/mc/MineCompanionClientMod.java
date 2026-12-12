package com.minecompanion.client.mc;

import com.minecompanion.client.mc.hud.CompanionHudOverlay;
import com.minecompanion.client.mc.screen.CompanionChatScreen;
import com.minecompanion.client.mc.screen.QuickChatScreen;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientLifecycleEvents;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.minecraft.client.Minecraft;
import net.minecraft.resources.Identifier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Fabric 26.1 client-only entrypoint for MineCompanion.
 */
public class MineCompanionClientMod implements ClientModInitializer {
    public static final String MOD_ID = "minecompanion_client";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    private static CompanionSessionController controller;

    @Override
    public void onInitializeClient() {
        MineCompanionKeys.register();
        WorldBeacon beacon = new WorldBeacon();
        CompanionSkin skin = new CompanionSkin();
        CompanionSessionController sessionController = new CompanionSessionController(Minecraft.getInstance());
        controller = sessionController;
        CompanionHudOverlay hudOverlay = new CompanionHudOverlay(sessionController);

        HudElementRegistry.addLast(
                Identifier.fromNamespaceAndPath(MOD_ID, "companion_hud"),
                hudOverlay::extractRenderState
        );

        ClientTickEvents.END_CLIENT_TICK.register(mc -> {
            sessionController.onClientTick();
            beacon.tick(mc);
            skin.tick(mc, sessionController, beacon);
            MineCompanionKeys.handleTick(
                    mc,
                    () -> mc.setScreen(new CompanionChatScreen(sessionController)),
                    () -> mc.setScreen(new QuickChatScreen(sessionController))
            );
        });

        ClientLifecycleEvents.CLIENT_STOPPING.register(mc -> {
            beacon.close();
            skin.clear(mc);
            sessionController.shutdown();
        });
        LOGGER.info("MineCompanion client mod initialized.");
    }

    public static CompanionSessionController controller() {
        return controller;
    }
}
