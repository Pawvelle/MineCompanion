package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.HelpCardLogic;
import com.minecompanion.client.core.HelpCardLogic.HelpCardModel;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.CompanionSessionController;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.world.item.ItemStack;

/**
 * Compact structured collaboration card rendered when the companion enters
 * {@code waiting_for_player} (tool, materials, mine, route, player, or safety).
 */
public final class HelpRequestCard {
    public record CardHit(int x, int y, int w, int h, Runnable action) {}

    private HelpRequestCard() {}

    public static int measureHeight(Font font, HelpCardModel card, int width) {
        if (card == null) {
            return 0;
        }
        int textW = Math.max(80, width - 24);
        List<String> subLines = TextWrapper.wrap(card.subtitle(), textW, font::width);
        int h = 18 + Math.min(2, subLines.size()) * 11 + 26;
        if (!card.itemOptions().isEmpty()) {
            h += 22;
        }
        return h;
    }

    public static List<CardHit> render(
            GuiGraphicsExtractor g,
            Font font,
            CompanionSessionController controller,
            HelpCardModel card,
            int x,
            int y,
            int width,
            int mouseX,
            int mouseY,
            McTheme t
    ) {
        List<CardHit> hits = new ArrayList<>();
        if (card == null) {
            return hits;
        }
        int cardH = measureHeight(font, card, width);
        UiDraw.drawCard(g, x, y, width, cardH, 6, t.helpCardBg(), t.helpCardBorder());

        UiDraw.drawStatusDot(g, x + 10, y + 10, 5, t.waiting());
        UiDraw.drawText(g, font, TextWrapper.ellipsize("协作请求 · " + card.title(),
                width - 26, font::width), x + 17, y + 6, t.waiting(), false);

        int curY = y + 18;
        List<String> subLines = TextWrapper.wrap(card.subtitle(), Math.max(80, width - 24), font::width);
        for (int i = 0; i < Math.min(2, subLines.size()); i++) {
            String line = subLines.get(i);
            if (i == 1 && subLines.size() > 2) {
                line = TextWrapper.ellipsize(line + "…", width - 20, font::width);
            }
            UiDraw.drawText(g, font, line, x + 10, curY, t.text(), false);
            curY += 11;
        }

        if (!card.itemOptions().isEmpty()) {
            curY += 2;
            int ox = x + 10;
            int maxShow = Math.min(4, card.itemOptions().size());
            for (int i = 0; i < maxShow; i++) {
                String opt = card.itemOptions().get(i);
                ItemStack stack = CompanionInventoryView.resolveItemStack(opt, 1);
                String name = stack.isEmpty() ? opt : stack.getHoverName().getString();
                int chipW = Math.min(120, font.width(name) + (stack.isEmpty() ? 10 : 24));
                if (ox + chipW > x + width - 10) {
                    break;
                }
                UiDraw.drawCard(g, ox, curY, chipW, 18, 4, t.s1(), t.hair());
                if (!stack.isEmpty()) {
                    g.item(stack, ox + 2, curY + 1);
                    UiDraw.drawText(g, font, TextWrapper.ellipsize(name, chipW - 22, font::width),
                            ox + 20, curY + 5, t.text(), false);
                } else {
                    UiDraw.drawText(g, font, TextWrapper.ellipsize(name, chipW - 8, font::width),
                            ox + 5, curY + 5, t.text(), false);
                }
                ox += chipW + 4;
            }
            curY += 20;
        }

        int btnY = y + cardH - 22;
        int bx = x + 10;
        if (card.showFollowMeAction()) {
            int fw = 52;
            boolean hov = UiDraw.hit(mouseX, mouseY, bx, btnY, fw, 17);
            UiDraw.drawButton(g, font, bx, btnY, fw, 17, card.followMeText(), hov, true,
                    t.accent(), 0, t.onAccent());
            hits.add(new CardHit(bx, btnY, fw, 17, () -> controller.sendChat(card.followMeText())));
            bx += fw + 6;
        }
        int cw = 58;
        boolean resHov = UiDraw.hit(mouseX, mouseY, bx, btnY, cw, 17);
        UiDraw.drawButton(g, font, bx, btnY, cw, 17, "继续任务", resHov, true,
                card.showFollowMeAction() ? t.s2() : t.accent(),
                card.showFollowMeAction() ? t.hair() : 0,
                card.showFollowMeAction() ? t.text() : t.onAccent());
        hits.add(new CardHit(bx, btnY, cw, 17, controller::resumeTask));
        bx += cw + 6;

        int sw = 58;
        boolean stopHov = UiDraw.hit(mouseX, mouseY, bx, btnY, sw, 17);
        UiDraw.drawButton(g, font, bx, btnY, sw, 17, "停止任务", stopHov, true,
                t.s2(), t.hair(), t.text());
        hits.add(new CardHit(bx, btnY, sw, 17, controller::stopTask));

        return hits;
    }

    public static HelpCardModel resolve(CompanionSessionController controller) {
        return HelpCardLogic.fromTask(controller.store().snapshot().task());
    }
}
