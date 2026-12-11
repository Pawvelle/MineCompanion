package com.minecompanion.client.core;

import java.util.ArrayList;
import java.util.List;
import java.util.function.ToIntFunction;

/**
 * Pure-Java line wrapper supporting CJK ideographs, full-width punctuation,
 * ASCII word boundaries, surrogate pairs, and overlong URL/token splitting.
 */
public final class TextWrapper {
    private TextWrapper() {}

    public static List<String> wrap(String text, int maxWidth, ToIntFunction<String> widthFn) {
        if (text == null || text.isEmpty()) {
            return List.of("");
        }
        int safeWidth = Math.max(16, maxWidth);
        List<String> lines = new ArrayList<>();
        String[] paragraphs = text.split("\n", -1);
        for (String paragraph : paragraphs) {
            if (paragraph.isEmpty()) {
                lines.add("");
                continue;
            }
            wrapParagraph(paragraph, safeWidth, widthFn, lines);
        }
        return lines;
    }

    private static void wrapParagraph(
            String paragraph,
            int maxWidth,
            ToIntFunction<String> widthFn,
            List<String> out
    ) {
        List<String> tokens = tokenize(paragraph);
        StringBuilder current = new StringBuilder();
        for (String token : tokens) {
            String candidate = current + token;
            if (current.isEmpty()) {
                if (widthFn.applyAsInt(token) <= maxWidth) {
                    current.append(token);
                } else {
                    appendHardWrapped(token, maxWidth, widthFn, current, out);
                }
            } else if (widthFn.applyAsInt(candidate) <= maxWidth) {
                current.append(token);
            } else {
                out.add(stripTrailingAsciiSpace(current.toString()));
                current.setLength(0);
                String trimmedLeading = stripLeadingAsciiSpace(token);
                if (!trimmedLeading.isEmpty()) {
                    if (widthFn.applyAsInt(trimmedLeading) <= maxWidth) {
                        current.append(trimmedLeading);
                    } else {
                        appendHardWrapped(trimmedLeading, maxWidth, widthFn, current, out);
                    }
                }
            }
        }
        if (!current.isEmpty()) {
            out.add(stripTrailingAsciiSpace(current.toString()));
        }
    }

    private static void appendHardWrapped(
            String token,
            int maxWidth,
            ToIntFunction<String> widthFn,
            StringBuilder current,
            List<String> out
    ) {
        int i = 0;
        while (i < token.length()) {
            int cp = token.codePointAt(i);
            String ch = new String(Character.toChars(cp));
            i += Character.charCount(cp);
            if (!current.isEmpty() && widthFn.applyAsInt(current + ch) > maxWidth) {
                out.add(current.toString());
                current.setLength(0);
            }
            current.append(ch);
        }
    }

    private static List<String> tokenize(String s) {
        List<String> tokens = new ArrayList<>();
        StringBuilder word = new StringBuilder();
        int i = 0;
        while (i < s.length()) {
            int cp = s.codePointAt(i);
            int len = Character.charCount(cp);
            if (isBreakableIdeograph(cp)) {
                if (!word.isEmpty()) {
                    tokens.add(word.toString());
                    word.setLength(0);
                }
                tokens.add(s.substring(i, i + len));
            } else if (cp == ' ' || cp == '\t') {
                word.append(' ');
                tokens.add(word.toString());
                word.setLength(0);
            } else {
                word.append(s, i, i + len);
            }
            i += len;
        }
        if (!word.isEmpty()) {
            tokens.add(word.toString());
        }
        return tokens;
    }

    private static boolean isBreakableIdeograph(int cp) {
        return (cp >= 0x2E80 && cp <= 0x9FFF)
                || (cp >= 0xAC00 && cp <= 0xD7AF)
                || (cp >= 0xF900 && cp <= 0xFAFF)
                || (cp >= 0xFF00 && cp <= 0xFFEF)
                || (cp >= 0x20000 && cp <= 0x3FFFF);
    }

    private static String stripTrailingAsciiSpace(String s) {
        int end = s.length();
        while (end > 0 && s.charAt(end - 1) == ' ') {
            end--;
        }
        return s.substring(0, end);
    }

    private static String stripLeadingAsciiSpace(String s) {
        int start = 0;
        while (start < s.length() && s.charAt(start) == ' ') {
            start++;
        }
        return s.substring(start);
    }

    public static String ellipsize(String text, int maxWidth, ToIntFunction<String> widthFn) {
        if (text == null || text.isEmpty() || widthFn.applyAsInt(text) <= maxWidth) {
            return text == null ? "" : text;
        }
        String ellipsis = "…";
        int target = Math.max(0, maxWidth - widthFn.applyAsInt(ellipsis));
        StringBuilder sb = new StringBuilder();
        int i = 0;
        while (i < text.length()) {
            int cp = text.codePointAt(i);
            String ch = new String(Character.toChars(cp));
            if (widthFn.applyAsInt(sb + ch) > target) {
                break;
            }
            sb.append(ch);
            i += Character.charCount(cp);
        }
        return sb + ellipsis;
    }
}
