package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatMessage;
import com.minecompanion.client.core.ClientModels.MessageRole;
import com.minecompanion.client.core.ClientModels.MessageStatus;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.HelpCardLogic.HelpCardModel;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.AvatarStyle;
import com.minecompanion.client.mc.ui.ChatAvailability;
import com.minecompanion.client.mc.ui.ChatLayout;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import com.mojang.blaze3d.platform.InputConstants;
import java.util.ArrayList;
import java.util.HashMap;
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
 * Full in-game AI companion workspace opened via the G keybinding.
 * Closing this screen preserves all backend tasks, chat history, and state.
 */
public class CompanionChatScreen extends Screen {
    private static final int HEADER_H = ChatLayout.HEADER;
    private static final int COMPOSER_H = ChatLayout.COMPOSER;
    private ChatLayout layout;
    private boolean narrowDetails;
    private final Map<ChatMessage, TextBlock> wrapping = new HashMap<>();

    private final AvatarStyle avatar = AvatarStyle.current();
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
        wrapping.clear();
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
        this.inputBox.setHint(Component.literal("给伙伴发消息…"));
        this.inputBox.setValue(this.preservedDraft);
        this.addWidget(this.inputBox);
        if (!layout.detailsOnly()) {
            setInitialFocus(inputBox);
            inputBox.setFocused(true);
        }
        repositionInputBox();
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
        var prefs = controller.preferences();
        layout = ChatLayout.measure(width, height, prefs.scaleMode(),
                prefs.profileCollapsed(), narrowDetails);
        if (layout.contentWidth() != chatW) {
            wrapping.clear();
            draggingScrollbar = false;
            snapNext = pinBottom;
        }
        panelW = layout.width();
        panelH = layout.height();
        panelX = (width - panelW) / 2;
        panelY = (height - panelH) / 2;
        sideW = layout.sideWidth();
        sidebarVisible = sideW > 0;
        chatW = layout.contentWidth();
        chatX = panelX + (layout.chatWidth() - chatW) / 2;
        sideX = panelX + layout.chatWidth();
        this.chatY = panelY + HEADER_H;
        this.chatH = panelH - HEADER_H - COMPOSER_H;
    }

    @Override
    public void extractBackground(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        g.fill(0, 0, width, height, theme().withAlpha(theme().scrim(), 0.55f));
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor g, int mouseX, int mouseY, float partialTick) {
        super.extractRenderState(g, mouseX, mouseY, partialTick);
        computeLayout();
        hitActions.clear();
        bubbleHits.clear();
        sbTrackH = 0;
        lastMaxScroll = 0;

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
        UiDraw.fillRoundedRect(g, panelX + 1, panelY + 1, panelW - 2, HEADER_H - 1, 7, t.panelSolid());
        g.fill(panelX, panelY + HEADER_H - 1, panelX + panelW, panelY + HEADER_H, t.hair());

        drawHeader(g, t, snap, wsStatus, mouseX, mouseY);

        if (sidebarVisible) {
            if (!layout.detailsOnly()) {
                g.fill(sideX, panelY + HEADER_H, sideX + 1, panelY + panelH, t.hair());
            }
            renderSidebarContent(g, t, snap, wsStatus, mouseX, mouseY);
            if (layout.detailsOnly()) return;
        }

        // Keep collaboration actions clear of the input even on small GUI canvases.
        HelpCardModel helpCard = ChatAvailability.of(wsStatus, snap) == ChatAvailability.READY
                ? HelpRequestCard.resolve(controller) : null;
        int helpCardH = helpCard != null
                ? HelpRequestCard.measureHeight(font, helpCard, Math.max(120, chatW - 20))
                : 0;
        int msgAreaY = chatY;
        int msgAreaH = chatH;
        String banner = store.connectionBanner();
        String notice = store.activeTransientNotice();
        String topAlert = banner != null ? banner : notice;
        if (topAlert != null && !topAlert.isBlank() && msgAreaH >= helpCardH + 42) {
            int bannerH = drawTopBanner(g, t, msgAreaY, topAlert, banner != null, mouseX, mouseY);
            msgAreaY += bannerH;
            msgAreaH -= bannerH;
        }

        int transcriptH = helpCard != null ? Math.max(1, msgAreaH - helpCardH - 8) : msgAreaH;
        if (transcriptH >= 16) {
            drawTranscript(g, t, helpCard != null, msgAreaY, transcriptH, mouseX, mouseY, dt);
        }
        if (helpCard != null) {
            int cardY = msgAreaY + msgAreaH - helpCardH - Math.min(4, msgAreaH - helpCardH);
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
        UiDraw.drawCompanionAvatar(g, minecraft, avatar, store.companionName(), avatarX, avatarY, 18, t);

        var availability = ChatAvailability.of(wsStatus, snap);
        int wsColor = switch (availability) {
            case READY -> t.ok();
            case CONNECTING, JOINING -> t.waiting();
            case OFFLINE -> t.err();
        };
        UiDraw.drawStatusDot(g, avatarX + 18, avatarY + 17, 5, wsColor);

        int nameX = avatarX + 26;
        TaskState task = availability == ChatAvailability.READY ? snap.task() : null;
        int taskStep = panelW < 296 ? 26 : 44;
        int actions = task != null && task.isPausedOrWaiting() ? 2 * taskStep
                : task != null && task.isActive() ? taskStep : 0;
        int titleWidth = panelW - 158 - actions;
        String title = TextWrapper.ellipsize(store.companionName(), titleWidth, font::width);
        UiDraw.drawText(g, font, title, nameX, panelY + 7, t.text(), false);
        String sub = TextWrapper.ellipsize(availability.subtitle(snap), titleWidth, font::width);
        UiDraw.drawText(g, font, sub, nameX, panelY + 20, t.text2(), false);

        // Right header controls (built right-to-left)
        int rx = panelX + panelW - 8;
        int btnY = panelY + (HEADER_H - 20) / 2;

        rx -= 22;
        headerAction(g, t, rx, btnY, 22, UiDraw.Glyph.CLOSE, "关闭", false,
                mouseX, mouseY, this::onClose);
        rx -= 26;
        headerAction(g, t, rx, btnY, 22, UiDraw.Glyph.SETTINGS, "设置", false,
                mouseX, mouseY, this::openSettings);
        rx -= 50;
        String label = layout.detailsOnly() ? "对话" : (sidebarVisible ? "收起" : "资料");
        headerAction(g, t, rx, btnY, 46, UiDraw.Glyph.DETAILS, label, sidebarVisible,
                mouseX, mouseY, this::toggleDetails);

        if (task != null && (task.isActive() || task.isPausedOrWaiting())) {
            if (task.isPausedOrWaiting()) {
                rx -= taskStep;
                headerAction(g, t, rx, btnY, taskStep - 2, UiDraw.Glyph.PLAY, "继续", false,
                        mouseX, mouseY, controller::resumeTask);
            }
            rx -= taskStep;
            headerAction(g, t, rx, btnY, taskStep - 2, UiDraw.Glyph.STOP, "停止", false,
                    mouseX, mouseY, controller::stopTask);
        }
    }

    private void toggleDetails() {
        if (layout.narrow()) {
            narrowDetails = !narrowDetails;
        } else {
            controller.preferences().setProfileCollapsed(sidebarVisible);
            controller.savePreferences();
        }
        computeLayout();
        repositionInputBox();
        setFocused(layout.detailsOnly() ? null : inputBox);
    }

    private void headerAction(
            GuiGraphicsExtractor g, McTheme t, int x, int y, int w, UiDraw.Glyph glyph,
            String label, boolean selected, int mouseX, int mouseY, Runnable action
    ) {
        boolean hover = UiDraw.hit(mouseX, mouseY, x, y, w, 20);
        if (selected || hover) UiDraw.fillRoundedRect(g, x, y, w, 20, 5, t.s2());
        int ink = hover || selected ? t.text() : t.text2();
        UiDraw.glyph(g, glyph, x + 4, y + 3, 14, ink);
        if (w > 24) {
            UiDraw.drawText(g, font, label, x + 20, y + 6, ink, false);
        } else if (hover) {
            g.setTooltipForNextFrame(Component.literal(label), mouseX, mouseY);
        }
        hitActions.add(new HitAction(x, y, w, 20, action));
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
        int textMaxW = Math.max(80, chatW - 32 - (showReconnect ? btnW + 8 : 0));
        List<String> lines = TextWrapper.wrap(message, textMaxW, font::width);
        if (lines.size() > 2) {
            lines = List.of(lines.getFirst(),
                    TextWrapper.ellipsize(lines.get(1) + "…", textMaxW, font::width));
        }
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
            boolean hasHelpCard,
            int areaY,
            int areaH,
            int mouseX,
            int mouseY,
            float dt
    ) {
        var store = controller.store();
        List<ChatMessage> messages = store.messages();
        boolean awaiting = store.isAwaitingReply();
        int padX = 14;
        if (messages.isEmpty() && !awaiting && !hasHelpCard) {
            drawWelcome(g, t, areaY, areaH, mouseX, mouseY);
            return;
        }

        // Measure all blocks
        List<MeasuredBlock> blocks = new ArrayList<>();
        int totalH = 14;
        int copyWidth = font.width("已复制") + 10;
        // ChatMessage records are immutable. Only streaming updates and reflow need measuring.
        if (wrapping.size() > 512) wrapping.clear();
        long nowMs = System.currentTimeMillis();

        TaskState task = store.snapshot().task();
        String activeHelpTaskId = hasHelpCard && task != null ? task.id() : null;
        for (ChatMessage msg : messages) {
            if (activeHelpTaskId != null && activeHelpTaskId.equals(msg.linkedHelpTaskId())) {
                // Skip full duplicate bubble while the structured help card is shown directly below.
                continue;
            }
            TextBlock text = wrapping.computeIfAbsent(msg, key -> {
                boolean player = key.role() == MessageRole.PLAYER;
                int limit = layout.maxBubbleWidth(player, copyWidth);
                var lines = TextWrapper.wrap(key.text(), limit - 18, font::width);
                int measured = 0;
                for (String line : lines) measured = Math.max(measured, font.width(line));
                int minimum = key.proactive() || "vanilla".equals(key.origin()) ? 108 : 60;
                return new TextBlock(lines, Math.min(limit, Math.max(minimum, measured + 18)));
            });
            int headerSpace = msg.role() == MessageRole.COMPANION && msg.proactive() ? 12 : 0;
            if (msg.role() == MessageRole.PLAYER && "vanilla".equals(msg.origin())) {
                headerSpace = 12;
            }
            int bw = text.width();
            int bh = text.lines().size() * 13 + 12 + headerSpace;
            if (msg.errorText() != null) {
                bh += 12;
            }
            blocks.add(new MeasuredBlock(msg, text.lines(), totalH, bw, bh, headerSpace));
            totalH += bh + 10;
        }

        if (awaiting) {
            blocks.add(new MeasuredBlock(null, List.of(), totalH, 80, 24, 0));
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
        scrollPos = Math.min(maxScroll, scrollPos);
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
                int bx = chatX + padX;
                UiDraw.drawCompanionAvatar(g, minecraft, avatar, store.companionName(),
                        bx, y + 4, 16, t);
                int dots = (int) ((nowMs / 350L) % 4);
                String label = "正在回复" + ".".repeat(dots);
                UiDraw.drawText(g, font, label, bx + 26, y + 8, t.text2(), false);
                continue;
            }
            ChatMessage msg = block.message;
            boolean isPlayer = msg.role() == MessageRole.PLAYER;
            int bx = isPlayer ? chatX + chatW - padX - block.w : chatX + padX + 18;
            if (isPlayer) {
                int fill = msg.status() == MessageStatus.SENDING
                        ? t.withAlpha(t.playerBubble(), 0.7f) : t.playerBubble();
                int border = msg.status() == MessageStatus.FAILED ? t.err() : 0;
                UiDraw.drawCard(g, bx, y, block.w, block.h, 10, fill, border);
            } else if (msg.role() == MessageRole.COMPANION) {
                UiDraw.drawCompanionAvatar(g, minecraft, avatar, store.companionName(),
                        chatX + padX, y + 3, 16, t);
            }

            int textStartY = y + 6;
            if (block.headerSpace > 0) {
                String tag = isPlayer ? (msg.from() + " · 原版聊天") : (store.companionName() + " · 主动消息");
                UiDraw.drawText(g, font, TextWrapper.ellipsize(tag, block.w - 18, font::width),
                        bx + 9, textStartY, t.text2(), false);
                textStartY += block.headerSpace;
            }
            int ink = msg.role() == MessageRole.SYSTEM ? t.text2() : t.text();
            for (int i = 0; i < block.lines.size(); i++) {
                UiDraw.drawText(g, font, block.lines.get(i), bx + 9, textStartY + i * 13, ink, false);
            }
            if (msg.errorText() != null) {
                UiDraw.drawText(g, font, "发送失败", bx + 9, y + block.h - 13, t.err(), false);
            }

            boolean copied = msg.id().equals(copiedMessageId) && nowMs < copiedUntilMs;
            String copyLabel = copied ? "已复制" : "复制";
            int cw = font.width(copyLabel) + 10;
            int cx = isPlayer ? bx - cw - 4 : bx + block.w + 4;
            int cy = Math.max(areaY, y + 2);
            // Keep the hover target contiguous while the cursor travels to the action.
            boolean hovered = UiDraw.hit(mouseX, mouseY, Math.min(bx, cx), y,
                    block.w + cw + 4, block.h)
                    && UiDraw.hit(mouseX, mouseY, chatX, areaY, chatW, areaH);
            if ((hovered || copied) && !msg.text().isEmpty() && cy + 15 <= y + block.h
                    && ChatLayout.accessible(cy, 15, areaY, areaH)) {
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
            this.sbTrackH = areaH - 8;
            this.sbThumbH = Math.max(Math.min(16, sbTrackH), Math.round(sbTrackH * (areaH / (float) totalH)));
            float ratio = maxScroll <= 0 ? 0 : scrollPos / maxScroll;
            this.sbThumbY = sbTrackY + Math.round((sbTrackH - sbThumbH) * ratio);
            UiDraw.fillRoundedRect(g, sbTrackX, sbThumbY, 3, sbThumbH, 1, t.s3());
        } else {
            this.sbTrackH = 0;
        }

        // Floating Jump to Bottom button when scrolled up
        if (areaH >= 28 && !pinBottom && maxScroll - scrollPos > 24f) {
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
        var availability = ChatAvailability.of(store.wsStatus(), store.snapshot());
        boolean ready = availability == ChatAvailability.READY;
        if (areaH < 68) return;
        boolean suggest = ready && inputBox.getValue().isBlank() && areaH >= 94;
        boolean compact = suggest && areaH < 106;
        int cy = areaY + (areaH - (compact ? 88 : suggest ? 100 : 68)) / 2;
        UiDraw.drawMark(g, cx - 16, cy, 32, t);
        String greeting = ready ? "今天想一起做什么？" : availability.status;
        UiDraw.drawText(g, font, greeting, cx - font.width(greeting) / 2, cy + 42, t.text(), false);
        String hint = switch (availability) {
            case READY -> "按 Enter 发送消息";
            case OFFLINE -> "先在 MineCompanion 中启动伙伴";
            case JOINING, CONNECTING -> "连接好后就可以发消息了";
        };
        UiDraw.drawText(g, font, hint, cx - font.width(hint) / 2, cy + 57, t.text2(), false);
        if (!suggest) return;

        String[] starters = {"跟我来", "你在哪里？", "背包里有什么？"};
        int chipY = cy + (compact ? 68 : 78);
        int totalChipW = 0;
        for (String s : starters) {
            totalChipW += font.width(s) + 16 + 6;
        }
        int sx = cx - Math.min(chatW - 24, totalChipW - 6) / 2;
        for (String starter : starters) {
            int cw = font.width(starter) + 16;
            if (sx + cw > chatX + chatW - 10) {
                break;
            }
            boolean hov = UiDraw.hit(mouseX, mouseY, sx, chipY, cw, 20);
            UiDraw.drawButton(g, font, sx, chipY, cw, 20, starter, hov, true, t.s1(), t.hair(), t.text());
            hitActions.add(new HitAction(sx, chipY, cw, 20, () -> {
                if (inputBox.getValue().isBlank()) inputBox.setValue(starter);
                setFocused(inputBox);
                inputBox.setFocused(true);
                pinBottom = true;
            }));
            sx += cw + 6;
        }
    }

    private void drawComposer(
            GuiGraphicsExtractor g,
            McTheme t,
            int mouseX,
            int mouseY,
            float partialTick
    ) {
        int barY = panelY + panelH - COMPOSER_H;
        int boxX = chatX + 10;
        int boxY = barY + 3;
        int boxW = chatW - 20;
        int boxH = COMPOSER_H - 12;
        int border = inputBox != null && inputBox.isFocused() ? t.s3() : t.hair();
        UiDraw.drawCard(g, boxX, boxY, boxW, boxH, 10, t.s1(), border);

        repositionInputBox();
        if (inputBox != null) {
            inputBox.setTextColor(t.text());
            inputBox.extractRenderState(g, mouseX, mouseY, partialTick);
        }

        var store = controller.store();
        var availability = ChatAvailability.of(store.wsStatus(), store.snapshot());
        int sendW = availability == ChatAvailability.READY ? 22 : 44;
        int sendX = boxX + boxW - sendW - 4;
        int sendY = boxY + 4;
        UiDraw.sendButton(g, font, sendX, sendY, sendW, boxH - 8, availability,
                availability.enabled(inputBox.getValue()), mouseX, mouseY, t);
        hitActions.add(new HitAction(sendX, sendY, sendW, boxH - 8, this::submitCurrentInput));
    }

    private void repositionInputBox() {
        if (inputBox == null) {
            return;
        }
        int barY = panelY + panelH - COMPOSER_H;
        inputBox.visible = !layout.detailsOnly();
        if (!inputBox.visible) {
            inputBox.setFocused(false);
            return;
        }
        inputBox.setX(chatX + 20);
        inputBox.setY(barY + 14);
        boolean ready = ChatAvailability.of(controller.store().wsStatus(),
                controller.store().snapshot()) == ChatAvailability.READY;
        inputBox.setWidth(Math.max(60, chatW - (ready ? 64 : 86)));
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
        if (inputBox == null || layout.detailsOnly()) return;
        var store = controller.store();
        var availability = ChatAvailability.of(store.wsStatus(), store.snapshot());
        if (availability == ChatAvailability.OFFLINE) controller.connectAutoOrLatest();
        if (availability != ChatAvailability.READY) return;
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
            if (layout.detailsOnly()) toggleDetails();
            else onClose();
            return true;
        }
        if (layout.detailsOnly()) return false;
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
        if (layout.detailsOnly()) return false;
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
        return !layout.detailsOnly() && super.mouseClicked(event, doubleClick);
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
    private record TextBlock(List<String> lines, int width) {}
    private record MeasuredBlock(ChatMessage message, List<String> lines, int yOffset, int w, int h, int headerSpace) {}
}
