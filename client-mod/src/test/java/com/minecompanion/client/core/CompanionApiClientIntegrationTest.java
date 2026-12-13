package com.minecompanion.client.core;

import static org.junit.jupiter.api.Assertions.*;

import com.google.gson.JsonObject;
import com.minecompanion.client.core.ClientModels.CommandOutcome;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;

class CompanionApiClientIntegrationTest {

    @Test
    void authenticatesWithoutOriginAndExecutesFrozenCommands() throws Exception {
        String token = "test_bearer_token_abc123";
        String session = "sess_http_test_001";
        CopyOnWriteArrayList<String> origins = new CopyOnWriteArrayList<>();
        CopyOnWriteArrayList<String> auths = new CopyOnWriteArrayList<>();
        AtomicReference<String> lastCmdType = new AtomicReference<>();

        HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        server.createContext("/v1/snapshot", ex -> {
            recordHeaders(ex, origins, auths);
            writeJson(ex, 200, """
                    {"session":"%s","seq":10,"lifecycle":"running","model":"ready","auth":"connected","simulated":true,"connected":true,"health":18.5,"food":20.0,"inventory":[],"inventory_slots":[],"equipment":{},"task":null}
                    """.formatted(session));
        });
        server.createContext("/v1/config", ex -> {
            recordHeaders(ex, origins, auths);
            writeJson(ex, 200, """
                    {"session":"%s","config":{"native_chat":false,"max_steps":28,"eat_threshold":12.0}}
                    """.formatted(session));
        });
        server.createContext("/v1/chat/history", ex -> {
            recordHeaders(ex, origins, auths);
            writeJson(ex, 200, """
                    {"session":"%s","seq":10,"messages":[]}
                    """.formatted(session));
        });
        server.createContext("/v1/commands", ex -> {
            recordHeaders(ex, origins, auths);
            String body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            JsonObject obj = ClientJsonParser.parseObject(body);
            String type = obj.get("type").getAsString();
            String id = obj.get("id").getAsString();
            lastCmdType.set(type);
            switch (type) {
                case "chat.send" -> writeJson(ex, 202, "{\"id\":\"" + id + "\",\"accepted\":true}");
                case "task.stop" -> writeJson(ex, 200, "{\"id\":\"" + id + "\",\"accepted\":true,\"confirmed\":true}");
                case "task.resume" -> writeJson(ex, 409, "{\"error\":\"nothing_to_resume\"}");
                case "config.update" -> writeJson(ex, 200,
                        "{\"id\":\"" + id + "\",\"accepted\":true,\"config\":{\"native_chat\":true,\"max_steps\":20,\"eat_threshold\":14.0}}");
                default -> writeJson(ex, 400, "{\"error\":\"invalid_command\"}");
            }
        });
        server.start();

        try {
            int port = server.getAddress().getPort();
            CredentialFile cred = new CredentialFile(null, "127.0.0.1", port, token, session);
            CompanionStore store = new CompanionStore();
            try (CompanionApiClient client = new CompanionApiClient(store, Runnable::run, () -> cred)) {
                // Directly inject active credential via connect without requiring WS on HttpServer, or test HTTP endpoints
                // Note: connect will also hit /v1/events and fail gracefully; test fetchSnapshot + commands cleanly
                client.setAutoReconnect(false);
                client.connect(cred);

                var snap = client.fetchSnapshot().get(5, TimeUnit.SECONDS);
                assertEquals(session, snap.session());
                assertEquals(18.5, snap.health());

                CommandOutcome chatOutcome = client.sendChat("跟着我").get(5, TimeUnit.SECONDS);
                assertTrue(chatOutcome.isOk());
                assertEquals("chat.send", lastCmdType.get());

                CommandOutcome stopOutcome = client.stopTask().get(5, TimeUnit.SECONDS);
                assertTrue(stopOutcome.isOk());
                assertEquals(Boolean.TRUE, stopOutcome.confirmed());

                CommandOutcome resumeOutcome = client.resumeTask().get(5, TimeUnit.SECONDS);
                assertFalse(resumeOutcome.isOk());
                assertEquals("nothing_to_resume", resumeOutcome.errorCode());
                assertTrue(resumeOutcome.localizedMessage().contains("没有可继续"));

                CommandOutcome cfgOutcome = client.updateConfig(Map.of(
                        "native_chat", true,
                        "max_steps", 20,
                        "eat_threshold", 14.0
                )).get(5, TimeUnit.SECONDS);
                assertTrue(cfgOutcome.isOk());
                assertTrue(cfgOutcome.config().nativeChat());
                assertEquals(20, store.config().maxSteps());
                assertEquals(14.0, store.config().eatThreshold());

                assertTrue(origins.isEmpty(), "Client must never send Origin header");
                assertTrue(auths.stream().allMatch(a -> ("Bearer " + token).equals(a)));
            }
        } finally {
            server.stop(0);
        }
    }

    @Test
    void receivesWebsocketWelcomeSnapshotAndLiveChatDeltaCompleted() throws Exception {
        String token = "ws_token_12345";
        String session = "ws_sess_001";
        CountDownLatch delivered = new CountDownLatch(1);

        try (ServerSocket ss = new ServerSocket(0, 1, InetAddress.getLoopbackAddress())) {
            int port = ss.getLocalPort();
            Thread serverThread = new Thread(() -> {
                try (Socket sock = ss.accept()) {
                    InputStream in = sock.getInputStream();
                    OutputStream out = sock.getOutputStream();
                    StringBuilder req = new StringBuilder();
                    byte[] buf = new byte[4096];
                    int read;
                    while ((read = in.read(buf)) != -1) {
                        req.append(new String(buf, 0, read, StandardCharsets.US_ASCII));
                        if (req.toString().contains("\r\n\r\n")) {
                            break;
                        }
                    }
                    String reqStr = req.toString();
                    assertTrue(reqStr.contains("Authorization: Bearer " + token));
                    assertFalse(reqStr.toLowerCase().contains("\norigin:"));
                    String keyLine = reqStr.lines()
                            .filter(l -> l.toLowerCase().startsWith("sec-websocket-key:"))
                            .findFirst().orElseThrow();
                    String key = keyLine.substring(keyLine.indexOf(':') + 1).trim();
                    String accept = Base64.getEncoder().encodeToString(
                            MessageDigest.getInstance("SHA-1")
                                    .digest((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").getBytes(StandardCharsets.US_ASCII))
                    );
                    String handshake = "HTTP/1.1 101 Switching Protocols\r\n"
                            + "Upgrade: websocket\r\n"
                            + "Connection: Upgrade\r\n"
                            + "Sec-WebSocket-Accept: " + accept + "\r\n\r\n";
                    out.write(handshake.getBytes(StandardCharsets.US_ASCII));
                    writeWsTextFrame(out, """
                            {"session":"%s","seq":1,"type":"state.snapshot","data":{"session":"%s","seq":1,"lifecycle":"running","model":"ready","auth":"connected","simulated":false,"connected":true,"health":20.0,"food":20.0,"inventory":[],"inventory_slots":[],"equipment":{},"task":null}}
                            """.formatted(session, session).trim());
                    writeWsTextFrame(out, """
                            {"session":"%s","seq":2,"type":"chat.delta","data":{"id":"m1","text":"你好！"}}
                            """.formatted(session).trim());
                    writeWsTextFrame(out, """
                            {"session":"%s","seq":3,"type":"chat.completed","data":{"id":"m1","status":"completed","text":"你好！"}}
                            """.formatted(session).trim());
                    out.flush();
                    delivered.await(5, TimeUnit.SECONDS);
                } catch (Exception ignored) {
                }
            }, "test-ws-server");
            serverThread.setDaemon(true);
            serverThread.start();

            CredentialFile cred = new CredentialFile(null, "127.0.0.1", port, token, session);
            CompanionStore store = new CompanionStore();
            CountDownLatch completedLatch = new CountDownLatch(1);
            store.addListener(() -> {
                if (store.lastAppliedWsSeq() >= 3L && !store.messages().isEmpty()) {
                    completedLatch.countDown();
                }
            });
            try (CompanionApiClient client = new CompanionApiClient(store, Runnable::run, () -> cred)) {
                client.setAutoReconnect(false);
                client.connect(cred);
                assertTrue(completedLatch.await(5, TimeUnit.SECONDS), "Expected WS frames to reach store");
                assertEquals(WsStatus.CONNECTED, store.wsStatus());
                assertEquals(1, store.messages().size());
                assertEquals("你好！", store.messages().getFirst().text());
                delivered.countDown();
            }
        }
    }

    private static void writeWsTextFrame(OutputStream out, String text) throws IOException {
        byte[] payload = text.getBytes(StandardCharsets.UTF_8);
        out.write(0x81); // FIN + text
        if (payload.length < 126) {
            out.write(payload.length);
        } else {
            out.write(126);
            out.write((payload.length >>> 8) & 0xFF);
            out.write(payload.length & 0xFF);
        }
        out.write(payload);
    }

    private static void recordHeaders(HttpExchange ex, CopyOnWriteArrayList<String> origins, CopyOnWriteArrayList<String> auths) {
        String origin = ex.getRequestHeaders().getFirst("Origin");
        if (origin != null) {
            origins.add(origin);
        }
        String auth = ex.getRequestHeaders().getFirst("Authorization");
        if (auth != null) {
            auths.add(auth);
        }
    }

    private static void writeJson(HttpExchange ex, int status, String json) throws IOException {
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        ex.sendResponseHeaders(status, bytes.length);
        try (OutputStream out = ex.getResponseBody()) {
            out.write(bytes);
        }
    }
}
