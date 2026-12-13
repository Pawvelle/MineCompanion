package com.minecompanion.client.core;

import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.google.gson.JsonSyntaxException;
import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatHistoryPage;
import com.minecompanion.client.core.ClientModels.CommandOutcome;
import com.minecompanion.client.core.ClientModels.ConfigEnvelope;
import com.minecompanion.client.core.ClientModels.PublicConfig;
import com.minecompanion.client.core.ClientModels.WsEvent;
import com.minecompanion.client.core.ClientModels.WsStatus;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.WebSocket;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Supplier;

/**
 * Asynchronous HTTP/1.1 + WebSocket client adhering strictly to {@code client-api-v1}.
 * Never touches Minecraft render thread directly; all store mutations run via {@code uiExecutor}.
 */
public final class CompanionApiClient implements AutoCloseable {
    private static final Gson GSON = new Gson();
    private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(8);
    private static final Duration STOP_TIMEOUT = Duration.ofSeconds(12);

    private final CompanionStore store;
    private final Executor uiExecutor;
    private final Supplier<CredentialFile> credentialReloader;
    private final HttpClient httpClient;
    private final ScheduledExecutorService scheduler;
    private final AtomicBoolean closed = new AtomicBoolean(false);

    private volatile CredentialFile activeCredential;
    private volatile WebSocket activeSocket;
    private volatile boolean manualDisconnect = false;
    private volatile boolean autoReconnect = true;
    private volatile int reconnectAttempt = 0;
    private ScheduledFuture<?> reconnectFuture;
    private volatile AtomicBoolean syncInFlight = new AtomicBoolean(false);
    private volatile long connectionGeneration = 0L;

    public CompanionApiClient(
            CompanionStore store,
            Executor uiExecutor,
            Supplier<CredentialFile> credentialReloader
    ) {
        this.store = Objects.requireNonNull(store);
        this.uiExecutor = Objects.requireNonNull(uiExecutor);
        this.credentialReloader = credentialReloader;
        this.scheduler = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "minecompanion-net");
            t.setDaemon(true);
            return t;
        });
        this.httpClient = HttpClient.newBuilder()
                .version(HttpClient.Version.HTTP_1_1)
                .connectTimeout(Duration.ofSeconds(5))
                .executor(scheduler)
                .build();

        this.store.setSyncCallbacks(new CompanionStore.SyncCallbacks() {
            @Override
            public void onSnapshotReset(String session) {
                fetchHistoryAndConfig();
            }

            @Override
            public void onSeqGap(String session, long lastAppliedSeq) {
                scheduleImmediateReconnect(session, lastAppliedSeq);
            }

            @Override
            public void onSnapshotReconcileNeeded(String reason) {
                fetchSnapshot();
            }

            @Override
            public void onSessionChanged(String newSession) {
                scheduleImmediateReconnect(null, -1L);
            }
        });
    }

    public static String newCommandId() {
        return UUID.randomUUID().toString().replace("-", "");
    }

    public boolean canAutoDiscover() {
        return !closed.get() && !manualDisconnect && autoReconnect;
    }

    public void setAutoReconnect(boolean autoReconnect) {
        this.autoReconnect = autoReconnect;
    }

    public synchronized CredentialFile activeCredential() {
        return activeCredential;
    }

    public synchronized void connect(CredentialFile credential) {
        if (closed.get() || credential == null) {
            return;
        }
        cancelReconnectTimer();
        this.manualDisconnect = false;
        this.reconnectAttempt = 0;
        boolean sameCredential = credential.equals(this.activeCredential);
        this.activeCredential = credential;
        if (!sameCredential) {
            syncInFlight = new AtomicBoolean(false);
            uiExecutor.execute(store::resetForNewConnection);
        }
        openWebSocket(null, -1L);
    }

    public synchronized void disconnect(boolean manual) {
        this.manualDisconnect = manual;
        cancelReconnectTimer();
        connectionGeneration++;
        WebSocket ws = this.activeSocket;
        this.activeSocket = null;
        if (ws != null) {
            try {
                ws.sendClose(WebSocket.NORMAL_CLOSURE, "client disconnect");
            } catch (Exception ignored) {
                ws.abort();
            }
        }
        uiExecutor.execute(() -> store.setWsStatus(
                WsStatus.DISCONNECTED,
                manual ? null : store.connectionBanner()
        ));
    }

    public synchronized void reconnectWithLatestCredential() {
        CredentialFile reloaded = credentialReloader != null ? credentialReloader.get() : null;
        if (reloaded == null) {
            reloaded = this.activeCredential;
        }
        if (reloaded == null) {
            uiExecutor.execute(() -> store.setWsStatus(WsStatus.ERROR, ErrorLocalizer.localizeCredentialMissing()));
            return;
        }
        connect(reloaded);
    }

    private synchronized void openWebSocket(String cursorSession, long afterSeq) {
        if (closed.get() || manualDisconnect || activeCredential == null) {
            return;
        }
        WebSocket previous = this.activeSocket;
        if (previous != null) {
            this.activeSocket = null;
            previous.abort();
        }

        final long gen = ++connectionGeneration;
        final CredentialFile cred = activeCredential;
        String path = "/v1/events";
        if (cursorSession != null && !cursorSession.isBlank() && afterSeq >= 0L) {
            path = "/v1/events?session=" + cursorSession + "&after=" + afterSeq;
        }
        URI uri = URI.create(cred.wsBaseUrl() + path);
        WsStatus status = reconnectAttempt > 0 ? WsStatus.RECONNECTING : WsStatus.CONNECTING;
        uiExecutor.execute(() -> store.setWsStatus(status, null));

        httpClient.newWebSocketBuilder()
                .connectTimeout(Duration.ofSeconds(5))
                .header("Authorization", "Bearer " + cred.token())
                .buildAsync(uri, new SocketListener(gen, cred))
                .whenComplete((ws, err) -> {
                    if (err != null) {
                        handleSocketFailure(gen, cred, err);
                    } else if (cursorSession != null && !cursorSession.isBlank() && afterSeq >= 0L) {
                        synchronized (CompanionApiClient.this) {
                            if (gen != connectionGeneration || closed.get() || manualDisconnect) {
                                return;
                            }
                        }
                        fetchSnapshot();
                    }
                });
    }

    private synchronized void scheduleImmediateReconnect(String cursorSession, long afterSeq) {
        if (closed.get() || manualDisconnect) {
            return;
        }
        cancelReconnectTimer();
        scheduler.execute(() -> openWebSocket(cursorSession, afterSeq));
    }

    private synchronized void scheduleReconnectBackoff() {
        if (closed.get() || manualDisconnect || !autoReconnect) {
            return;
        }
        cancelReconnectTimer();
        reconnectAttempt++;
        long delayMs = Math.min(10000L, 1000L * (1L << Math.min(reconnectAttempt - 1, 3)));
        long expected = connectionGeneration;
        reconnectFuture = scheduler.schedule(() -> {
            if (closed.get() || manualDisconnect) {
                return;
            }
            CredentialFile reloaded = credentialReloader == null ? null : credentialReloader.get();
            String currentSession = store.session();
            long seq = store.lastAppliedWsSeq();
            synchronized (CompanionApiClient.this) {
                if (!canAutoDiscover() || expected != connectionGeneration) return;
                if (reloaded != null && !reloaded.equals(activeCredential)) {
                    connect(reloaded);
                } else if (reloaded == null && activeCredential.sourcePath() != null
                        && credentialReloader != null) {
                    scheduleReconnectBackoff();
                } else {
                    openWebSocket(currentSession.isEmpty() ? null : currentSession, seq);
                }
            }
        }, delayMs, TimeUnit.MILLISECONDS);
    }

    private void cancelReconnectTimer() {
        if (reconnectFuture != null) {
            reconnectFuture.cancel(false);
            reconnectFuture = null;
        }
    }

    private void handleSocketFailure(long gen, CredentialFile cred, Throwable err) {
        synchronized (this) {
            if (gen != connectionGeneration || closed.get() || manualDisconnect) {
                return;
            }
            activeSocket = null;
        }
        String raw = err == null ? "" : String.valueOf(err.getMessage());
        String banner = raw.contains("401")
                ? ErrorLocalizer.localizeApiError(401, "unauthorized")
                : ErrorLocalizer.localizeTransportFailure(SecretRedactor.redact(raw, cred.token()));
        uiExecutor.execute(() -> store.setWsStatus(
                autoReconnect ? WsStatus.RECONNECTING : WsStatus.ERROR,
                banner
        ));
        scheduleReconnectBackoff();
    }

    private void applyIfCurrent(CredentialFile cred, Runnable update) {
        uiExecutor.execute(() -> {
            if (!closed.get() && !manualDisconnect && cred.equals(activeCredential)) {
                update.run();
            }
        });
    }

    public CompletableFuture<AgentSnapshot> fetchSnapshot() {
        CredentialFile cred = activeCredential;
        if (cred == null) {
            return CompletableFuture.failedFuture(new IllegalStateException(ErrorLocalizer.localizeCredentialMissing()));
        }
        HttpRequest req = authorizedGet(cred, "/v1/snapshot");
        return httpClient.sendAsync(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
                .thenApply(resp -> {
                    ensureOkJson(resp, cred);
                    AgentSnapshot snap = ClientJsonParser.parseSnapshot(ClientJsonParser.parseObject(resp.body()));
                    applyIfCurrent(cred, () -> store.applyHttpSnapshot(snap));
                    return snap;
                });
    }

    public CompletableFuture<Void> fetchHistoryAndConfig() {
        AtomicBoolean syncing = syncInFlight;
        if (!syncing.compareAndSet(false, true)) {
            return CompletableFuture.completedFuture(null);
        }
        CredentialFile cred = activeCredential;
        if (cred == null) {
            syncing.set(false);
            return CompletableFuture.completedFuture(null);
        }
        CompletableFuture<Void> historyFuture = httpClient
                .sendAsync(authorizedGet(cred, "/v1/chat/history"), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
                .thenAccept(resp -> {
                    ensureOkJson(resp, cred);
                    ChatHistoryPage page = ClientJsonParser.parseChatHistory(ClientJsonParser.parseObject(resp.body()));
                    applyIfCurrent(cred, () -> store.mergeChatHistory(page));
                });
        CompletableFuture<Void> configFuture = httpClient
                .sendAsync(authorizedGet(cred, "/v1/config"), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
                .thenAccept(resp -> {
                    ensureOkJson(resp, cred);
                    ConfigEnvelope env = ClientJsonParser.parseConfigEnvelope(ClientJsonParser.parseObject(resp.body()));
                    applyIfCurrent(cred, () -> store.applyConfig(env.session(), env.config()));
                });
        return CompletableFuture.allOf(historyFuture, configFuture)
                .whenComplete((ignored, err) -> syncing.set(false));
    }

    public CompletableFuture<CommandOutcome> sendChat(String text) {
        if (text == null || text.trim().isEmpty() || text.codePointCount(0, text.length()) > 512) {
            String msg = ErrorLocalizer.localizeApiError(400, "invalid_text");
            return CompletableFuture.completedFuture(
                    new CommandOutcome("", false, false, null, null, "invalid_text", null, msg)
            );
        }
        String commandId = newCommandId();
        JsonObject payload = baseCommand("chat.send", commandId);
        if (payload == null) {
            String msg = ErrorLocalizer.localizeCredentialMissing();
            return CompletableFuture.completedFuture(
                    new CommandOutcome(commandId, false, false, null, null, "not_connected", null, msg)
            );
        }
        payload.addProperty("text", text);
        String rawJson = GSON.toJson(payload);
        if (rawJson.getBytes(StandardCharsets.UTF_8).length > 8192) {
            String msg = ErrorLocalizer.localizeApiError(400, "invalid_text");
            return CompletableFuture.completedFuture(
                    new CommandOutcome(commandId, false, false, null, null, "invalid_text", null, msg)
            );
        }
        uiExecutor.execute(() -> store.beginLocalOutgoingMessage(commandId, null, text.trim()));
        return submitCommandWithSafeRetry(commandId, rawJson, REQUEST_TIMEOUT, 1)
                .thenApply(outcome -> {
                    if (outcome.isOk()) {
                        uiExecutor.execute(() -> store.markLocalMessageAccepted(commandId));
                    } else {
                        uiExecutor.execute(() -> store.markLocalMessageFailed(commandId, outcome.localizedMessage()));
                    }
                    return outcome;
                });
    }

    public CompletableFuture<CommandOutcome> stopTask() {
        String commandId = newCommandId();
        JsonObject payload = baseCommand("task.stop", commandId);
        if (payload == null) {
            return CompletableFuture.completedFuture(
                    new CommandOutcome(commandId, false, false, false, null, "not_connected", null,
                            ErrorLocalizer.localizeCredentialMissing())
            );
        }
        String rawJson = GSON.toJson(payload);
        return submitCommandWithSafeRetry(commandId, rawJson, STOP_TIMEOUT, 1)
                .thenApply(outcome -> {
                    if (!outcome.isOk()) {
                        uiExecutor.execute(() -> store.showTransientNotice(outcome.localizedMessage(), 5000L));
                    } else {
                        fetchSnapshot();
                    }
                    return outcome;
                });
    }

    public CompletableFuture<CommandOutcome> resumeTask() {
        String commandId = newCommandId();
        JsonObject payload = baseCommand("task.resume", commandId);
        if (payload == null) {
            return CompletableFuture.completedFuture(
                    new CommandOutcome(commandId, false, false, null, null, "not_connected", null,
                            ErrorLocalizer.localizeCredentialMissing())
            );
        }
        String rawJson = GSON.toJson(payload);
        return submitCommandWithSafeRetry(commandId, rawJson, REQUEST_TIMEOUT, 1)
                .thenApply(outcome -> {
                    if (!outcome.isOk()) {
                        uiExecutor.execute(() -> store.showTransientNotice(outcome.localizedMessage(), 5000L));
                    } else {
                        fetchSnapshot();
                    }
                    return outcome;
                });
    }

    public CompletableFuture<CommandOutcome> updateConfig(Map<String, Object> fields) {
        if (fields == null || fields.isEmpty()) {
            String msg = ErrorLocalizer.localizeApiError(400, "invalid_config");
            return CompletableFuture.completedFuture(
                    new CommandOutcome("", false, false, null, null, "invalid_config", null, msg)
            );
        }
        String commandId = newCommandId();
        JsonObject payload = baseCommand("config.update", commandId);
        if (payload == null) {
            return CompletableFuture.completedFuture(
                    new CommandOutcome(commandId, false, false, null, null, "not_connected", null,
                            ErrorLocalizer.localizeCredentialMissing())
            );
        }
        JsonObject cfg = new JsonObject();
        for (Map.Entry<String, Object> entry : fields.entrySet()) {
            switch (entry.getKey()) {
                case "native_chat" -> {
                    if (entry.getValue() instanceof Boolean b) {
                        cfg.addProperty("native_chat", b);
                    }
                }
                case "max_steps" -> {
                    if (entry.getValue() instanceof Number n) {
                        cfg.addProperty("max_steps", n.intValue());
                    }
                }
                case "eat_threshold" -> {
                    if (entry.getValue() instanceof Number n) {
                        cfg.addProperty("eat_threshold", n.doubleValue());
                    }
                }
                default -> {
                    // Reject unsupported runtime config fields such as model/provider.
                }
            }
        }
        if (cfg.isEmpty()) {
            String msg = ErrorLocalizer.localizeApiError(400, "invalid_config");
            return CompletableFuture.completedFuture(
                    new CommandOutcome(commandId, false, false, null, null, "invalid_config", null, msg)
            );
        }
        payload.add("config", cfg);
        String rawJson = GSON.toJson(payload);
        return submitCommandWithSafeRetry(commandId, rawJson, REQUEST_TIMEOUT, 1)
                .thenApply(outcome -> {
                    if (outcome.isOk() && outcome.config() != null) {
                        String currentSession = payload.get("session").getAsString();
                        uiExecutor.execute(() -> store.applyConfig(currentSession, outcome.config()));
                    } else if (!outcome.isOk()) {
                        uiExecutor.execute(() -> store.showTransientNotice(outcome.localizedMessage(), 5000L));
                    }
                    return outcome;
                });
    }

    private JsonObject baseCommand(String type, String commandId) {
        CredentialFile cred = activeCredential;
        String currentSession = store.session();
        if (currentSession.isBlank() && cred != null) {
            currentSession = cred.session();
        }
        if (closed.get() || manualDisconnect || cred == null || currentSession.isBlank()) {
            return null;
        }
        JsonObject obj = new JsonObject();
        obj.addProperty("session", currentSession);
        obj.addProperty("id", commandId);
        obj.addProperty("type", type);
        return obj;
    }

    private CompletableFuture<CommandOutcome> submitCommandWithSafeRetry(
            String commandId,
            String rawJson,
            Duration timeout,
            int remainingRetries
    ) {
        CredentialFile cred = activeCredential;
        if (cred == null) {
            return CompletableFuture.completedFuture(new CommandOutcome(
                    commandId, false, false, null, null, "not_connected", null,
                    ErrorLocalizer.localizeCredentialMissing()
            ));
        }
        HttpRequest req = HttpRequest.newBuilder(URI.create(cred.httpBaseUrl() + "/v1/commands"))
                .timeout(timeout)
                .header("Authorization", "Bearer " + cred.token())
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(rawJson, StandardCharsets.UTF_8))
                .build();

        return httpClient.sendAsync(req, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8))
                .handle((resp, err) -> {
                    if (err != null) {
                        return new RetryableResult(null, err);
                    }
                    return new RetryableResult(parseCommandResponse(commandId, resp, cred), null);
                })
                .thenCompose(result -> {
                    if (result.error != null) {
                        if (remainingRetries > 0 && cred.equals(activeCredential) && !closed.get()
                                && !manualDisconnect && isRetryableTimeout(result.error)) {
                            return submitCommandWithSafeRetry(commandId, rawJson, timeout, remainingRetries - 1);
                        }
                        String msg = ErrorLocalizer.localizeTransportFailure(
                                SecretRedactor.redact(String.valueOf(result.error.getMessage()), cred.token())
                        );
                        return CompletableFuture.completedFuture(new CommandOutcome(
                                commandId, false, false, null, null, "transport_error", null, msg
                        ));
                    }
                    return CompletableFuture.completedFuture(result.outcome);
                });
    }

    private static boolean isRetryableTimeout(Throwable err) {
        Throwable cur = err;
        while (cur != null) {
            if (cur instanceof java.net.http.HttpTimeoutException || cur instanceof java.util.concurrent.TimeoutException) {
                return true;
            }
            cur = cur.getCause();
        }
        return false;
    }

    private CommandOutcome parseCommandResponse(
            String commandId,
            HttpResponse<String> resp,
            CredentialFile cred
    ) {
        int status = resp.statusCode();
        String body = resp.body() == null ? "" : resp.body();
        if (!isJsonContentType(resp)) {
            String msg = ErrorLocalizer.localizeApiError(status, null);
            return new CommandOutcome(commandId, false, false, null, null, "http_" + status, null, msg);
        }
        try {
            JsonObject obj = ClientJsonParser.parseObject(body);
            if (status == 200 || status == 202) {
                boolean accepted = ClientJsonParser.boolOrFalse(obj, "accepted");
                boolean duplicate = ClientJsonParser.boolOrFalse(obj, "duplicate");
                Boolean confirmed = ClientJsonParser.nullableBoolean(obj, "confirmed");
                PublicConfig cfg = obj.has("config") ? ClientJsonParser.parsePublicConfig(obj.get("config")) : null;
                return new CommandOutcome(commandId, accepted, duplicate, confirmed, cfg, null, null, null);
            }
            String errCode = ClientJsonParser.nullableStr(obj, "error");
            String updatedSession = ClientJsonParser.nullableStr(obj, "session");
            if ("session_changed".equals(errCode)) {
                scheduleImmediateReconnect(null, -1L);
            } else if ("unauthorized".equals(errCode)) {
                uiExecutor.execute(() -> store.setWsStatus(
                        WsStatus.ERROR, ErrorLocalizer.localizeApiError(401, "unauthorized")
                ));
            }
            return new CommandOutcome(
                    commandId, false, false, null, null, errCode, updatedSession,
                    ErrorLocalizer.localizeApiError(status, errCode)
            );
        } catch (JsonSyntaxException | IllegalArgumentException exc) {
            return new CommandOutcome(
                    commandId, false, false, null, null, "invalid_response", null,
                    ErrorLocalizer.localizeApiError(status, null)
            );
        }
    }

    private static HttpRequest authorizedGet(CredentialFile cred, String path) {
        return HttpRequest.newBuilder(URI.create(cred.httpBaseUrl() + path))
                .timeout(REQUEST_TIMEOUT)
                .header("Authorization", "Bearer " + cred.token())
                .GET()
                .build();
    }

    private static void ensureOkJson(HttpResponse<String> resp, CredentialFile cred) {
        if (resp.statusCode() != 200) {
            String errCode = null;
            if (isJsonContentType(resp)) {
                try {
                    errCode = ClientJsonParser.nullableStr(ClientJsonParser.parseObject(resp.body()), "error");
                } catch (Exception ignored) {
                }
            }
            throw new IllegalStateException(SecretRedactor.redact(
                    ErrorLocalizer.localizeApiError(resp.statusCode(), errCode), cred.token()
            ));
        }
        if (!isJsonContentType(resp)) {
            throw new IllegalStateException(ErrorLocalizer.localizeApiError(resp.statusCode(), null));
        }
    }

    private static boolean isJsonContentType(HttpResponse<?> resp) {
        return resp.headers().firstValue("Content-Type")
                .map(ct -> ct.toLowerCase().contains("application/json"))
                .orElse(false);
    }

    @Override
    public void close() {
        if (closed.compareAndSet(false, true)) {
            disconnect(true);
            httpClient.shutdownNow();
            scheduler.shutdownNow();
        }
    }

    private record RetryableResult(CommandOutcome outcome, Throwable error) {}

    private final class SocketListener implements WebSocket.Listener {
        private final long generation;
        private final CredentialFile cred;
        private final StringBuilder textBuffer = new StringBuilder();

        SocketListener(long generation, CredentialFile cred) {
            this.generation = generation;
            this.cred = cred;
        }

        @Override
        public void onOpen(WebSocket webSocket) {
            synchronized (CompanionApiClient.this) {
                if (generation != connectionGeneration || closed.get() || manualDisconnect) {
                    webSocket.abort();
                    return;
                }
                activeSocket = webSocket;
                reconnectAttempt = 0;
            }
            uiExecutor.execute(() -> store.setWsStatus(WsStatus.CONNECTED, null));
            webSocket.request(1);
        }

        @Override
        public CompletionStage<?> onText(WebSocket webSocket, CharSequence data, boolean last) {
            textBuffer.append(data);
            if (last) {
                String frame = textBuffer.toString();
                textBuffer.setLength(0);
                try {
                    WsEvent event = ClientJsonParser.parseWsEvent(ClientJsonParser.parseObject(frame));
                    uiExecutor.execute(() -> {
                        if (generation == connectionGeneration && !closed.get() && !manualDisconnect) {
                            store.applyWsEvent(event);
                        }
                    });
                } catch (Exception ignored) {
                    // Ignore malformed event frames without killing the stream.
                }
            }
            webSocket.request(1);
            return null;
        }

        @Override
        public CompletionStage<?> onPing(WebSocket webSocket, ByteBuffer message) {
            webSocket.sendPong(message);
            webSocket.request(1);
            return null;
        }

        @Override
        public CompletionStage<?> onClose(WebSocket webSocket, int statusCode, String reason) {
            synchronized (CompanionApiClient.this) {
                if (generation != connectionGeneration || closed.get() || manualDisconnect) {
                    return null;
                }
                if (activeSocket == webSocket) {
                    activeSocket = null;
                }
            }
            String banner = statusCode == 1001
                    ? "后端服务已关闭或正在重启，正在尝试重新连接…"
                    : "实时事件连接已断开（" + statusCode + "），正在尝试恢复…";
            uiExecutor.execute(() -> store.setWsStatus(
                    autoReconnect ? WsStatus.RECONNECTING : WsStatus.DISCONNECTED,
                    autoReconnect ? banner : null
            ));
            scheduleReconnectBackoff();
            return null;
        }

        @Override
        public void onError(WebSocket webSocket, Throwable error) {
            handleSocketFailure(generation, cred, error);
        }
    }
}
