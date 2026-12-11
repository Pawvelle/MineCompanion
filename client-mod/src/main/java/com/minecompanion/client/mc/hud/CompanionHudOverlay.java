package com.minecompanion.client.mc.hud;

import com.minecompanion.client.core.ClientModels.ChatMessage;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ErrorLocalizer;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.screen.CompanionChatScreen;
import com.minecompanion.client.mc.screen.QuickChatScreen;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import java.util.List;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;

/**
 * Non-intrusive HUD overlay rendering the latest companion reply and compact task badge
 * from the shared {@link com.minecompanion.client.core.CompanionStore}.
 */
public final class CompanionHudOverlay {
    private final CompanionSessionController controller;

    public CompanionHudOverlay(CompanionSessionController controller) {
        this.controller = controller;
    }

    public void extractRenderState(GuiGraphicsExtractor g, DeltaTracker deltaTracker) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.options.hideGui || mc.player == null) {
            return;
        }
        if (mc.screen instanceof CompanionChatScreen || mc.screen instanceof QuickChatScreen) {
            return;
        }
        if (!controller.preferences().hudEnabled()) {
            return;
        }
        var store = controller.store();
        McTheme t = McTheme.of(controller.preferences().themeMode());
        Font font = mc.font;
        int guiW = g.guiWidth();
        int topY = 10;

        TaskState task = store.snapshot().task();
        if (task != null && (task.isActive() || task.isWaitingForPlayer())) {
            String badge = buildTaskBadge(task);
            int bw = Math.min(200, font.width(badge) + 22);
            int bx = guiW - bw - 10;
            int dot = task.isWaitingForPlayer() ? t.waiting() : t.ok();
            UiDraw.drawCard(g, bx, topY, bw, 18, 5, t.panelBg(), t.outline());
            UiDraw.drawStatusDot(g, bx + 9, topY + 9, 5, dot);
            String clipped = TextWrapper.ellipsize(badge, bw - 20, font::width);
            UiDraw.drawText(g, font, clipped, bx + 16, topY + 5, t.text(), false);
            topY += 22;
        }

        long maxAgeMs = controller.preferences().hudDurationMs();
        ChatMessage reply = store.latestHudReply(maxAgeMs);
        if (reply != null && reply.text() != null && !reply.text().isEmpty()) {
            long age = Math.max(0L, System.currentTimeMillis() - reply.completedAtMs());
            float alpha = 1f;
            if (age > maxAgeMs - 500L) {
                alpha = Math.max(0f, (maxAgeMs - age) / 500f);
            }
            if (alpha <= 0.05f) {
                return;
            }
            int cardW = Math.min(220, Math.max(140, guiW / 3));
            List<String> wrapped = TextWrapper.wrap(reply.text(), cardW - 20, font::width);
            int maxLines = Math.min(4, wrapped.size());
            int cardH = 18 + maxLines * 11 + 6;
            int cardX = guiW - cardW - 10;

            UiDraw.drawCard(g, cardX, topY, cardW, cardH, 6,
                    t.withAlpha(t.panelBg(), alpha), t.withAlpha(t.outline(), alpha));
            UiDraw.drawText(g, font, store.companionName(), cardX + 9, topY + 5,
                    t.withAlpha(t.accent(), alpha), false);
            for (int i = 0; i < maxLines; i++) {
                String line = wrapped.get(i);
                if (i == maxLines - 1 && wrapped.size() > maxLines) {
                    line = TextWrapper.ellipsize(line + "…", cardW - 20, font::width);
                }
                UiDraw.drawText(g, font, line, cardX + 9, topY + 17 + i * 11,
                        t.withAlpha(t.text(), alpha), false);
            }
        }
    }

    private static String buildTaskBadge(TaskState task) {
        if (task.isWaitingForPlayer()) {
            return "等待协助 · 按 G 查看";
        }
        String skill = task.skill() != null ? task.skill() : ErrorLocalizer.localizeTaskStatus(task.status());
        String steps = task.steps() != null ? " (" + task.steps() + "步)" : "";
        return skill + steps;
    }
}
