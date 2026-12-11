package com.minecompanion.client.mc;

import net.fabricmc.api.ClientModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class MineCompanionClientMod implements ClientModInitializer {
    public static final String MOD_ID = "minecompanion_client";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitializeClient() {
        LOGGER.info("MineCompanion client mod initialized.");
    }
}
