package com.minecompanion.client.mc.mixin;

import com.minecompanion.client.mc.CompanionSkin;
import net.minecraft.client.multiplayer.PlayerInfo;
import net.minecraft.world.entity.player.PlayerSkin;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(PlayerInfo.class)
abstract class PlayerInfoMixin {
    @Inject(method = "getSkin", at = @At("HEAD"), cancellable = true)
    private void minecompanion$localSkin(CallbackInfoReturnable<PlayerSkin> callback) {
        var choice = CompanionSkin.override((PlayerInfo) (Object) this);
        if (choice != null) callback.setReturnValue(choice);
    }
}
