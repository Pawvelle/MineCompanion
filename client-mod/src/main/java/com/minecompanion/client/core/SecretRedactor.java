package com.minecompanion.client.core;

/**
 * Masks sensitive bearer tokens before strings are surfaced in logs or UI messages.
 */
public final class SecretRedactor {
    private SecretRedactor() {}

    public static String redact(String text, String token) {
        if (text == null || text.isEmpty()) {
            return text;
        }
        String sanitized = text.replaceAll("(?i)Bearer\\s+[A-Za-z0-9._~+/-]+=*", "Bearer [REDACTED]");
        if (token != null && !token.isEmpty()) {
            sanitized = sanitized.replace(token, "[REDACTED]");
        }
        return sanitized;
    }

    public static String shortSession(String session) {
        if (session == null || session.isBlank()) {
            return "未知";
        }
        return session.length() <= 8 ? session : session.substring(0, 8) + "…";
    }
}
