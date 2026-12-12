package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ErrorLocalizer;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.ChatAvailability;
import com.minecompanion.client.mc.ui.ChatLayout;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;

/**
 * Collapsible right-side profile drawer displaying live companion status,
 * coordinates/vitals, task telemetry, and the read-only native inventory view.
 */
public final class CompanionProfilePane {
    public enum Tab {
        STATUS("状态"),
        INVENTORY("背包");

        private final String label;

        Tab(String label) {
            this.label = label;
        }

        public String label() {
            return label;
        }
    }

    public record PaneHit(int x, int y, int w, int h, Runnable action) {}

    private Tab activeTab = Tab.STATUS;
    private float scrollPos = 0f;
    private int lastContentH = 0;

    public Tab activeTab() {
        return activeTab;
    }

    public void setActiveTab(Tab tab) {
        if (tab != null) {
            this.activeTab = tab;
            this.scrollPos = 0f;
        }
    }

    public List<PaneHit> render(
            GuiGraphicsExtractor g,
            Font font,
            CompanionSessionController controller,
            int x,
            int y,
            int w,
            int h,
            int mouseX,
            int mouseY,
            McTheme t
    ) {
        List<PaneHit> hits = new ArrayList<>();
        int pad = 10;
        int innerW = Math.max(120, w - pad * 2);

        // Segmented tab bar
        int tabY = y + 8;
        int tabH = 18;
        int halfW = (innerW - 4) / 2;
        for (int i = 0; i < Tab.values().length; i++) {
            Tab tab = Tab.values()[i];
            int tx = x + pad + i * (halfW + 4);
            boolean selected = tab == activeTab;
            boolean hov = UiDraw.hit(mouseX, mouseY, tx, tabY, halfW, tabH);
            UiDraw.drawButton(g, font, tx, tabY, halfW, tabH, tab.label(), hov, true,
                    selected ? t.accentSoft() : t.s1(),
                    selected ? t.withAlpha(t.accent(), 0.7f) : t.hair(),
                    selected ? t.text() : t.text2());
            hits.add(new PaneHit(tx, tabY, halfW, tabH, () -> setActiveTab(tab)));
        }

        int bodyY = tabY + tabH + 8;
        int bodyH = Math.max(40, h - (bodyY - y) - 8);
        g.enableScissor(x + 1, bodyY, x + w - 1, bodyY + bodyH);

        int scrollInt = Math.round(scrollPos);
        int curY = bodyY - scrollInt;

        int hoverY = mouseY >= bodyY && mouseY < bodyY + bodyH ? mouseY : -10000;
        if (activeTab == Tab.INVENTORY && controller.store().wsStatus() != WsStatus.CONNECTED) {
            UiDraw.drawText(g, font, "重新连接后查看背包", x + pad, bodyY + 6, t.text2(), false);
            lastContentH = 24;
        } else if (activeTab == Tab.INVENTORY) {
            int used = CompanionInventoryView.render(
                    g, font, controller.store().inventoryView(),
                    x + pad, curY, innerW, bodyH + scrollInt, mouseX, hoverY, t
            );
            this.lastContentH = used + 8;
        } else {
            this.lastContentH = renderStatusTab(g, font, controller, x + pad, curY, innerW, mouseX, hoverY, t, hits);
        }

        float maxScroll = Math.max(0f, lastContentH - bodyH);
        if (scrollPos > maxScroll) {
            scrollPos = maxScroll;
        }
        if (maxScroll > 0) {
            int thumb = Math.max(16, bodyH * bodyH / lastContentH);
            int top = bodyY + Math.round((bodyH - thumb) * scrollPos / maxScroll);
            UiDraw.fillRoundedRect(g, x + w - 6, top, 3, thumb, 1, t.s3());
        }
        g.disableScissor();
        hits.subList(Tab.values().length, hits.size()).removeIf(
                hit -> !ChatLayout.accessible(hit.y(), hit.h(), bodyY, bodyH));
        return hits;
    }

    private int renderStatusTab(
            GuiGraphicsExtractor g,
            Font font,
            CompanionSessionController controller,
            int x,
            int startY,
            int w,
            int mouseX,
            int mouseY,
            McTheme t,
            List<PaneHit> hits
    ) {
        var store = controller.store();
        AgentSnapshot snap = store.snapshot();
        WsStatus ws = store.wsStatus();
        int y = startY;

        var availability = ChatAvailability.of(ws, snap);
        if (availability != ChatAvailability.READY) {
            UiDraw.drawText(g, font, availability.status, x + 8, y + 6, t.text2(), false);
            return 24;
        }
        // Task card
        TaskState task = snap.task();
        TaskState terminal = store.lastTerminalTask();
        if (task != null) {
            List<String> goalLines = task.goal() != null
                    ? TextWrapper.wrap("目标：" + task.goal(), w - 16, font::width)
                    : List.of("目标：独立动作");
            int maxGoalLines = Math.min(3, goalLines.size());
            int cardH = 54 + maxGoalLines * 11 + 24;
            UiDraw.drawCard(g, x, y, w, cardH, 5, t.s1(),
                    task.isWaitingForPlayer() ? t.helpCardBorder() : t.hair());
            drawRow(g, font, x + 8, y + 6, w - 16, "当前任务",
                    ErrorLocalizer.localizeTaskStatus(task.status()),
                    task.isWaitingForPlayer() ? t.waiting() : t.accent(), t);
            int ty = y + 19;
            for (int i = 0; i < maxGoalLines; i++) {
                UiDraw.drawText(g, font, goalLines.get(i), x + 8, ty, t.text(), false);
                ty += 11;
            }
            String skillStr = ErrorLocalizer.activity(task);
            String stepsStr = task.steps() != null ? task.steps() + " 步" : "0 步";
            drawRow(g, font, x + 8, ty + 2, w - 16, "动作", skillStr, t.text2(), t);
            drawRow(g, font, x + 8, ty + 15, w - 16, "已执行", stepsStr, t.text2(), t);

            int btnY = y + cardH - 24;
            int halfBtn = (w - 20) / 2;
            if (task.isPausedOrWaiting()) {
                boolean resHov = UiDraw.hit(mouseX, mouseY, x + 8, btnY, halfBtn, 18);
                UiDraw.drawButton(g, font, x + 8, btnY, halfBtn, 18, "继续", resHov, true,
                        t.accent(), 0, t.onAccent());
                hits.add(new PaneHit(x + 8, btnY, halfBtn, 18, controller::resumeTask));

                boolean stopHov = UiDraw.hit(mouseX, mouseY, x + 12 + halfBtn, btnY, halfBtn, 18);
                UiDraw.drawButton(g, font, x + 12 + halfBtn, btnY, halfBtn, 18, "停止", stopHov, true,
                        t.s2(), t.hair(), t.text());
                hits.add(new PaneHit(x + 12 + halfBtn, btnY, halfBtn, 18, controller::stopTask));
            } else {
                boolean stopHov = UiDraw.hit(mouseX, mouseY, x + 8, btnY, w - 16, 18);
                UiDraw.drawButton(g, font, x + 8, btnY, w - 16, 18, "停止任务", stopHov, task.isActive(),
                        t.s2(), 0, t.err());
                if (task.isActive()) {
                    hits.add(new PaneHit(x + 8, btnY, w - 16, 18, controller::stopTask));
                }
            }
            y += cardH + 6;
        } else {
            int cardH = terminal != null ? 44 : 28;
            UiDraw.drawCard(g, x, y, w, cardH, 5, t.s1(), t.hair());
            drawRow(g, font, x + 8, y + 7, w - 16, "当前任务", "空闲", t.text3(), t);
            if (terminal != null) {
                String summary = "上次：" + ErrorLocalizer.localizeTaskStatus(terminal.status())
                        + (terminal.steps() != null ? "（" + terminal.steps() + "步）" : "");
                UiDraw.drawText(g, font, TextWrapper.ellipsize(summary, w - 16, font::width),
                        x + 8, y + 22, t.text2(), false);
            }
            y += cardH + 6;
        }
        // Vitals & Position card
        UiDraw.drawCard(g, x, y, w, 78, 5, t.s1(), t.hair());
        String hpText = snap.health() == null ? "未知" : String.format("%.1f / 20", snap.health());
        UiDraw.drawText(g, font, "生命值", x + 8, y + 6, t.text2(), false);
        UiDraw.drawText(g, font, hpText, x + w - 8 - font.width(hpText), y + 6, t.text(), false);
        UiDraw.drawProgressBar(g, x + 8, y + 17, w - 16, 4,
                snap.health() == null ? 0.0 : snap.health(), 20.0, t.s2(),
                snap.health() == null ? t.s3() : (snap.health() <= 6.0 ? t.err() : t.ok()));

        String foodText = snap.food() == null ? "未知" : String.format("%.1f / 20", snap.food());
        UiDraw.drawText(g, font, "饥饿值", x + 8, y + 27, t.text2(), false);
        UiDraw.drawText(g, font, foodText, x + w - 8 - font.width(foodText), y + 27, t.text(), false);
        UiDraw.drawProgressBar(g, x + 8, y + 38, w - 16, 4,
                snap.food() == null ? 0.0 : snap.food(), 20.0, t.s2(),
                snap.food() == null ? t.s3() : t.waiting());

        String dimText = ErrorLocalizer.localizeDimension(snap.dimension());
        String posText = snap.position() == null
                ? "未知"
                : String.format("%.1f, %.1f, %.1f", snap.position().x(), snap.position().y(), snap.position().z());
        drawRow(g, font, x + 8, y + 49, w - 16, "维度", dimText, t.text(), t);
        drawRow(g, font, x + 8, y + 62, w - 16, "坐标", posText, t.text(), t);
        y += 86;

        UiDraw.drawCard(g, x, y, w, 60, 5, t.s1(), t.hair());
        drawRow(g, font, x + 8, y + 7, w - 16, "连接",
                snap.simulated() ? "模拟测试会话" : availability.status, t.text2(), t);
        drawRow(g, font, x + 8, y + 20, w - 16, "模型",
                ErrorLocalizer.localizeModel(snap.model()), t.text2(), t);
        drawRow(g, font, x + 8, y + 33, w - 16, "游戏账号",
                ErrorLocalizer.localizeAuth(snap.auth()), t.text2(), t);
        drawRow(g, font, x + 8, y + 46, w - 16, "伙伴状态",
                ErrorLocalizer.localizeLifecycle(snap.lifecycle()), t.text2(), t);
        y += 66;
        return y - startY;
    }

    public boolean mouseScrolled(double scrollY, int paneH) {
        int bodyH = Math.max(40, paneH - 42);
        float maxScroll = Math.max(0f, lastContentH - bodyH);
        if (maxScroll <= 0f) {
            return false;
        }
        scrollPos = Math.max(0f, Math.min(maxScroll, scrollPos - (float) scrollY * 18f));
        return true;
    }

    private static void drawRow(
            GuiGraphicsExtractor g,
            Font font,
            int x,
            int y,
            int w,
            String key,
            String val,
            int valColor,
            McTheme t
    ) {
        UiDraw.drawText(g, font, key, x, y, t.text2(), false);
        int maxValW = Math.max(40, w - font.width(key) - 8);
        String clipped = TextWrapper.ellipsize(val, maxValW, font::width);
        UiDraw.drawText(g, font, clipped, x + w - font.width(clipped), y, valColor, false);
    }
}
