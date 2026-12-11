package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatMessage;
import com.minecompanion.client.core.ClientModels.MessageRole;
import com.minecompanion.client.core.ClientModels.MessageStatus;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ClientPreferences.ScaleMode;
import com.minecompanion.client.core.ErrorLocalizer;
import com.minecompanion.client.core.HelpCardLogic.HelpCardModel;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import com.mojang.blaze3d.platform.InputConstants;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.CharacterEvent;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.input.MouseButtonEvent;
import net.minecraft.network.chat.Component;

/**
 * Full in-game AI companion workspace opened via the G keybinding.
 * Closing this screen preserves all backend tasks, chat history, and state.
 */
public class CompanionChatScreen extends Screen {
    private static final int HEADER_H = 34;
    private static final int COMPOSER_H = 34;
    private static final int SIDEBAR_MIN_WINDOW_W = 460;
    private static final int SIDEBAR_DEFAULT_W = 206;

    private final CompanionSessionController controller;
    private final CompanionProfilePane profilePane = new CompanionProfilePane();
    private EditBox inputBox;
    private String preservedDraft = "";

    private float scrollPos = 0f;
    private float scrollTarget = 0f;
    private float lastMaxScroll = 0f;
    private boolean pinBottom = true;
    private boolean snapNext = true;
    private boolean draggingScrollbar = false;
    private float dragOffsetY = 0f;
    private long lastFrameNs = 0L;

    private String copiedMessageId = null;
    private long copiedUntilMs = 0L;

    private final List<HitAction> hitActions = new ArrayList<>();
    private final List<BubbleHit> bubbleHits = new ArrayList<>();

    private int panelX;
    private int panelY;
    private int panelW;
    private int panelH;
    private int chatX;
    private int chatY;
    private int chatW;
    private int chatH;
    private int sideX;
    private int sideW;
    private boolean sidebarVisible;

    private int sbTrackX;
    private int sbTrackY;
    private int sbTrackH;
    private int sbThumbY;
    private int sbThumbH;

    public CompanionChatScreen(CompanionSessionController controller) {
        super(Component.literal("MineCompanion"));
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
        int inputInnerX = chatX + 16;
        int inputInnerW = Math.max(80, chatW - 84);
        int inputInnerY = panelY + panelH - COMPOSER_H + 5;
        this.inputBox = new EditBox(
                this.font,
                inputInnerX,
                inputInnerY,
                inputInnerW,
                16,
                Component.literal("向伙伴发送消息")
        );
        this.inputBox.setMaxLength(512);
        this.inputBox.setBordered(false);
        this.inputBox.setTextColor(theme().text());
        this.inputBox.setTextColorUneditable(theme().text3());
        this.inputBox.setHint(Component.literal("和伙伴对话、指派任务，Enter 发送…"));
        this.inputBox.setValue(this.preservedDraft);
        this.addWidget(this.inputBox);
        this.setInitialFocus(this.inputBox);
        this.inputBox.setFocused(true);
    }

    @Override
    public void removed() {
        if (this.inputBox != null) {
            this.preservedDraft = this.inputBox.getValue();
        }
        super.removed();
    }

    private McTheme theme() {
        return McTheme.of(controller.preferences().themeMode());
    }

    private void computeLayout() {
        ScaleMode scaleMode = controller.preferences().scaleMode();
        int maxW = switch (scaleMode) {
            case COMPACT -> 520;
            case STANDARD -> 640;
            case COMFORTABLE -> 760;
            case AUTO -> 680;
        };
        int maxH = switch (scaleMode) {
            case COMPACT -> 300;
            case STANDARD -> 360;
            case COMFORTABLE -> 440;
            case AUTO -> 390;
        };
        int marginX = width < 400 ? 8 : 20;
        int marginY = height < 280 ? 8 : 20;
        this.panelW = Math.min(maxW, Math.max(280, width - marginX * 2));
        this.panelH = Math.min(maxH, Math.max(220, height - marginY * 2));
        this.panelX = (width - panelW) / 2;
        this.panelY = (height - panelH) / 2;

        boolean canFitSide = panelW >= SIDEBAR_MIN_WINDOW_W;
        this.sidebarVisible = canFitSide && !controller.preferences().profileCollapsed();
        this.sideW = sidebarVisible ? Math.min(SIDEBAR_DEFAULT_W, Math.max(168, panelW / 3)) : 0;
        this.chatX = panelX;
        this.chatW = panelW - sideW;
        this.sideX = chatX + chatW;
        this.chatY = panelY + HEADER_H;
        this.chatH = panelH - HEADER_H - COMPOSER_H;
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
        bubbleHits.clear();

        long nowNs = System.nanoTime();
        float dt = lastFrameNs == 0L ? 0.016f : Math.min(0.05f, (nowNs - lastFrameNs) / 1_000_000_000f);
        lastFrameNs = nowNs;

        McTheme t = theme();
        var store = controller.store();
        AgentSnapshot snap = store.snapshot();
        WsStatus wsStatus = store.wsStatus();

        // Main panel frame
        UiDraw.drawCard(g, panelX, panelY, panelW, panelH, 8, t.panelBg(), t.outline());

        // Header bar
        UiDraw.fillRoundedRect(g, panelX, panelY, panelW, HEADER_H, 8, t.panelSolid());
        g.fill(panelX, panelY + HEADER_H - 1, panelX + panelW, panelY + HEADER_H, t.hair());

        drawHeader(g, t, snap, wsStatus, mouseX, mouseY);

        // Optional sidebar divider & placeholder/summary (expanded in Stage D with full ProfilePane)
        if (sidebarVisible) {
            g.fill(sideX, panelY + HEADER_H, sideX + 1, panelY + panelH, t.hair());
            renderSidebarContent(g, t, snap, wsStatus, mouseX, mouseY);
        }

        // Connection banner / transient notice at top of chat area
        int msgAreaY = chatY;
        int msgAreaH = chatH;
        String banner = store.connectionBanner();
        String notice = store.activeTransientNotice();
        String topAlert = banner != null ? banner : notice;
        if (topAlert != null && !topAlert.isBlank()) {
            int bannerH = drawTopBanner(g, t, msgAreaY, topAlert, banner != null, mouseX, mouseY);
            msgAreaY += bannerH;
            msgAreaH -= bannerH;
        }

        // Chat transcript area + optional collaboration card above composer
        HelpCardModel helpCard = HelpRequestCard.resolve(controller);
        int helpCardH = helpCard != null
                ? HelpRequestCard.measureHeight(font, helpCard, Math.max(120, chatW - 20))
                : 0;
        int transcriptH = helpCard != null ? Math.max(40, msgAreaH - helpCardH - 8) : msgAreaH;
        drawTranscript(g, t, snap, msgAreaY, transcriptH, mouseX, mouseY, dt);
        if (helpCard != null) {
            int cardY = msgAreaY + transcriptH + 4;
            for (HelpRequestCard.CardHit hit : HelpRequestCard.render(
                    g, font, controller, helpCard, chatX + 10, cardY, Math.max(120, chatW - 20),
                    mouseX, mouseY, t)) {
                hitActions.add(new HitAction(hit.x(), hit.y(), hit.w(), hit.h(), hit.action()));
            }
        }

        // Bottom composer bar
        drawComposer(g, t, mouseX, mouseY, partialTick);
    }

    private void drawHeader(
            GuiGraphicsExtractor g,
            McTheme t,
            AgentSnapshot snap,
            WsStatus wsStatus,
            int mouseX,
            int mouseY
    ) {
        var store = controller.store();
        int avatarX = panelX + 10;
        int avatarY = panelY + (HEADER_H - 18) / 2;
        UiDraw.drawCompanionAvatar(g, minecraft, font, store.companionName(), avatarX, avatarY, 18, t);

        int wsColor = switch (wsStatus) {
            case CONNECTED -> t.ok();
            case CONNECTING, RECONNECTING -> t.waiting();
            case DISCONNECTED, ERROR -> t.err();
        };
        UiDraw.drawStatusDot(g, avatarX + 16, avatarY + 16, 6, wsColor);

        int nameX = avatarX + 24;
        String titleText = store.companionName();
        UiDraw.drawText(g, font, titleText, nameX, panelY + 7, t.text(), false);

        String sub = buildStatusLine(wsStatus, snap);
        String clippedSub = TextWrapper.ellipsize(sub, Math.max(60, panelW - 260), font::width);
        UiDraw.drawText(g, font, clippedSub, nameX, panelY + 19, t.text2(), false);

        // Right header controls (built right-to-left)
        int rx = panelX + panelW - 8;
        int btnY = panelY + (HEADER_H - 20) / 2;

        // Close button
        rx -= 20;
        addHeaderButton(g, t, rx, btnY, 20, 20, "×", t.s2(), t.text(), mouseX, mouseY, this::onClose);

        // Settings button
        rx -= 40;
        addHeaderButton(g, t, rx, btnY, 36, 20, "设置", t.s2(), t.text(), mouseX, mouseY, this::openSettings);

        // Sidebar toggle button (if window wide enough)
        if (panelW >= SIDEBAR_MIN_WINDOW_W) {
            rx -= 44;
            String sideLabel = sidebarVisible ? "收起" : "状态";
            addHeaderButton(g, t, rx, btnY, 40, 20, sideLabel, t.s2(), t.text(), mouseX, mouseY, () -> {
                controller.preferences().setProfileCollapsed(!controller.preferences().profileCollapsed());
                controller.savePreferences();
                computeLayout();
                repositionInputBox();
            });
        }

        // Stop / Resume quick button
        TaskState task = snap.task();
        if (task != null && task.isActive()) {
            rx -= 44;
            addHeaderButton(g, t, rx, btnY, 40, 20, "停止", t.withAlpha(t.err(), 0.85f), t.onAccent(),
                    mouseX, mouseY, controller::stopTask);
        } else if (task != null && task.isPausedOrWaiting()) {
            rx -= 44;
            addHeaderButton(g, t, rx, btnY, 40, 20, "继续", t.accent(), t.onAccent(),
                    mouseX, mouseY, controller::resumeTask);
            rx -= 44;
            addHeaderButton(g, t, rx, btnY, 40, 20, "停止", t.s2(), t.text(),
                    mouseX, mouseY, controller::stopTask);
        }

        // Task status pill if room remains
        if (task != null) {
            String taskLabel = ErrorLocalizer.localizeTaskStatus(task.status());
            int pillW = Math.min(86, font.width(taskLabel) + 14);
            rx -= pillW + 6;
            if (rx > nameX + font.width(titleText) + 12) {
                int pillColor = task.isWaitingForPlayer() ? t.waiting() : (task.isActive() ? t.accent() : t.s2());
                int pillBg = task.isWaitingForPlayer() ? t.withAlpha(t.waiting(), 0.22f)
                        : (task.isActive() ? t.accentSoft() : t.s2());
                UiDraw.drawCard(g, rx, btnY + 1, pillW, 18, 9, pillBg, t.withAlpha(pillColor, 0.55f));
                int tw = font.width(taskLabel);
                UiDraw.drawText(g, font, taskLabel, rx + (pillW - tw) / 2, btnY + 6,
                        task.isWaitingForPlayer() ? t.waiting() : t.text(), false);
            }
        }
    }

    private void addHeaderButton(
            GuiGraphicsExtractor g,
            McTheme t,
            int x,
            int y,
            int w,
            int h,
            String label,
            int fill,
            int fg,
            int mouseX,
            int mouseY,
            Runnable action
    ) {
        boolean hovered = UiDraw.hit(mouseX, mouseY, x, y, w, h);
        UiDraw.drawButton(g, font, x, y, w, h, label, hovered, true, fill, t.hair(), fg);
        hitActions.add(new HitAction(x, y, w, h, action));
    }

    private String buildStatusLine(WsStatus wsStatus, AgentSnapshot snap) {
        String wsLabel = switch (wsStatus) {
            case CONNECTED -> "服务已连接";
            case CONNECTING -> "连接中";
            case RECONNECTING -> "重连中";
            case DISCONNECTED -> "未连接";
            case ERROR -> "连接异常";
        };
        String worldLabel = snap.connected() ? "世界在线" : "未入世界";
        String modelLabel = "模型" + ErrorLocalizer.localizeModel(snap.model());
        String simLabel = snap.simulated() ? " · 模拟" : "";
        return wsLabel + " · " + worldLabel + " · " + modelLabel + simLabel;
    }

    private int drawTopBanner(
            GuiGraphicsExtractor g,
            McTheme t,
            int y,
            String message,
            boolean showReconnect,
            int mouseX,
            int mouseY
    ) {
        int pad = 8;
        int btnW = showReconnect ? 44 : 0;
        int textMaxW = Math.max(80, chatW - 24 - (showReconnect ? btnW + 8 : 0));
        List<String> lines = TextWrapper.wrap(message, textMaxW, font::width);
        int h = Math.max(24, lines.size() * 11 + 10);
        int bx = chatX + pad;
        int bw = chatW - pad * 2;
        int bg = showReconnect ? t.withAlpha(t.err(), 0.18f) : t.withAlpha(t.waiting(), 0.16f);
        int border = showReconnect ? t.withAlpha(t.err(), 0.55f) : t.withAlpha(t.waiting(), 0.55f);
        UiDraw.drawCard(g, bx, y + 4, bw, h - 4, 5, bg, border);
        for (int i = 0; i < lines.size(); i++) {
            UiDraw.drawText(g, font, lines.get(i), bx + 8, y + 8 + i * 11, t.text(), false);
        }
        if (showReconnect) {
            int rx = bx + bw - btnW - 6;
            int ry = y + (h - 16) / 2 + 2;
            boolean hov = UiDraw.hit(mouseX, mouseY, rx, ry, btnW, 16);
            UiDraw.drawButton(g, font, rx, ry, btnW, 16, "重连", hov, true, t.accent(), 0, t.onAccent());
            hitActions.add(new HitAction(rx, ry, btnW, 16, controller::connectAutoOrLatest));
        }
        return h + 2;
    }

    private void drawTranscript(
            GuiGraphicsExtractor g,
            McTheme t,
            AgentSnapshot snap,
            int areaY,
            int areaH,
            int mouseX,
            int mouseY,
            float dt
    ) {
        var store = controller.store();
        List<ChatMessage> messages = store.messages();
        boolean awaiting = store.isAwaitingReply();
        TaskState task = snap.task();
        boolean hasHelpCard = task != null && task.isWaitingForPlayer() && task.help() != null;

        int padX = 12;
        int contentW = Math.max(120, chatW - padX * 2 - 6);

        if (messages.isEmpty() && !awaiting && !hasHelpCard) {
            drawWelcome(g, t, areaY, areaH, mouseX, mouseY);
            return;
        }

        // Measure all blocks
        List<MeasuredBlock> blocks = new ArrayList<>();
        int totalH = 8;
        int maxBubbleW = Math.min(340, (int) (contentW * 0.78f));
        long nowMs = System.currentTimeMillis();

        String activeHelpTaskId = hasHelpCard ? task.id() : null;
        for (ChatMessage msg : messages) {
            if (activeHelpTaskId != null && activeHelpTaskId.equals(msg.linkedHelpTaskId())) {
                // Skip full duplicate bubble while the structured help card is shown directly below.
                continue;
            }
            String displayText = revealText(msg, nowMs);
            List<String> lines = TextWrapper.wrap(displayText, Math.max(60, maxBubbleW - 18), font::width);
            int textW = 0;
            for (String line : lines) {
                textW = Math.max(textW, font.width(line));
            }
            int headerSpace = msg.role() == MessageRole.COMPANION && msg.proactive() ? 12 : 0;
            if (msg.role() == MessageRole.PLAYER && "vanilla".equals(msg.origin())) {
                headerSpace = 12;
            }
            int bw = Math.min(maxBubbleW, Math.max(48, textW + 18));
            int bh = lines.size() * 11 + 12 + headerSpace;
            if (msg.errorText() != null) {
                bh += 12;
            }
            blocks.add(new MeasuredBlock(msg, lines, totalH, bw, bh, headerSpace));
            totalH += bh + 8;
        }

        if (awaiting) {
            blocks.add(new MeasuredBlock(null, List.of("正在思考并处理中…"), totalH, 134, 24, 0));
            totalH += 32;
        }
        if (hasHelpCard) {
            totalH += 4;
        }
        totalH += 6;

        float maxScroll = Math.max(0f, totalH - areaH);
        this.lastMaxScroll = maxScroll;
        if (snapNext || pinBottom) {
            scrollTarget = maxScroll;
            if (snapNext) {
                scrollPos = maxScroll;
                snapNext = false;
            }
        }
        scrollTarget = Math.max(0f, Math.min(maxScroll, scrollTarget));
        if (Math.abs(scrollTarget - scrollPos) < 0.5f) {
            scrollPos = scrollTarget;
        } else {
            scrollPos += (scrollTarget - scrollPos) * Math.min(1f, dt * 14f);
        }

        g.enableScissor(chatX + 1, areaY, chatX + chatW - 1, areaY + areaH);
        int scrollInt = Math.round(scrollPos);

        for (MeasuredBlock block : blocks) {
            int y = areaY + block.yOffset - scrollInt;
            if (y + block.h < areaY - 20 || y > areaY + areaH + 20) {
                continue;
            }
            if (block.message == null) {
                // Thinking pill
                int bx = chatX + padX;
                UiDraw.drawCard(g, bx, y, block.w, block.h, 6, t.companionBubble(), t.hair());
                int dots = (int) ((nowMs / 350L) % 4);
                String label = "思考中" + ".".repeat(dots);
                UiDraw.drawText(g, font, label, bx + 10, y + 8, t.text2(), false);
                continue;
            }
            ChatMessage msg = block.message;
            boolean isPlayer = msg.role() == MessageRole.PLAYER;
            int bx = isPlayer ? (chatX + chatW - padX - 6 - block.w) : (chatX + padX);
            int bg = isPlayer
                    ? (msg.status() == MessageStatus.SENDING ? t.withAlpha(t.playerBubble(), 0.7f) : t.playerBubble())
                    : t.companionBubble();
            int border = msg.status() == MessageStatus.FAILED ? t.err() : t.hair();
            UiDraw.drawCard(g, bx, y, block.w, block.h, 6, bg, border);

            int textStartY = y + 6;
            if (block.headerSpace > 0) {
                String tag = isPlayer ? (msg.from() + " · 原版聊天") : (store.companionName() + " · 主动消息");
                UiDraw.drawText(g, font, tag, bx + 9, textStartY, isPlayer ? t.withAlpha(t.onAccent(), 0.78f) : t.text3(), false);
                textStartY += block.headerSpace;
            }
            int ink = isPlayer ? t.onAccent() : t.text();
            for (int i = 0; i < block.lines.size(); i++) {
                UiDraw.drawText(g, font, block.lines.get(i), bx + 9, textStartY + i * 11, ink, false);
            }
            if (msg.errorText() != null) {
                UiDraw.drawText(g, font, "发送失败", bx + 9, y + block.h - 13, t.err(), false);
            }

            boolean hovered = UiDraw.hit(mouseX, mouseY, bx, y, block.w, block.h)
                    && UiDraw.hit(mouseX, mouseY, chatX, areaY, chatW, areaH);
            boolean copied = msg.id().equals(copiedMessageId) && nowMs < copiedUntilMs;
            if ((hovered || copied) && !msg.text().isEmpty()) {
                String copyLabel = copied ? "已复制" : "复制";
                int cw = font.width(copyLabel) + 10;
                int cx = isPlayer ? (bx - cw - 4) : (bx + block.w + 4);
                int cy = y + 2;
                boolean copyHovered = UiDraw.hit(mouseX, mouseY, cx, cy, cw, 15);
                UiDraw.drawButton(g, font, cx, cy, cw, 15, copyLabel, copyHovered, true,
                        copied ? t.withAlpha(t.ok(), 0.25f) : t.panelSolid(), t.hair(),
                        copied ? t.ok() : t.text2());
                bubbleHits.add(new BubbleHit(cx, cy, cw, 15, msg));
            }
        }

        // Scrollbar
        if (maxScroll > 1f) {
            this.sbTrackX = chatX + chatW - 6;
            this.sbTrackY = areaY + 4;
            this.sbTrackH = Math.max(20, areaH - 8);
            this.sbThumbH = Math.max(18, Math.round(sbTrackH * (areaH / (float) totalH)));
            float ratio = maxScroll <= 0 ? 0 : scrollPos / maxScroll;
            this.sbThumbY = sbTrackY + Math.round((sbTrackH - sbThumbH) * ratio);
            UiDraw.fillRoundedRect(g, sbTrackX, sbThumbY, 3, sbThumbH, 1, t.s3());
        } else {
            this.sbTrackH = 0;
        }

        // Floating Jump to Bottom button when scrolled up
        if (!pinBottom && maxScroll - scrollPos > 24f) {
            String jumpLabel = "回到底部 ↓";
            int jw = font.width(jumpLabel) + 16;
            int jx = chatX + (chatW - jw) / 2;
            int jy = areaY + areaH - 24;
            boolean hov = UiDraw.hit(mouseX, mouseY, jx, jy, jw, 18);
            UiDraw.drawButton(g, font, jx, jy, jw, 18, jumpLabel, hov, true, t.panelSolid(), t.outline(), t.text());
            hitActions.add(new HitAction(jx, jy, jw, 18, () -> {
                pinBottom = true;
                scrollTarget = lastMaxScroll;
            }));
        }

        g.disableScissor();
    }

    private void drawWelcome(
            GuiGraphicsExtractor g,
            McTheme t,
            int areaY,
            int areaH,
            int mouseX,
            int mouseY
    ) {
        var store = controller.store();
        int cx = chatX + chatW / 2;
        int cy = areaY + Math.max(24, areaH / 2 - 54);
        UiDraw.drawCompanionAvatar(g, minecraft, font, store.companionName(), cx - 18, cy, 36, t);
        String greeting = store.companionName() + " 已就绪";
        UiDraw.drawText(g, font, greeting, cx - font.width(greeting) / 2, cy + 44, t.text(), false);
        String hint = "发送消息开始对话，或选择常用指令：";
        UiDraw.drawText(g, font, hint, cx - font.width(hint) / 2, cy + 58, t.text2(), false);

        String[] starters = {"跟着我。", "你现在在哪里？", "帮我挖一块铁矿。"};
        int chipY = cy + 78;
        int totalChipW = 0;
        for (String s : starters) {
            totalChipW += font.width(s) + 16 + 6;
        }
        int sx = cx - Math.min(chatW - 24, totalChipW) / 2;
        for (String starter : starters) {
            int cw = font.width(starter) + 16;
            if (sx + cw > chatX + chatW - 10) {
                break;
            }
            boolean hov = UiDraw.hit(mouseX, mouseY, sx, chipY, cw, 20);
            UiDraw.drawButton(g, font, sx, chipY, cw, 20, starter, hov, true, t.s1(), t.hair(), t.text());
            hitActions.add(new HitAction(sx, chipY, cw, 20, () -> {
                controller.sendChat(starter);
                pinBottom = true;
            }));
            sx += cw + 6;
        }
    }

    private String revealText(ChatMessage msg, long nowMs) {
        if (msg.role() != MessageRole.COMPANION || msg.completedAtMs() <= 0L) {
            return msg.text();
        }
        long elapsed = nowMs - msg.completedAtMs();
        if (elapsed >= 320L || msg.text().length() <= 16) {
            return msg.text();
        }
        int targetCp = Math.max(1, (int) Math.ceil(msg.text().codePointCount(0, msg.text().length()) * (elapsed / 320.0)));
        int offset = msg.text().offsetByCodePoints(0, Math.min(targetCp, msg.text().codePointCount(0, msg.text().length())));
        return msg.text().substring(0, offset);
    }

    private void drawComposer(
            GuiGraphicsExtractor g,
            McTheme t,
            int mouseX,
            int mouseY,
            float partialTick
    ) {
        int barY = panelY + panelH - COMPOSER_H;
        g.fill(chatX, barY, chatX + chatW, barY + 1, t.hair());
        int boxX = chatX + 10;
        int boxY = barY + 6;
        int boxW = chatW - 20;
        int boxH = COMPOSER_H - 12;
        int border = inputBox != null && inputBox.isFocused() ? t.withAlpha(t.accent(), 0.75f) : t.hair();
        UiDraw.drawCard(g, boxX, boxY, boxW, boxH, 5, t.s1(), border);

        repositionInputBox();
        if (inputBox != null) {
            inputBox.setTextColor(t.text());
            inputBox.extractRenderState(g, mouseX, mouseY, partialTick);
        }

        int sendW = 46;
        int sendX = boxX + boxW - sendW - 4;
        int sendY = boxY + 2;
        boolean canSend = inputBox != null && !inputBox.getValue().trim().isEmpty();
        boolean sendHov = UiDraw.hit(mouseX, mouseY, sendX, sendY, sendW, boxH - 4);
        UiDraw.drawButton(g, font, sendX, sendY, sendW, boxH - 4, "发送",
                sendHov, canSend, t.accent(), 0, t.onAccent());
        hitActions.add(new HitAction(sendX, sendY, sendW, boxH - 4, this::submitCurrentInput));
    }

    private void repositionInputBox() {
        if (inputBox == null) {
            return;
        }
        int barY = panelY + panelH - COMPOSER_H;
        inputBox.setX(chatX + 17);
        inputBox.setY(barY + 13);
        inputBox.setWidth(Math.max(60, chatW - 88));
    }

    protected void renderSidebarContent(
            GuiGraphicsExtractor g,
            McTheme t,
            AgentSnapshot snap,
            WsStatus wsStatus,
            int mouseX,
            int mouseY
    ) {
        List<CompanionProfilePane.PaneHit> hits = profilePane.render(
                g, font, controller, sideX, panelY + HEADER_H, sideW, panelH - HEADER_H,
                mouseX, mouseY, t
        );
        for (CompanionProfilePane.PaneHit hit : hits) {
            hitActions.add(new HitAction(hit.x(), hit.y(), hit.w(), hit.h(), hit.action()));
        }
    }

    protected void registerHitAction(int x, int y, int w, int h, Runnable action) {
        hitActions.add(new HitAction(x, y, w, h, action));
    }

    protected void openSettings() {
        if (minecraft != null) {
            minecraft.setScreen(new CompanionSettingsScreen(controller, this));
        }
    }

    protected void submitCurrentInput() {
        if (inputBox == null) {
            return;
        }
        String raw = inputBox.getValue();
        if (raw == null || raw.trim().isEmpty()) {
            return;
        }
        inputBox.setValue("");
        preservedDraft = "";
        pinBottom = true;
        controller.sendChat(raw);
    }

    @Override
    public boolean keyPressed(KeyEvent event) {
        int key = event.key();
        if (key == InputConstants.KEY_ESCAPE) {
            onClose();
            return true;
        }
        if ((key == InputConstants.KEY_RETURN || key == InputConstants.KEY_NUMPADENTER)
                && inputBox != null && inputBox.isFocused()) {
            submitCurrentInput();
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

            if (sbTrackH > 0 && UiDraw.hit(mx, my, sbTrackX - 3, sbTrackY, 10, sbTrackH)) {
                draggingScrollbar = true;
                dragOffsetY = (float) (my - sbThumbY);
                if (!UiDraw.hit(mx, my, sbTrackX - 3, sbThumbY, 10, sbThumbH)) {
                    dragOffsetY = sbThumbH / 2f;
                    updateScrollFromDrag(my);
                }
                pinBottom = scrollTarget >= lastMaxScroll - 2f;
                return true;
            }

            for (int i = bubbleHits.size() - 1; i >= 0; i--) {
                BubbleHit bh = bubbleHits.get(i);
                if (UiDraw.hit(mx, my, bh.x, bh.y, bh.w, bh.h)) {
                    minecraft.keyboardHandler.setClipboard(bh.message.text());
                    copiedMessageId = bh.message.id();
                    copiedUntilMs = System.currentTimeMillis() + 1500L;
                    return true;
                }
            }

            for (int i = hitActions.size() - 1; i >= 0; i--) {
                HitAction action = hitActions.get(i);
                if (UiDraw.hit(mx, my, action.x, action.y, action.w, action.h)) {
                    action.run.run();
                    return true;
                }
            }

            if (inputBox != null && UiDraw.hit(mx, my, chatX + 10, panelY + panelH - COMPOSER_H, chatW - 20, COMPOSER_H)) {
                setFocused(inputBox);
                inputBox.setFocused(true);
                inputBox.mouseClicked(event, doubleClick);
                return true;
            }
        }
        return super.mouseClicked(event, doubleClick);
    }

    @Override
    public boolean mouseDragged(MouseButtonEvent event, double dx, double dy) {
        if (draggingScrollbar && event.button() == 0) {
            updateScrollFromDrag(event.y());
            pinBottom = scrollTarget >= lastMaxScroll - 2f;
            return true;
        }
        return super.mouseDragged(event, dx, dy);
    }

    @Override
    public boolean mouseReleased(MouseButtonEvent event) {
        if (event.button() == 0 && draggingScrollbar) {
            draggingScrollbar = false;
            return true;
        }
        return super.mouseReleased(event);
    }

    private void updateScrollFromDrag(double mouseY) {
        int travel = Math.max(1, sbTrackH - sbThumbH);
        float frac = (float) ((mouseY - dragOffsetY - sbTrackY) / travel);
        frac = Math.max(0f, Math.min(1f, frac));
        scrollTarget = frac * lastMaxScroll;
        scrollPos = scrollTarget;
    }

    @Override
    public boolean mouseScrolled(double mouseX, double mouseY, double scrollX, double scrollY) {
        if (sidebarVisible && UiDraw.hit(mouseX, mouseY, sideX, panelY + HEADER_H, sideW, panelH - HEADER_H)) {
            if (profilePane.mouseScrolled(scrollY, panelH - HEADER_H)) {
                return true;
            }
        }
        if (UiDraw.hit(mouseX, mouseY, chatX, chatY, chatW, chatH) && lastMaxScroll > 0f) {
            scrollTarget = Math.max(0f, Math.min(lastMaxScroll, scrollTarget - (float) scrollY * 28f));
            pinBottom = scrollTarget >= lastMaxScroll - 2f;
            return true;
        }
        return super.mouseScrolled(mouseX, mouseY, scrollX, scrollY);
    }

    protected CompanionSessionController controller() {
        return controller;
    }

    protected int panelX() { return panelX; }
    protected int panelY() { return panelY; }
    protected int panelW() { return panelW; }
    protected int panelH() { return panelH; }
    protected int sideX() { return sideX; }
    protected int sideW() { return sideW; }

    private record HitAction(int x, int y, int w, int h, Runnable run) {}
    private record BubbleHit(int x, int y, int w, int h, ChatMessage message) {}
    private record MeasuredBlock(ChatMessage message, List<String> lines, int yOffset, int w, int h, int headerSpace) {}
}
