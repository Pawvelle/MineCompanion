package com.minecompanion.client.mc.screen;

import com.minecompanion.client.core.ClientModels.InventoryViewModel;
import com.minecompanion.client.core.ClientModels.ItemEntry;
import com.minecompanion.client.core.TextWrapper;
import com.minecompanion.client.mc.ui.McTheme;
import com.minecompanion.client.mc.ui.UiDraw;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import net.minecraft.ChatFormatting;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/**
 * Read-only Minecraft native inventory & equipment renderer for the companion.
 * Strictly reads backend {@link InventoryViewModel} and never accesses the local player's inventory.
 */
public final class CompanionInventoryView {
    private static final int SLOT_SIZE = 18;
    private static final String[] ARMOR_LABELS = {"头盔", "胸甲", "护腿", "靴子"};

    private CompanionInventoryView() {}

    public static ItemStack resolveItemStack(String rawName, int count) {
        if (rawName == null || rawName.isBlank()) {
            return ItemStack.EMPTY;
        }
        String normalized = rawName.contains(":") ? rawName : "minecraft:" + rawName;
        Identifier id = Identifier.tryParse(normalized);
        if (id == null) {
            return ItemStack.EMPTY;
        }
        // During world transitions an item can exist before its components are bound.
        // Return the usual text fallback until Minecraft can construct the native stack.
        var item = BuiltInRegistries.ITEM.get(id).orElse(null);
        if (item == null || item.value() == Items.AIR || !item.areComponentsBound()) {
            return ItemStack.EMPTY;
        }
        return new ItemStack(item.value(), Math.max(1, count));
    }

    public static int render(
            GuiGraphicsExtractor g,
            Font font,
            InventoryViewModel inv,
            int x,
            int y,
            int width,
            int height,
            int mouseX,
            int mouseY,
            McTheme t
    ) {
        HoveredSlot hovered = null;
        int curY = y;

        if (!inv.slotMode()) {
            return renderFallbackAggregated(g, font, inv, x, curY, width, height, mouseX, mouseY, t);
        }

        int gridW = 9 * SLOT_SIZE;
        int gridX = x + Math.max(0, (width - gridW) / 2);

        // Equipment row: 4 armor slots (5-8), spacer, main hand (ref), off-hand (45)
        UiDraw.drawText(g, font, "装备与手持", x, curY, t.text2(), false);
        curY += 12;

        // Armor 5..8
        for (int i = 0; i < 4; i++) {
            int slotIndex = 5 + i;
            int sx = gridX + i * SLOT_SIZE;
            HoveredSlot h = drawSlot(g, font, inv.slot(slotIndex), sx, curY, ARMOR_LABELS[i], mouseX, mouseY, t);
            if (h != null) {
                hovered = h;
            }
        }

        // Main hand (reference from equipment.hand, never double counted)
        int mainX = gridX + 5 * SLOT_SIZE;
        HoveredSlot mainHover = drawSlot(g, font, inv.mainHand(), mainX, curY, "主手", mouseX, mouseY, t);
        if (mainHover != null) {
            hovered = mainHover;
        }

        // Off-hand (slot 45)
        int offX = gridX + 6 * SLOT_SIZE + 4;
        HoveredSlot offHover = drawSlot(g, font, inv.offHand(), offX, curY, "副手", mouseX, mouseY, t);
        if (offHover != null) {
            hovered = offHover;
        }

        // Crafting 2x2 (1-4) + output (0) compact indicator on right if space
        if (inv.slot(0) != null || inv.slot(1) != null || inv.slot(2) != null
                || inv.slot(3) != null || inv.slot(4) != null) {
            int craftX = gridX + 8 * SLOT_SIZE;
            HoveredSlot craftHover = drawSlot(g, font, inv.slot(0), craftX, curY, "合成输出", mouseX, mouseY, t);
            if (craftHover != null) {
                hovered = craftHover;
            }
        }
        curY += SLOT_SIZE + 8;

        // 27 main inventory slots (9..35)
        UiDraw.drawText(g, font, "背包（27格）", x, curY, t.text2(), false);
        curY += 11;
        for (int row = 0; row < 3; row++) {
            for (int col = 0; col < 9; col++) {
                int slotIndex = 9 + row * 9 + col;
                int sx = gridX + col * SLOT_SIZE;
                int sy = curY + row * SLOT_SIZE;
                HoveredSlot h = drawSlot(g, font, inv.slot(slotIndex), sx, sy, "背包 #" + slotIndex, mouseX, mouseY, t);
                if (h != null) {
                    hovered = h;
                }
            }
        }
        curY += 3 * SLOT_SIZE + 8;

        // 9 hotbar slots (36..44)
        UiDraw.drawText(g, font, "快捷栏（9格）", x, curY, t.text2(), false);
        curY += 11;
        for (int col = 0; col < 9; col++) {
            int slotIndex = 36 + col;
            int sx = gridX + col * SLOT_SIZE;
            HoveredSlot h = drawSlot(g, font, inv.slot(slotIndex), sx, curY, "快捷栏 #" + (col + 1), mouseX, mouseY, t);
            if (h != null) {
                hovered = h;
            }
        }
        curY += SLOT_SIZE + 6;

        // Compact known crafting grid slots 1-4 summary only if non-empty
        List<ItemEntry> craftInputs = new ArrayList<>();
        for (int s = 1; s <= 4; s++) {
            ItemEntry e = inv.slot(s);
            if (e != null) {
                craftInputs.add(e);
            }
        }
        if (!craftInputs.isEmpty() && curY + 26 <= y + height) {
            UiDraw.drawText(g, font, "合成格 (1-4)", x, curY, t.text2(), false);
            curY += 11;
            for (int i = 0; i < craftInputs.size(); i++) {
                HoveredSlot h = drawSlot(g, font, craftInputs.get(i), gridX + i * SLOT_SIZE, curY,
                        "合成格 #" + craftInputs.get(i).slot(), mouseX, mouseY, t);
                if (h != null) {
                    hovered = h;
                }
            }
            curY += SLOT_SIZE + 4;
        }

        if (hovered != null) {
            renderTooltip(g, font, hovered, mouseX, mouseY);
        }
        return curY - y;
    }

    private static int renderFallbackAggregated(
            GuiGraphicsExtractor g,
            Font font,
            InventoryViewModel inv,
            int x,
            int y,
            int width,
            int height,
            int mouseX,
            int mouseY,
            McTheme t
    ) {
        int curY = y;
        UiDraw.drawText(g, font, "背包概览", x, curY, t.text2(), false);
        curY += 13;

        HoveredSlot hovered = null;
        List<ItemEntry> items = inv.aggregatedItems();
        if (items.isEmpty() && inv.equipment().isEmpty()) {
            UiDraw.drawText(g, font, "当前背包为空", x, curY, t.text3(), false);
            return 28;
        }
        int cols = Math.max(4, Math.min(9, width / SLOT_SIZE));
        int gridX = x + Math.max(0, (width - cols * SLOT_SIZE) / 2);
        for (int i = 0; i < items.size(); i++) {
            int row = i / cols;
            int col = i % cols;
            int sx = gridX + col * SLOT_SIZE;
            int sy = curY + row * SLOT_SIZE;
            if (sy + SLOT_SIZE > y + height) {
                break;
            }
            HoveredSlot h = drawSlot(g, font, items.get(i), sx, sy, "背包", mouseX, mouseY, t);
            if (h != null) {
                hovered = h;
            }
        }
        int rows = (items.size() + cols - 1) / cols;
        curY += Math.max(1, rows) * SLOT_SIZE + 6;
        if (hovered != null) {
            renderTooltip(g, font, hovered, mouseX, mouseY);
        }
        return curY - y;
    }

    private static HoveredSlot drawSlot(
            GuiGraphicsExtractor g,
            Font font,
            ItemEntry entry,
            int x,
            int y,
            String slotLabel,
            int mouseX,
            int mouseY,
            McTheme t
    ) {
        boolean isHovered = UiDraw.hit(mouseX, mouseY, x, y, SLOT_SIZE, SLOT_SIZE);
        int bg = isHovered ? t.s2() : t.s1();
        int border = isHovered ? t.accent() : t.hair();
        UiDraw.drawCard(g, x, y, SLOT_SIZE - 1, SLOT_SIZE - 1, 2, bg, border);

        if (entry != null) {
            ItemStack stack = resolveItemStack(entry.name(), entry.count());
            if (!stack.isEmpty()) {
                g.item(stack, x + 1, y + 1);
                String customCount = entry.count() > 1 ? String.valueOf(entry.count()) : null;
                g.itemDecorations(font, stack, x + 1, y + 1, customCount);
            } else {
                String fallback = TextWrapper.ellipsize(entry.name(), SLOT_SIZE - 4, font::width);
                UiDraw.drawText(g, font, fallback, x + 2, y + 5, t.text2(), false);
            }
            if (entry.durabilityRemaining() != null) {
                int dotColor = entry.durabilityRemaining() <= 10 ? t.err()
                        : (entry.durabilityRemaining() <= 35 ? t.waiting() : t.ok());
                g.fill(x + 2, y + SLOT_SIZE - 3, x + 6, y + SLOT_SIZE - 2, dotColor);
            }
            if (isHovered) {
                return new HoveredSlot(entry, stack, slotLabel);
            }
        }
        return null;
    }

    private static void renderTooltip(
            GuiGraphicsExtractor g,
            Font font,
            HoveredSlot hovered,
            int mouseX,
            int mouseY
    ) {
        List<Component> lines = new ArrayList<>();
        if (!hovered.stack.isEmpty()) {
            lines.add(hovered.stack.getHoverName().copy().withStyle(ChatFormatting.WHITE));
        } else {
            lines.add(Component.literal(hovered.entry.name()).withStyle(ChatFormatting.WHITE));
        }
        lines.add(Component.literal(hovered.slotLabel + " · 数量 " + hovered.entry.count())
                .withStyle(ChatFormatting.GRAY));
        if (hovered.entry.durabilityRemaining() != null) {
            lines.add(Component.literal("剩余耐久: " + hovered.entry.durabilityRemaining())
                    .withStyle(ChatFormatting.AQUA));
        }
        g.setTooltipForNextFrame(font, lines, Optional.empty(), mouseX, mouseY);
    }

    private record HoveredSlot(ItemEntry entry, ItemStack stack, String slotLabel) {}
}
