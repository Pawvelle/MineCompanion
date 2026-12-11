package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import org.junit.jupiter.api.Test;

class TextWrapperTest {
    private static int fakeWidth(String s) {
        int w = 0;
        for (int i = 0; i < s.length(); ) {
            int cp = s.codePointAt(i);
            w += cp > 0x7F ? 10 : 6;
            i += Character.charCount(cp);
        }
        return w;
    }

    @Test
    void wrapsMixedChineseAndEnglishRespectingWidth() {
        String text = "挖铁矿石得用 stone_pickaxe 或者更好的镐。\n请帮我准备一把！";
        List<String> lines = TextWrapper.wrap(text, 90, TextWrapperTest::fakeWidth);
        assertTrue(lines.size() >= 3);
        for (String line : lines) {
            assertTrue(fakeWidth(line) <= 90, "Line exceeded width: " + line);
        }
        assertEquals("请帮我准备一把！", lines.getLast());
    }

    @Test
    void hardBreaksOverlongTokenAndPreservesSurrogates() {
        String text = "https://example.com/very_long_segment_1234567890😀😀";
        List<String> lines = TextWrapper.wrap(text, 60, TextWrapperTest::fakeWidth);
        assertTrue(lines.size() >= 4);
        for (String line : lines) {
            assertTrue(fakeWidth(line) <= 60);
        }
        assertTrue(String.join("", lines).contains("😀😀"));
    }
}
