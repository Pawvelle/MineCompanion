package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.PublicConfig;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ClientPreferences.ThemeMode;
import com.minecompanion.client.core.CredentialFile;
import com.minecompanion.client.core.CredentialFile.CredentialCandidate;
import com.minecompanion.client.core.SecretRedactor;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.ChatLayout;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import com.mojang.blaze3d.platform.InputConstants;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.CharacterEvent;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.input.MouseButtonEvent;
import net.minecraft.network.chat.Component;

/**
 * In-game settings workspace for connection credentials, client UI preferences,
 * and frozen v1 public backend runtime settings ({@code native_chat}, {@code max_steps},
 * {@code eat_threshold}).
 */
public class CompanionSettingsScreen extends Screen {
    private static final int HEADER_H = 34;

    private final CompanionSessionController controller;
    private final Screen parent;
    private EditBox pathBox;
    private String preservedPath;
    private boolean advanced;
    private List<CredentialCandidate> discovered = List.of();
    private final List<HitAction> hitActions = new ArrayList<>();

    private float scrollPos = 0f;
    private int contentHeight = 0;

    private int panelX;
    private int panelY;
    private int panelW;
    private int panelH;

    public CompanionSettingsScreen(CompanionSessionController controller, Screen parent) {
        super(Component.literal("MineCompanion 设置"));
        this.controller = controller;
        this.parent = parent;
        this.preservedPath = controller.preferences().credentialPath();
    }

    @Override
    public boolean isPauseScreen() {
        return false;
    }

    @Override
    protected void init() {
        super.init();
        computeLayout();
        if (advanced) this.discovered = controller.discoverCredentials();
        if (this.pathBox != null) {
            this.preservedPath = this.pathBox.getValue();
        }
        this.pathBox = new EditBox(
                this.font,
                panelX + 22,
                panelY + HEADER_H + 54,
                Math.max(120, panelW - 120),
                16,
                Component.literal("凭证文件路径")
        );
        this.pathBox.setMaxLength(512);
        this.pathBox.setBordered(false);
        this.pathBox.setTextColor(theme().text());
        this.pathBox.setHint(Component.literal("凭证文件路径，留空自动查找"));
        this.pathBox.setValue(preservedPath == null ? "" : preservedPath);
        pathBox.visible = advanced;
        this.addWidget(this.pathBox);
    }

    private McTheme theme() {
        return McTheme.of(controller.preferences().themeMode());
    }

    private void computeLayout() {
        int marginX = width < 400 ? 8 : 24;
        int marginY = height < 280 ? 8 : 20;
        this.panelW = Math.min(540, Math.max(280, width - marginX * 2));
        this.panelH = Math.min(390, Math.max(220, height - marginY * 2));
        this.panelX = (width - panelW) / 2;
        this.panelY = (height - panelH) / 2;
    }

    @Override
    public void extractBackground(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        g.fill(0, 0, width, height, theme().scrim());
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        super.extractRenderState(g, mouseX, mouseY, partialTick);
        computeLayout();
        hitActions.clear();
        McTheme t = theme();
        var store = controller.store();
        var prefs = controller.preferences();
        PublicConfig cfg = store.config();
        WsStatus ws = store.wsStatus();

        UiDraw.drawCard(g, panelX, panelY, panelW, panelH, 8, t.panelBg(), t.outline());
        UiDraw.fillRoundedRect(g, panelX, panelY, panelW, HEADER_H, 8, t.panelSolid());
        g.fill(panelX, panelY + HEADER_H - 1, panelX + panelW, panelY + HEADER_H, t.hair());

        // Header
        UiDraw.drawButton(g, font, panelX + 10, panelY + 7, 46, 20, "← 返回",
                UiDraw.hit(mouseX, mouseY, panelX + 10, panelY + 7, 46, 20), true, t.s2(), t.hair(), t.text());
        hitActions.add(new HitAction(panelX + 10, panelY + 7, 46, 20, this::onClose));
        UiDraw.drawText(g, font, "MineCompanion 设置", panelX + 66, panelY + 13, t.text(), false);

        int bodyY = panelY + HEADER_H + 6;
        int bodyH = panelH - HEADER_H - 12;
        g.enableScissor(panelX + 1, bodyY, panelX + panelW - 1, bodyY + bodyH);

        int x = panelX + 14;
        int w = panelW - 28;
        int scrollInt = Math.round(scrollPos);
        int curY = bodyY + 4 - scrollInt;

        UiDraw.drawText(g, font, "伙伴连接", x, curY, t.text2(), false);
        curY += 13;
        int listExtra = Math.max(1, Math.min(3, discovered.size())) * 22;
        int connH = advanced ? 110 + listExtra : 56;
        UiDraw.drawCard(g, x, curY, w, connH, 6, t.s1(), t.hair());
        String wsLabel = switch (ws) {
            case CONNECTED -> "已连接到伙伴";
            case CONNECTING -> "正在连接";
            case RECONNECTING -> "正在重新连接";
            case DISCONNECTED -> "尚未连接";
            case ERROR -> "连接失败";
        };
        boolean online = ws == WsStatus.CONNECTED;
        int buttonX = x + w - 82;
        UiDraw.drawText(g, font, wsLabel, x + 10, curY + 11, online ? t.ok() : t.text(), false);
        UiDraw.drawButton(g, font, buttonX, curY + 6, 72, 18, online ? "断开连接" : "连接伙伴",
                UiDraw.hit(mouseX, mouseY, buttonX, curY + 6, 72, 18), true,
                online ? t.s2() : t.accent(), 0, online ? t.text() : t.onAccent());
        hitActions.add(new HitAction(buttonX, curY + 6, 72, 18,
                online ? controller::disconnect : controller::connectAutoOrLatest));

        int optY = curY + 34;
        UiDraw.drawText(g, font, "断线自动重连", x + 10, optY + 2, t.text(), false);
        int togX = x + 94;
        UiDraw.drawToggle(g, togX, optY, prefs.autoReconnect(), UiDraw.hit(mouseX, mouseY, togX, optY, 24, 12), t);
        hitActions.add(new HitAction(togX, optY, 24, 12, () -> {
            prefs.setAutoReconnect(!prefs.autoReconnect());
            controller.savePreferences();
        }));

        UiDraw.drawButton(g, font, buttonX, optY - 3, 72, 18, advanced ? "收起" : "手动连接",
                UiDraw.hit(mouseX, mouseY, buttonX, optY - 3, 72, 18), true,
                t.s2(), t.hair(), t.text2());
        hitActions.add(new HitAction(buttonX, optY - 3, 72, 18, () -> {
            advanced = !advanced;
            if (advanced) discovered = controller.discoverCredentials();
            else setFocused(null);
        }));
        pathBox.visible = advanced && ChatLayout.accessible(curY + 58, 20, bodyY, bodyH);
        if (!pathBox.visible && pathBox.isFocused()) setFocused(null);
        if (advanced) {
            drawManualConnection(g, mouseX, mouseY, partialTick, t, ws, x, curY, w);
        }
        curY += connH + 12;

        // Section 2: Client UI Preferences
        UiDraw.drawText(g, font, "显示", x, curY, t.text2(), false);
        curY += 13;
        int uiCardH = 74;
        UiDraw.drawCard(g, x, curY, w, uiCardH, 6, t.s1(), t.hair());

        // HUD Toggle
        UiDraw.drawText(g, font, "在游戏画面显示伙伴提示", x + 10, curY + 10, t.text(), false);
        int hudTogX = x + w - 34;
        UiDraw.drawToggle(g, hudTogX, curY + 8, prefs.hudEnabled(),
                UiDraw.hit(mouseX, mouseY, hudTogX, curY + 8, 24, 12), t);
        hitActions.add(new HitAction(hudTogX, curY + 8, 24, 12, () -> {
            prefs.setHudEnabled(!prefs.hudEnabled());
            controller.savePreferences();
        }));

        // Theme toggle
        UiDraw.drawText(g, font, "面板主题", x + 10, curY + 32, t.text(), false);
        String themeLabel = prefs.themeMode() == ThemeMode.DARK ? "深色主题" : "浅色主题";
        int themeBtnX = x + w - 76;
        UiDraw.drawButton(g, font, themeBtnX, curY + 28, 66, 17, themeLabel,
                UiDraw.hit(mouseX, mouseY, themeBtnX, curY + 28, 66, 17), true, t.s2(), t.hair(), t.text());
        hitActions.add(new HitAction(themeBtnX, curY + 28, 66, 17, () -> {
            prefs.setThemeMode(prefs.themeMode() == ThemeMode.DARK ? ThemeMode.LIGHT : ThemeMode.DARK);
            controller.savePreferences();
        }));

        // Scale Mode
        UiDraw.drawText(g, font, "面板大小", x + 10, curY + 54, t.text(), false);
        String scaleLabel = prefs.scaleMode().label();
        UiDraw.drawButton(g, font, themeBtnX, curY + 50, 66, 17, scaleLabel,
                UiDraw.hit(mouseX, mouseY, themeBtnX, curY + 50, 66, 17), true, t.s2(), t.hair(), t.text());
        hitActions.add(new HitAction(themeBtnX, curY + 50, 66, 17, () -> {
            prefs.setScaleMode(prefs.scaleMode().next());
            controller.savePreferences();
        }));
        curY += uiCardH + 12;

        // Section 3: Backend Public Config (v1 frozen)
        UiDraw.drawText(g, font, "伙伴行为", x, curY, t.text2(), false);
        curY += 13;
        int beCardH = 88;
        UiDraw.drawCard(g, x, curY, w, beCardH, 6, t.s1(), t.hair());
        boolean connected = ws == WsStatus.CONNECTED;

        // native_chat
        UiDraw.drawText(g, font, "接收原版 T 键聊天", x + 10, curY + 10, t.text(), false);
        UiDraw.drawToggle(g, hudTogX, curY + 8, cfg.nativeChat(),
                UiDraw.hit(mouseX, mouseY, hudTogX, curY + 8, 24, 12), t);
        if (connected) {
            hitActions.add(new HitAction(hudTogX, curY + 8, 24, 12,
                    () -> controller.updateBackendConfig(Map.of("native_chat", !cfg.nativeChat()))));
        }

        // max_steps (1..30)
        UiDraw.drawText(g, font, "单次任务最大步数（1–30）", x + 10, curY + 32, t.text(), false);
        drawStepper(g, x + w - 82, curY + 28, String.valueOf(cfg.maxSteps()), connected,
                cfg.maxSteps() > 1, cfg.maxSteps() < 30, mouseX, mouseY, t,
                () -> controller.updateBackendConfig(Map.of("max_steps", Math.max(1, cfg.maxSteps() - 1))),
                () -> controller.updateBackendConfig(Map.of("max_steps", Math.min(30, cfg.maxSteps() + 1))));

        // eat_threshold (1..19)
        UiDraw.drawText(g, font, "自动进食饥饿阈值（1–19）", x + 10, curY + 54, t.text(), false);
        drawStepper(g, x + w - 82, curY + 50, String.format("%.0f", cfg.eatThreshold()), connected,
                cfg.eatThreshold() > 1.0, cfg.eatThreshold() < 19.0, mouseX, mouseY, t,
                () -> controller.updateBackendConfig(Map.of("eat_threshold", Math.max(1, Math.round(cfg.eatThreshold()) - 1))),
                () -> controller.updateBackendConfig(Map.of("eat_threshold", Math.min(19, Math.round(cfg.eatThreshold()) + 1))));

        UiDraw.drawText(g, font, "更换模型请先停止伙伴，再打开启动器设置。",
                x + 10, curY + 73, t.text3(), false);
        curY += beCardH + 10;

        this.contentHeight = (curY + scrollInt) - (bodyY + 4);
        float maxScroll = Math.max(0f, contentHeight - bodyH);
        if (scrollPos > maxScroll) {
            scrollPos = maxScroll;
        }
        g.disableScissor();
        hitActions.subList(1, hitActions.size()).removeIf(
                hit -> !ChatLayout.accessible(hit.y(), hit.h(), bodyY, bodyH));
        if (maxScroll > 0) {
            int thumb = Math.max(16, bodyH * bodyH / contentHeight);
            int top = bodyY + Math.round((bodyH - thumb) * scrollPos / maxScroll);
            UiDraw.fillRoundedRect(g, panelX + panelW - 7, top, 3, thumb, 1, t.s3());
        }
    }

    private void drawManualConnection(
            GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick, McTheme t,
            WsStatus ws, int x, int curY, int w
    ) {
        CredentialFile active = controller.apiClient().activeCredential();
        // Path EditBox row
        int boxY = curY + 58;
        int boxW = Math.max(100, w - 70);
        UiDraw.drawCard(g, x + 10, boxY, boxW, 20, 4, t.panelSolid(),
                pathBox != null && pathBox.visible && pathBox.isFocused() ? t.withAlpha(t.accent(), 0.75f) : t.hair());
        if (pathBox != null) {
            pathBox.setX(x + 15);
            pathBox.setY(boxY + 6);
            pathBox.setWidth(Math.max(80, boxW - 10));
            pathBox.setTextColor(t.text());
            pathBox.extractRenderState(g, mouseX, mouseY, partialTick);
        }

        int connBtnX = x + 16 + boxW;
        boolean connHov = UiDraw.hit(mouseX, mouseY, connBtnX, boxY + 1, 44, 18);
        UiDraw.drawButton(g, font, connBtnX, boxY + 1, 44, 18, "连接", connHov, true, t.accent(), 0, t.onAccent());
        hitActions.add(new HitAction(connBtnX, boxY + 1, 44, 18, () -> {
            String rawPath = pathBox != null ? pathBox.getValue() : "";
            controller.connectFromPath(rawPath);
        }));

        int scanX = x + w - 82;
        boolean scanHov = UiDraw.hit(mouseX, mouseY, scanX, curY + 83, 72, 16);
        UiDraw.drawButton(g, font, scanX, curY + 83, 72, 16, "刷新列表", scanHov, true, t.s2(), t.hair(), t.text2());
        hitActions.add(new HitAction(scanX, curY + 83, 72, 16, () -> this.discovered = controller.discoverCredentials()));

        // Discovered credential candidates
        UiDraw.drawText(g, font, "本机可用连接", x + 10, curY + 87, t.text2(), false);
        int listY = curY + 104;
        if (discovered.isEmpty()) {
            UiDraw.drawText(g, font, "请在启动器中启动伙伴，再刷新列表",
                    x + 10, listY + 4, t.text3(), false);
        } else {
            int maxItems = Math.min(3, discovered.size());
            for (int i = 0; i < maxItems; i++) {
                CredentialCandidate cand = discovered.get(i);
                CredentialFile cf = cand.credential();
                boolean isCurrent = ws == WsStatus.CONNECTED && cf.equals(active);
                int ry = listY + i * 22;
                boolean hov = UiDraw.hit(mouseX, mouseY, x + 10, ry, w - 20, 19);
                UiDraw.drawCard(g, x + 10, ry, w - 20, 19, 4,
                        isCurrent ? t.accentSoft() : (hov ? t.s2() : t.panelSolid()),
                        isCurrent ? t.withAlpha(t.accent(), 0.7f) : t.hair());
                String fileName = cf.sourcePath() != null ? cf.sourcePath().getFileName().toString() : "credential";
                String label = fileName + "  (" + cf.hostHeader() + " · " + SecretRedactor.shortSession(cf.session()) + ")";
                UiDraw.drawText(g, font, TextWrapper.ellipsize(label, w - 76, font::width),
                        x + 16, ry + 5, t.text(), false);
                String actionTag = isCurrent ? "使用中" : "切换";
                UiDraw.drawText(g, font, actionTag, x + w - 18 - font.width(actionTag), ry + 5,
                        isCurrent ? t.ok() : t.accent(), false);
                hitActions.add(new HitAction(x + 10, ry, w - 20, 19, () -> {
                    if (pathBox != null && cf.sourcePath() != null) {
                        pathBox.setValue(cf.sourcePath().toString());
                    }
                    controller.connectCredential(cf);
                }));
            }
        }
    }

    private void drawStepper(
            GuiGraphicsExtractor g,
            int x,
            int y,
            String value,
            boolean connected,
            boolean canDec,
            boolean canInc,
            int mouseX,
            int mouseY,
            McTheme t,
            Runnable onDec,
            Runnable onInc
    ) {
        boolean decHov = UiDraw.hit(mouseX, mouseY, x, y, 18, 17);
        UiDraw.drawButton(g, font, x, y, 18, 17, "-", decHov, connected && canDec, t.s2(), t.hair(), t.text());
        if (connected && canDec) {
            hitActions.add(new HitAction(x, y, 18, 17, onDec));
        }

        int tw = font.width(value);
        UiDraw.drawText(g, font, value, x + 18 + (36 - tw) / 2, y + 4, t.text(), false);

        boolean incHov = UiDraw.hit(mouseX, mouseY, x + 54, y, 18, 17);
        UiDraw.drawButton(g, font, x + 54, y, 18, 17, "+", incHov, connected && canInc, t.s2(), t.hair(), t.text());
        if (connected && canInc) {
            hitActions.add(new HitAction(x + 54, y, 18, 17, onInc));
        }
    }

    @Override
    public void onClose() {
        if (minecraft != null) {
            minecraft.setScreen(parent);
        }
    }

    @Override
    public boolean keyPressed(KeyEvent event) {
        if (event.key() == InputConstants.KEY_ESCAPE) {
            onClose();
            return true;
        }
        if ((event.key() == InputConstants.KEY_RETURN || event.key() == InputConstants.KEY_NUMPADENTER)
                && pathBox != null && pathBox.visible && pathBox.isFocused()) {
            controller.connectFromPath(pathBox.getValue());
            return true;
        }
        if (pathBox != null && pathBox.visible && pathBox.isFocused() && pathBox.keyPressed(event)) {
            return true;
        }
        return super.keyPressed(event);
    }

    @Override
    public boolean charTyped(CharacterEvent event) {
        if (pathBox != null && pathBox.visible && pathBox.isFocused() && pathBox.charTyped(event)) {
            return true;
        }
        return super.charTyped(event);
    }

    @Override
    public boolean mouseClicked(MouseButtonEvent event, boolean doubleClick) {
        if (event.button() == 0) {
            double mx = event.x();
            double my = event.y();
            for (int i = hitActions.size() - 1; i >= 0; i--) {
                HitAction action = hitActions.get(i);
                if (UiDraw.hit(mx, my, action.x, action.y, action.w, action.h)) {
                    action.run.run();
                    return true;
                }
            }
            if (pathBox != null && pathBox.visible && UiDraw.hit(mx, my, pathBox.getX() - 6, pathBox.getY() - 6, pathBox.getWidth() + 12, 22)) {
                setFocused(pathBox);
                pathBox.setFocused(true);
                pathBox.mouseClicked(event, doubleClick);
                return true;
            }
            if (pathBox != null) {
                pathBox.setFocused(false);
            }
        }
        return super.mouseClicked(event, doubleClick);
    }

    @Override
    public boolean mouseScrolled(double mouseX, double mouseY, double scrollX, double scrollY) {
        int bodyH = panelH - HEADER_H - 12;
        float maxScroll = Math.max(0f, contentHeight - bodyH);
        if (maxScroll > 0f && UiDraw.hit(mouseX, mouseY, panelX, panelY + HEADER_H, panelW, bodyH)) {
            scrollPos = Math.max(0f, Math.min(maxScroll, scrollPos - (float) scrollY * 22f));
            return true;
        }
        return super.mouseScrolled(mouseX, mouseY, scrollX, scrollY);
    }

    private record HitAction(int x, int y, int w, int h, Runnable run) {}
}
