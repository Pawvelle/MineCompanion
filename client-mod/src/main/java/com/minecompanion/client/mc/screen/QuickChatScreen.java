package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.AvatarStyle;
import com.minecompanion.client.mc.ui.ChatAvailability;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import com.mojang.blaze3d.platform.InputConstants;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.CharacterEvent;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.input.MouseButtonEvent;
import net.minecraft.network.chat.Component;

/**
 * Lightweight Y-key quick input pill sharing the exact same store and API client
 * as the full chat workspace. Closes immediately on send or Esc to restore gameplay.
 */
public class QuickChatScreen extends Screen {
    private final AvatarStyle avatar = AvatarStyle.current();
    private final CompanionSessionController controller;
    private EditBox inputBox;
    private String preservedDraft = "";

    private int pillX;
    private int pillY;
    private int pillW;
    private int pillH;
    private int sendX;
    private int sendY;
    private int sendW;
    private int stopX;
    private int stopY;
    private int stopW;
    private boolean hasStopBtn;

    public QuickChatScreen(CompanionSessionController controller) {
        super(Component.literal("MineCompanion Quick Chat"));
        this.controller = controller;
    }

    @Override
    public boolean isPauseScreen() {
        return false;
    }

    @Override
    protected void init() {
        super.init();
        computeLayout();
        if (this.inputBox != null) {
            this.preservedDraft = this.inputBox.getValue();
        }
        this.inputBox = new EditBox(
                this.font,
                pillX + 30,
                pillY + 8,
                Math.max(80, pillW - 104),
                14,
                Component.literal("快捷对话")
        );
        this.inputBox.setMaxLength(512);
        this.inputBox.setBordered(false);
        McTheme t = McTheme.of(controller.preferences().themeMode());
        this.inputBox.setTextColor(t.text());
        this.inputBox.setHint(Component.literal("发消息给伙伴…"));
        this.inputBox.setValue(this.preservedDraft);
        this.addWidget(this.inputBox);
        this.setInitialFocus(this.inputBox);
        this.inputBox.setFocused(true);
    }

    private void computeLayout() {
        this.pillW = Math.min(310, Math.max(210, width - 24));
        this.pillH = 26;
        this.pillX = (width - pillW) / 2;
        this.pillY = Math.max(12, height - 74);

        TaskState task = controller.store().snapshot().task();
        this.hasStopBtn = task != null && task.isActive()
                && controller.store().wsStatus() == WsStatus.CONNECTED;
        this.sendW = ChatAvailability.of(controller.store().wsStatus(),
                controller.store().snapshot()) == ChatAvailability.READY ? 18 : 38;
        this.sendX = pillX + pillW - sendW - 4;
        this.sendY = pillY + 4;
        this.stopW = hasStopBtn ? 34 : 0;
        this.stopX = sendX - (hasStopBtn ? stopW + 4 : 0);
        this.stopY = pillY + 4;
    }

    @Override
    public void extractBackground(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        // Keep the Minecraft world completely clear without blur or dark dimming.
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        super.extractRenderState(g, mouseX, mouseY, partialTick);
        computeLayout();
        McTheme t = McTheme.of(controller.preferences().themeMode());
        var store = controller.store();
        WsStatus wsStatus = store.wsStatus();

        // Compact status badge above pill if disconnected or waiting
        String hintTop = null;
        int hintColor = t.text2();
        var availability = ChatAvailability.of(wsStatus, store.snapshot());
        if (availability != ChatAvailability.READY) {
            hintTop = availability == ChatAvailability.OFFLINE
                    ? "请先在启动器中启动伙伴" : availability.status;
            hintColor = t.waiting();
        } else if (store.snapshot().task() != null && store.snapshot().task().isWaitingForPlayer()) {
            hintTop = "伙伴正在等待你的协助（按 G 打开完整面板）";
            hintColor = t.waiting();
        }
        if (hintTop != null) {
            int hw = font.width(hintTop) + 14;
            int hx = (width - hw) / 2;
            UiDraw.drawCard(g, hx, pillY - 18, hw, 15, 4, t.panelBg(), t.outline());
            UiDraw.drawText(g, font, hintTop, hx + 7, pillY - 14, hintColor, false);
        }

        UiDraw.drawCard(g, pillX, pillY, pillW, pillH, 10, t.panelBg(), t.outline());
        UiDraw.drawCompanionAvatar(g, minecraft, avatar, store.companionName(), pillX + 5, pillY + 5, 16, t);
        int dotColor = switch (availability) {
            case READY -> t.ok();
            case OFFLINE -> t.err();
            case CONNECTING, JOINING -> t.waiting();
        };
        UiDraw.drawStatusDot(g, pillX + 20, pillY + 20, 5, dotColor);

        int reservedRight = sendW + 10 + (hasStopBtn ? stopW + 4 : 0);
        if (inputBox != null) {
            inputBox.setX(pillX + 28);
            inputBox.setY(pillY + 9);
            inputBox.setWidth(Math.max(60, pillW - 32 - reservedRight));
            inputBox.setTextColor(t.text());
            inputBox.extractRenderState(g, mouseX, mouseY, partialTick);
        }

        if (hasStopBtn) {
            boolean stopHov = UiDraw.hit(mouseX, mouseY, stopX, stopY, stopW, 18);
            UiDraw.drawButton(g, font, stopX, stopY, stopW, 18, "停止", stopHov, true,
                    t.s2(), 0, t.err());
        }

        boolean canSend = availability.enabled(inputBox.getValue());
        UiDraw.sendButton(g, font, sendX, sendY, sendW, 18, availability, canSend,
                mouseX, mouseY, t);
    }

    private void sendAndClose() {
        if (inputBox == null) {
            onClose();
            return;
        }
        String text = inputBox.getValue();
        var store = controller.store();
        var availability = ChatAvailability.of(store.wsStatus(), store.snapshot());
        if (!availability.enabled(text)) return;
        if (availability == ChatAvailability.OFFLINE) {
            controller.connectAutoOrLatest();
            return;
        }
        controller.sendChat(text);
        onClose();
    }

    @Override
    public boolean keyPressed(KeyEvent event) {
        int key = event.key();
        if (key == InputConstants.KEY_ESCAPE) {
            onClose();
            return true;
        }
        if (key == InputConstants.KEY_RETURN || key == InputConstants.KEY_NUMPADENTER) {
            sendAndClose();
            return true;
        }
        if (inputBox != null && inputBox.isFocused() && inputBox.keyPressed(event)) {
            return true;
        }
        return super.keyPressed(event);
    }

    @Override
    public boolean charTyped(CharacterEvent event) {
        if (inputBox != null && inputBox.isFocused() && inputBox.charTyped(event)) {
            return true;
        }
        return super.charTyped(event);
    }

    @Override
    public boolean mouseClicked(MouseButtonEvent event, boolean doubleClick) {
        if (event.button() == 0) {
            double mx = event.x();
            double my = event.y();
            if (hasStopBtn && UiDraw.hit(mx, my, stopX, stopY, stopW, 18)) {
                controller.stopTask();
                onClose();
                return true;
            }
            if (UiDraw.hit(mx, my, sendX, sendY, sendW, 18)) {
                sendAndClose();
                return true;
            }
            if (inputBox != null && UiDraw.hit(mx, my, pillX, pillY, pillW, pillH)) {
                setFocused(inputBox);
                inputBox.setFocused(true);
                inputBox.mouseClicked(event, doubleClick);
                return true;
            }
        }
        return super.mouseClicked(event, doubleClick);
    }
}
