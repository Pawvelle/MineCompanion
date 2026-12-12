package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ErrorLocalizer;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.ChatAvailability;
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
                    0,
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
            this.lastContentH = renderStatusTab(g, font, controller, x + pad, curY, innerW, t);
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
        return hits;
    }

    private int renderStatusTab(
            GuiGraphicsExtractor g,
            Font font,
            CompanionSessionController controller,
            int x,
            int startY,
            int w,
            McTheme t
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
        // The header remains reachable on both layouts and owns task controls.
        TaskState task = snap.task();
        TaskState terminal = store.lastTerminalTask();
        drawRow(g, font, x + 8, y + 6, w - 16, "当前任务",
                task == null ? "空闲" : ErrorLocalizer.localizeTaskStatus(task.status()),
                task != null && task.isWaitingForPlayer() ? t.waiting() : t.text(), t);
        y += 24;
        if (task != null) {
            var lines = TextWrapper.wrap(task.goal() != null ? task.goal() : "独立动作",
                    w - 16, font::width);
            for (int i = 0; i < Math.min(3, lines.size()); i++) {
                String line = lines.get(i);
                if (i == 2 && lines.size() > 3) {
                    line = TextWrapper.ellipsize(line + "…", w - 16, font::width);
                }
                UiDraw.drawText(g, font, line, x + 8, y, t.text(), false);
                y += 13;
            }
            if (task.steps() != null) {
                drawRow(g, font, x + 8, y + 4, w - 16, "已执行", task.steps() + " 步", t.text2(), t);
                y += 18;
            }
        } else if (terminal != null) {
            String summary = ErrorLocalizer.localizeTaskStatus(terminal.status())
                    + (terminal.steps() != null ? " · " + terminal.steps() + " 步" : "");
            drawRow(g, font, x + 8, y, w - 16, "上次任务", summary, t.text2(), t);
            y += 14;
        }

        y += 8;
        g.fill(x + 8, y, x + w - 8, y + 1, t.hair());
        y += 9;
        String hpText = snap.health() == null ? "未知" : String.format("%.1f / 20", snap.health());
        UiDraw.drawText(g, font, "生命值", x + 8, y + 6, t.text2(), false);
        UiDraw.drawText(g, font, hpText, x + w - 8 - font.width(hpText), y + 6, t.text(), false);
        UiDraw.drawProgressBar(g, x + 8, y + 17, w - 16, 4,
                snap.health() == null ? 0.0 : snap.health(), 20.0, t.s2(),
                snap.health() == null ? t.s3() : (snap.health() <= 6.0 ? t.err() : t.ok()));

        String foodText = snap.food() == null ? "未知" : String.format("%.1f / 20", snap.food());
        UiDraw.drawText(g, font, "饥饿值", x + 8, y + 34, t.text2(), false);
        UiDraw.drawText(g, font, foodText, x + w - 8 - font.width(foodText), y + 34, t.text(), false);
        UiDraw.drawProgressBar(g, x + 8, y + 46, w - 16, 4,
                snap.food() == null ? 0.0 : snap.food(), 20.0, t.s2(),
                snap.food() == null ? t.s3() : (snap.food() <= 6.0 ? t.waiting() : t.text2()));

        String dimText = ErrorLocalizer.localizeDimension(snap.dimension());
        String posText = snap.position() == null
                ? "未知"
                : String.format("%.1f, %.1f, %.1f", snap.position().x(), snap.position().y(), snap.position().z());
        drawRow(g, font, x + 8, y + 64, w - 16, "维度", dimText, t.text(), t);
        drawRow(g, font, x + 8, y + 84, w - 16, "坐标", posText, t.text(), t);
        y += 108;

        g.fill(x + 8, y, x + w - 8, y + 1, t.hair());
        drawRow(g, font, x + 8, y + 16, w - 16, "模型",
                ErrorLocalizer.localizeModel(snap.model()), t.text2(), t);
        drawRow(g, font, x + 8, y + 36, w - 16, "游戏账号",
                ErrorLocalizer.localizeAuth(snap.auth()), t.text2(), t);
        if (snap.simulated()) {
            UiDraw.drawText(g, font, "模拟会话", x + 8, y + 56, t.waiting(), false);
            y += 20;
        }
        y += 54;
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
