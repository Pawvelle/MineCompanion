package com.minecompanion.client.mc;

import java.util.List;
import java.util.Set;
import java.util.TreeSet;

/** Disjoint, finite sets. A natural state may only be restored from its own signed receipt. */
final class ArchitectStates {
    private ArchitectStates() {}

    static final Set<String> SOIL = Set.of(
            "dirt", "coarse_dirt", "grass_block[snowy=false]", "grass_block[snowy=true]");

    static final Set<String> COVER = cover();

    private static Set<String> cover() {
        Set<String> names = new TreeSet<>(List.of(
            "short_grass", "fern", "bush", "short_dry_grass", "tall_dry_grass",
            "dead_bush", "dandelion", "poppy", "blue_orchid", "allium", "azure_bluet",
            "red_tulip", "orange_tulip", "white_tulip", "pink_tulip", "oxeye_daisy",
            "cornflower", "lily_of_the_valley", "tall_grass[half=lower]",
            "tall_grass[half=upper]", "large_fern[half=upper]", "large_fern[half=lower]",
            "snow[layers=1]", "snow[layers=2]", "snow[layers=3]", "snow[layers=4]",
            "snow[layers=5]", "snow[layers=6]", "snow[layers=7]", "snow[layers=8]"));
        for (String flower : List.of("sunflower", "rose_bush", "peony", "lilac")) {
            names.add(flower + "[half=lower]");
            names.add(flower + "[half=upper]");
        }
        for (String facing : List.of("north", "east", "south", "west")) {
            for (int n = 1; n <= 4; n++) {
                names.add("wildflowers[facing=" + facing + ",flower_amount=" + n + "]");
                names.add("leaf_litter[facing=" + facing + ",segment_amount=" + n + "]");
            }
        }
        return Set.copyOf(names);
    }

    static boolean original(String state) {
        return "air".equals(state) || COVER.contains(state) || SOIL.contains(state);
    }

    static void extend(Set<String> names) {
        for (String family : List.of("stone_brick", "stone", "sandstone", "smooth_sandstone",
                "quartz", "smooth_quartz", "oak", "spruce", "dark_oak", "brick", "deepslate_brick")) {
            for (String type : List.of("top", "bottom", "double")) {
                names.add(family + "_slab[type=" + type + ",waterlogged=false]");
            }
            for (String facing : List.of("north", "east", "south", "west")) {
                for (String half : List.of("top", "bottom")) {
                    for (String shape : List.of("straight", "inner_left", "inner_right",
                            "outer_left", "outer_right")) {
                        names.add(family + "_stairs[facing=" + facing + ",half=" + half
                                + ",shape=" + shape + ",waterlogged=false]");
                    }
                }
            }
        }
        var panes = new TreeSet<>(List.of("glass_pane", "oak_fence", "spruce_fence",
                "dark_oak_fence", "iron_bars"));
        for (String item : Set.copyOf(names)) {
            if (item.endsWith("_concrete")) {
                String glass = item.replace("_concrete", "_stained_glass");
                names.add(glass);
                panes.add(glass + "_pane");
            }
        }
        for (String item : panes) {
            for (int mask = 0; mask < 16; mask++) {
                names.add(item + "[east=" + ((mask & 1) != 0) + ",north=" + ((mask & 2) != 0)
                        + ",south=" + ((mask & 4) != 0) + ",waterlogged=false,west="
                        + ((mask & 8) != 0) + "]");
            }
        }
        var sides = List.of("none", "low", "tall");
        for (String east : sides)
            for (String north : sides)
                for (String south : sides)
                    for (String west : sides)
                        for (boolean up : List.of(true, false)) {
                            names.add("stone_brick_wall[east=" + east + ",north=" + north
                                    + ",south=" + south + ",up=" + up
                                    + ",waterlogged=false,west=" + west + "]");
                        }
    }
}
