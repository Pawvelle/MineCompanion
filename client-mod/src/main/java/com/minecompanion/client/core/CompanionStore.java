package com.minecompanion.client.core;

import com.google.gson.JsonObject;
import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.ChatHistoryPage;
import com.minecompanion.client.core.ClientModels.ChatMessage;
import com.minecompanion.client.core.ClientModels.HelpRequest;
import com.minecompanion.client.core.ClientModels.InventoryViewModel;
import com.minecompanion.client.core.ClientModels.ItemEntry;
import com.minecompanion.client.core.ClientModels.MessageRole;
import com.minecompanion.client.core.ClientModels.MessageStatus;
import com.minecompanion.client.core.ClientModels.Position;
import com.minecompanion.client.core.ClientModels.PublicConfig;
import com.minecompanion.client.core.ClientModels.TaskState;
import com.minecompanion.client.core.ClientModels.WsEvent;
import com.minecompanion.client.core.ClientModels.WsStatus;
import java.time.Clock;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * Thread-safe single source of truth shared by the full chat screen, quick chat,
 * HUD overlay, profile/inventory pane, help cards, and settings screen.
 */
public final class CompanionStore {
    public interface SyncCallbacks {
        default void onSnapshotReset(String session) {}
        default void onSeqGap(String session, long lastAppliedSeq) {}
        default void onSnapshotReconcileNeeded(String reason) {}
        default void onSessionChanged(String newSession) {}
    }

    private final Clock clock;
    private final List<Runnable> listeners = new ArrayList<>();
    private final List<ChatMessage> messages = new ArrayList<>();

    private SyncCallbacks syncCallbacks = new SyncCallbacks() {};
    private WsStatus wsStatus = WsStatus.DISCONNECTED;
    private String session = "";
    private long lastAppliedWsSeq = -1L;
    private long lastSnapshotSeq = -1L;
    private long historySeq = -1L;
    private AgentSnapshot snapshot = AgentSnapshot.empty();
    private PublicConfig config = PublicConfig.defaults();
    private String companionName = "MineCompanion";
    private String connectionBanner = null;
    private String transientNotice = null;
    private long transientNoticeExpiresAtMs = 0L;
    private String activeHelpTaskId = null;
    private String activeHelpText = null;
    private ChatMessage latestHudReply = null;
    private long latestHudReplyAtMs = 0L;
    private boolean awaitingReply = false;
    private TaskState lastTerminalTask = null;

    public CompanionStore() {
        this(Clock.systemUTC());
    }

    public CompanionStore(Clock clock) {
        this.clock = Objects.requireNonNull(clock);
    }

    public synchronized void setSyncCallbacks(SyncCallbacks callbacks) {
        this.syncCallbacks = callbacks == null ? new SyncCallbacks() {} : callbacks;
    }

    public synchronized void addListener(Runnable listener) {
        if (listener != null && !listeners.contains(listener)) {
            listeners.add(listener);
        }
    }

    public synchronized void removeListener(Runnable listener) {
        listeners.remove(listener);
    }

    private void notifyListeners() {
        List<Runnable> copy = List.copyOf(listeners);
        for (Runnable listener : copy) {
            listener.run();
        }
    }

    public synchronized void setCompanionName(String companionName) {
        if (companionName != null && !companionName.isBlank()) {
            this.companionName = companionName.trim();
            notifyListeners();
        }
    }

    public synchronized String companionName() {
        return companionName;
    }

    public synchronized void setWsStatus(WsStatus status, String banner) {
        this.wsStatus = status == null ? WsStatus.DISCONNECTED : status;
        this.connectionBanner = banner;
        if (this.wsStatus == WsStatus.DISCONNECTED || this.wsStatus == WsStatus.ERROR) {
            this.awaitingReply = false;
        }
        notifyListeners();
    }

    public synchronized void clearConnectionBanner() {
        if (this.connectionBanner != null) {
            this.connectionBanner = null;
            notifyListeners();
        }
    }

    public synchronized void showTransientNotice(String text, long durationMs) {
        this.transientNotice = text;
        this.transientNoticeExpiresAtMs = clock.millis() + Math.max(1000L, durationMs);
        notifyListeners();
    }

    public synchronized void resetForNewConnection() {
        this.session = "";
        this.lastAppliedWsSeq = -1L;
        this.lastSnapshotSeq = -1L;
        this.historySeq = -1L;
        this.snapshot = AgentSnapshot.empty();
        this.messages.clear();
        this.activeHelpTaskId = null;
        this.activeHelpText = null;
        this.latestHudReply = null;
        this.awaitingReply = false;
        this.lastTerminalTask = null;
        notifyListeners();
    }

    public synchronized void beginLocalOutgoingMessage(String commandId, String playerName, String text) {
        long now = clock.millis();
        String sender = (playerName == null || playerName.isBlank()) ? "Player" : playerName;
        upsertMessage(new ChatMessage(
                commandId,
                Long.MAX_VALUE,
                MessageRole.PLAYER,
                sender,
                "client",
                text,
                MessageStatus.SENDING,
                now,
                0L,
                false,
                null,
                null
        ));
        this.awaitingReply = true;
        notifyListeners();
    }

    public synchronized void markLocalMessageAccepted(String commandId) {
        for (int i = 0; i < messages.size(); i++) {
            ChatMessage msg = messages.get(i);
            if (msg.id().equals(commandId) && msg.role() == MessageRole.PLAYER && msg.status() == MessageStatus.SENDING) {
                messages.set(i, msg.withSeqAndStatus(msg.seq(), MessageStatus.RECEIVED));
                notifyListeners();
                return;
            }
        }
    }

    public synchronized void markLocalMessageFailed(String commandId, String localizedError) {
        for (int i = 0; i < messages.size(); i++) {
            ChatMessage msg = messages.get(i);
            if (msg.id().equals(commandId) && msg.role() == MessageRole.PLAYER) {
                messages.set(i, msg.withError(localizedError));
                break;
            }
        }
        this.awaitingReply = false;
        showTransientNotice(localizedError, 6000L);
    }

    public synchronized void applyHttpSnapshot(AgentSnapshot incoming) {
        if (incoming == null) {
            return;
        }
        if (session.isEmpty()) {
            resetSessionInternal(incoming.session(), incoming.seq());
            this.snapshot = incoming;
            this.lastSnapshotSeq = incoming.seq();
            syncHelpTrackingFromTask(incoming.task());
            notifyListeners();
            return;
        }
        if (!incoming.session().equals(session)) {
            String newSession = incoming.session();
            resetSessionInternal(newSession, incoming.seq());
            this.snapshot = incoming;
            this.lastSnapshotSeq = incoming.seq();
            syncHelpTrackingFromTask(incoming.task());
            notifyListeners();
            syncCallbacks.onSessionChanged(newSession);
            return;
        }
        long floor = Math.max(lastSnapshotSeq, lastAppliedWsSeq);
        if (incoming.seq() < floor) {
            return;
        }
        this.snapshot = incoming;
        this.lastSnapshotSeq = incoming.seq();
        syncHelpTrackingFromTask(incoming.task());
        notifyListeners();
    }

    public synchronized void applyConfig(String incomingSession, PublicConfig incomingConfig) {
        if (incomingConfig == null) {
            return;
        }
        if (session.isEmpty() && incomingSession != null && !incomingSession.isEmpty()) {
            this.session = incomingSession;
        }
        if (incomingSession == null || incomingSession.isEmpty() || incomingSession.equals(this.session)) {
            this.config = incomingConfig;
            notifyListeners();
        }
    }

    /**
     * Merges {@code GET /v1/chat/history} into the conversation without overwriting
     * {@link #lastAppliedWsSeq}.
     */
    public synchronized void mergeChatHistory(ChatHistoryPage page) {
        if (page == null) {
            return;
        }
        if (session.isEmpty() && !page.session().isEmpty()) {
            this.session = page.session();
        }
        if (!page.session().isEmpty() && !page.session().equals(this.session)) {
            return;
        }
        this.historySeq = Math.max(this.historySeq, page.seq());
        long now = clock.millis();
        for (WsEvent event : page.messages()) {
            applyChatEvent(event, now, false);
        }
        sortMessages();
        notifyListeners();
    }

    /**
     * Consumes a single WebSocket event frame strictly enforcing per-session sequence ordering.
     */
    public synchronized void applyWsEvent(WsEvent event) {
        if (event == null || event.type().isEmpty()) {
            return;
        }
        if ("state.snapshot".equals(event.type())) {
            AgentSnapshot snap = ClientJsonParser.parseSnapshot(event.data());
            String snapSession = snap.session().isEmpty() ? event.session() : snap.session();
            long snapSeq = Math.max(snap.seq(), event.seq());
            resetSessionInternal(snapSession, snapSeq);
            this.snapshot = new AgentSnapshot(
                    snapSession, snapSeq, snap.lifecycle(), snap.model(), snap.auth(),
                    snap.simulated(), snap.connected(), snap.position(), snap.dimension(),
                    snap.health(), snap.food(), snap.inventory(), snap.inventorySlots(),
                    snap.hasInventorySlotsField(), snap.equipment(), snap.task()
            );
            this.lastSnapshotSeq = snapSeq;
            syncHelpTrackingFromTask(snap.task());
            notifyListeners();
            syncCallbacks.onSnapshotReset(snapSession);
            return;
        }

        if (session.isEmpty()) {
            resetSessionInternal(event.session(), event.seq());
        } else if (!event.session().isEmpty() && !event.session().equals(session)) {
            syncCallbacks.onSessionChanged(event.session());
            return;
        }

        if (event.seq() <= lastAppliedWsSeq) {
            return;
        }
        if (lastAppliedWsSeq >= 0L && event.seq() > lastAppliedWsSeq + 1L) {
            syncCallbacks.onSeqGap(session, lastAppliedWsSeq);
            return;
        }

        lastAppliedWsSeq = event.seq();
        long now = clock.millis();
        switch (event.type()) {
            case "chat.received", "chat.delta", "chat.completed" -> {
                applyChatEvent(event, now, true);
                sortMessages();
            }
            case "agent.status" -> applyAgentStatus(event.data());
            case "agent.health" -> applyAgentHealth(event.data());
            case "agent.inventory" -> applyAgentInventory(event.data());
            case "agent.equipment" -> applyAgentEquipment(event.data());
            case "task.started" -> applyTaskStarted(event.data());
            case "task.progress" -> applyTaskProgress(event.data());
            case "task.help_requested" -> applyTaskHelpRequested(event.data());
            case "task.paused" -> applyTaskPaused(event.data());
            case "task.completed", "task.failed", "task.cancelled" -> applyTaskTerminal(event.type(), event.data());
            case "task.stopped" -> applyTaskStopped(event.data());
            case "task.resume_rejected" -> applyTaskResumeRejected();
            case "config.updated" -> this.config = ClientJsonParser.parsePublicConfig(event.data());
            default -> {
                // Unknown forward-compatible event: cursor already advanced.
            }
        }
        notifyListeners();
    }

    private void resetSessionInternal(String newSession, long newSeq) {
        boolean sessionChanged = !this.session.equals(newSession);
        this.session = newSession == null ? "" : newSession;
        this.lastAppliedWsSeq = newSeq;
        if (sessionChanged) {
            this.messages.clear();
            this.latestHudReply = null;
            this.lastTerminalTask = null;
            this.activeHelpTaskId = null;
            this.activeHelpText = null;
            this.awaitingReply = false;
        }
    }

    private void applyChatEvent(WsEvent event, long now, boolean live) {
        JsonObject data = event.data();
        String id = ClientJsonParser.strOrEmpty(data, "id");
        if (id.isEmpty()) {
            return;
        }
        switch (event.type()) {
            case "chat.received" -> {
                String from = ClientJsonParser.strOrDefault(data, "from", "Player");
                String origin = ClientJsonParser.strOrDefault(data, "origin", "client");
                String text = ClientJsonParser.strOrEmpty(data, "text");
                int existingIdx = findMessageIndex(id, MessageRole.PLAYER);
                if (existingIdx >= 0) {
                    ChatMessage existing = messages.get(existingIdx);
                    messages.set(existingIdx, new ChatMessage(
                            id, event.seq(), MessageRole.PLAYER, from, origin, text,
                            MessageStatus.RECEIVED, existing.createdAtMs(), existing.completedAtMs(),
                            false, null, null
                    ));
                } else {
                    messages.add(new ChatMessage(
                            id, event.seq(), MessageRole.PLAYER, from, origin, text,
                            MessageStatus.RECEIVED, now, 0L, false, null, null
                    ));
                }
            }
            case "chat.delta" -> {
                String text = ClientJsonParser.nullableStr(data, "text");
                if (text == null || text.isEmpty()) {
                    return;
                }
                int existingIdx = findMessageIndex(id, MessageRole.COMPANION);
                if (existingIdx >= 0) {
                    ChatMessage existing = messages.get(existingIdx);
                    if (existing.status() != MessageStatus.COMPLETED) {
                        messages.set(existingIdx, existing.withTextAndStatus(
                                text, MessageStatus.STREAMING, event.seq(), existing.completedAtMs()
                        ));
                    }
                } else {
                    boolean proactive = findMessageIndex(id, MessageRole.PLAYER) < 0;
                    messages.add(new ChatMessage(
                            id, event.seq(), MessageRole.COMPANION, companionName, "agent", text,
                            MessageStatus.STREAMING, now, 0L, proactive, matchHelpTaskId(text), null
                    ));
                }
            }
            case "chat.completed" -> {
                String statusStr = ClientJsonParser.strOrDefault(data, "status", "completed");
                String text = ClientJsonParser.nullableStr(data, "text");
                MessageStatus finalStatus = "interrupted".equals(statusStr)
                        ? MessageStatus.INTERRUPTED : MessageStatus.COMPLETED;
                int existingIdx = findMessageIndex(id, MessageRole.COMPANION);
                if (text == null || text.isEmpty()) {
                    if (existingIdx >= 0) {
                        ChatMessage existing = messages.get(existingIdx);
                        if (existing.text() == null || existing.text().isEmpty()) {
                            messages.remove(existingIdx);
                        } else {
                            messages.set(existingIdx, existing.withSeqAndStatus(event.seq(), finalStatus));
                        }
                    }
                    this.awaitingReply = false;
                    return;
                }
                ChatMessage finalized;
                if (existingIdx >= 0) {
                    ChatMessage existing = messages.get(existingIdx);
                    long revealStart = existing.createdAtMs();
                    finalized = new ChatMessage(
                            id, Math.max(existing.seq(), event.seq()), MessageRole.COMPANION,
                            companionName, existing.origin(), text, finalStatus,
                            revealStart, now, existing.proactive(), matchHelpTaskId(text), null
                    );
                    messages.set(existingIdx, finalized);
                } else {
                    boolean proactive = findMessageIndex(id, MessageRole.PLAYER) < 0;
                    finalized = new ChatMessage(
                            id, event.seq(), MessageRole.COMPANION, companionName, "agent", text,
                            finalStatus, now, now, proactive, matchHelpTaskId(text), null
                    );
                    messages.add(finalized);
                }
                this.awaitingReply = false;
                if (live && finalStatus == MessageStatus.COMPLETED) {
                    this.latestHudReply = finalized;
                    this.latestHudReplyAtMs = now;
                }
            }
            default -> {
            }
        }
    }

    private String matchHelpTaskId(String text) {
        if (activeHelpTaskId == null || activeHelpText == null || text == null) {
            return null;
        }
        return normalizeText(text).equals(normalizeText(activeHelpText)) ? activeHelpTaskId : null;
    }

    private static String normalizeText(String s) {
        return s.trim().replaceAll("\\s+", " ");
    }

    private int findMessageIndex(String id, MessageRole role) {
        for (int i = 0; i < messages.size(); i++) {
            ChatMessage m = messages.get(i);
            if (m.id().equals(id) && m.role() == role) {
                return i;
            }
        }
        return -1;
    }

    private void upsertMessage(ChatMessage msg) {
        int idx = findMessageIndex(msg.id(), msg.role());
        if (idx >= 0) {
            messages.set(idx, msg);
        } else {
            messages.add(msg);
        }
    }

    private void sortMessages() {
        messages.sort(Comparator.comparingLong(ChatMessage::seq).thenComparingLong(ChatMessage::createdAtMs));
        while (messages.size() > 400) {
            messages.removeFirst();
        }
    }

    private void applyAgentStatus(JsonObject data) {
        String lifecycle = ClientJsonParser.strOrDefault(data, "lifecycle", snapshot.lifecycle());
        String model = ClientJsonParser.strOrDefault(data, "model", snapshot.model());
        String auth = ClientJsonParser.strOrDefault(data, "auth", snapshot.auth());
        Boolean connObj = ClientJsonParser.nullableBoolean(data, "connected");
        boolean connected = connObj != null ? connObj : snapshot.connected();
        Position pos = data.has("position") ? ClientJsonParser.parsePosition(data.get("position")) : snapshot.position();
        String dim = data.has("dimension") ? ClientJsonParser.nullableStr(data, "dimension") : snapshot.dimension();
        this.snapshot = new AgentSnapshot(
                session, lastAppliedWsSeq, lifecycle, model, auth, snapshot.simulated(), connected,
                pos, dim, snapshot.health(), snapshot.food(),
                snapshot.inventory(), snapshot.inventorySlots(), snapshot.hasInventorySlotsField(),
                snapshot.equipment(), snapshot.task()
        );
    }

    private void applyAgentHealth(JsonObject data) {
        Double health = data.has("health") ? ClientJsonParser.nullableDouble(data, "health") : snapshot.health();
        Double food = data.has("food") ? ClientJsonParser.nullableDouble(data, "food") : snapshot.food();
        this.snapshot = new AgentSnapshot(
                session, lastAppliedWsSeq, snapshot.lifecycle(), snapshot.model(), snapshot.auth(),
                snapshot.simulated(), snapshot.connected(), snapshot.position(), snapshot.dimension(),
                health, food, snapshot.inventory(), snapshot.inventorySlots(),
                snapshot.hasInventorySlotsField(), snapshot.equipment(), snapshot.task()
        );
    }

    private void applyAgentInventory(JsonObject data) {
        List<ItemEntry> inv = data.has("inventory")
                ? ClientJsonParser.parseItemList(data.get("inventory"), false)
                : snapshot.inventory();
        boolean hasSlots = snapshot.hasInventorySlotsField()
                || (data.has("inventory_slots") && !data.get("inventory_slots").isJsonNull());
        List<ItemEntry> slots = (data.has("inventory_slots") && !data.get("inventory_slots").isJsonNull())
                ? ClientJsonParser.parseItemList(data.get("inventory_slots"), true)
                : snapshot.inventorySlots();
        this.snapshot = new AgentSnapshot(
                session, lastAppliedWsSeq, snapshot.lifecycle(), snapshot.model(), snapshot.auth(),
                snapshot.simulated(), snapshot.connected(), snapshot.position(), snapshot.dimension(),
                snapshot.health(), snapshot.food(), inv, slots, hasSlots,
                snapshot.equipment(), snapshot.task()
        );
    }

    private void applyAgentEquipment(JsonObject data) {
        Map<String, ItemEntry> equipment = ClientJsonParser.parseEquipment(data.get("equipment"));
        this.snapshot = new AgentSnapshot(
                session, lastAppliedWsSeq, snapshot.lifecycle(), snapshot.model(), snapshot.auth(),
                snapshot.simulated(), snapshot.connected(), snapshot.position(), snapshot.dimension(),
                snapshot.health(), snapshot.food(), snapshot.inventory(), snapshot.inventorySlots(),
                snapshot.hasInventorySlotsField(), equipment, snapshot.task()
        );
    }

    private void applyTaskStarted(JsonObject data) {
        String id = ClientJsonParser.nullableStr(data, "id");
        Integer run = ClientJsonParser.nullableInt(data, "run");
        String goal = ClientJsonParser.nullableStr(data, "goal");
        TaskState task = new TaskState(id, run, "running", goal, null, "planning", 0, null, null, null, null, null, null, null);
        this.activeHelpTaskId = null;
        this.activeHelpText = null;
        this.lastTerminalTask = null;
        replaceTask(task);
    }

    private void applyTaskProgress(JsonObject data) {
        TaskState current = snapshot.task();
        String id = ClientJsonParser.strOrDefault(data, "id", current != null ? current.id() : null);
        Integer run = firstNonNull(ClientJsonParser.nullableInt(data, "run"), current != null ? current.run() : null);
        String goal = firstNonNull(ClientJsonParser.nullableStr(data, "goal"), current != null ? current.goal() : null);
        String skill = firstNonNull(ClientJsonParser.nullableStr(data, "skill"), current != null ? current.skill() : null);
        String phase = firstNonNull(ClientJsonParser.nullableStr(data, "phase"), current != null ? current.phase() : null);
        String rawStatus = ClientJsonParser.nullableStr(data, "status");
        String status;
        if ("continuous_started".equals(rawStatus)) {
            status = "running";
        } else if (rawStatus != null) {
            status = rawStatus;
        } else if ("executing".equals(phase) || "running".equals(phase)) {
            status = phase;
        } else if (current != null && current.status() != null) {
            status = current.status();
        } else {
            status = "running";
        }
        Integer steps = firstNonNull(ClientJsonParser.nullableInt(data, "steps"), current != null ? current.steps() : null);
        String text = firstNonNull(ClientJsonParser.nullableStr(data, "text"), current != null ? current.progressText() : null);
        Long modelCalls = firstNonNull(ClientJsonParser.nullableLong(data, "model_calls"), current != null ? current.modelCalls() : null);
        Long recoveries = firstNonNull(ClientJsonParser.nullableLong(data, "recoveries"), current != null ? current.recoveries() : null);
        Long promptTokens = firstNonNull(ClientJsonParser.nullableLong(data, "prompt_tokens"), current != null ? current.promptTokens() : null);
        Long completionTokens = firstNonNull(ClientJsonParser.nullableLong(data, "completion_tokens"), current != null ? current.completionTokens() : null);
        this.activeHelpTaskId = null;
        this.activeHelpText = null;
        replaceTask(new TaskState(
                id, run, status, goal, skill, phase, steps, text, null,
                modelCalls, recoveries, promptTokens, completionTokens, null
        ));
    }

    private void applyTaskHelpRequested(JsonObject data) {
        TaskState current = snapshot.task();
        String id = firstNonNull(ClientJsonParser.nullableStr(data, "id"), current != null ? current.id() : null);
        Integer run = firstNonNull(ClientJsonParser.nullableInt(data, "run"), current != null ? current.run() : null);
        String goal = firstNonNull(ClientJsonParser.nullableStr(data, "goal"), current != null ? current.goal() : null);
        HelpRequest help = ClientJsonParser.parseHelp(data.get("help"));
        String text = ClientJsonParser.nullableStr(data, "text");
        this.activeHelpTaskId = id;
        this.activeHelpText = text;
        replaceTask(new TaskState(
                id, run, "waiting_for_player", goal,
                current != null ? current.skill() : null,
                current != null ? current.phase() : null,
                current != null ? current.steps() : 0,
                text, help,
                current != null ? current.modelCalls() : null,
                current != null ? current.recoveries() : null,
                current != null ? current.promptTokens() : null,
                current != null ? current.completionTokens() : null,
                null
        ));
    }

    private void applyTaskPaused(JsonObject data) {
        TaskState current = snapshot.task();
        String id = firstNonNull(ClientJsonParser.nullableStr(data, "id"), current != null ? current.id() : null);
        Integer run = firstNonNull(ClientJsonParser.nullableInt(data, "run"), current != null ? current.run() : null);
        String status = ClientJsonParser.strOrDefault(data, "status", "paused");
        HelpRequest help = "waiting_for_player".equals(status) && current != null ? current.help() : null;
        if (!"waiting_for_player".equals(status)) {
            this.activeHelpTaskId = null;
            this.activeHelpText = null;
        }
        replaceTask(new TaskState(
                id, run, status,
                current != null ? current.goal() : null,
                current != null ? current.skill() : null,
                current != null ? current.phase() : null,
                firstNonNull(ClientJsonParser.nullableInt(data, "steps"), current != null ? current.steps() : null),
                current != null ? current.progressText() : null,
                help,
                firstNonNull(ClientJsonParser.nullableLong(data, "model_calls"), current != null ? current.modelCalls() : null),
                firstNonNull(ClientJsonParser.nullableLong(data, "recoveries"), current != null ? current.recoveries() : null),
                firstNonNull(ClientJsonParser.nullableLong(data, "prompt_tokens"), current != null ? current.promptTokens() : null),
                firstNonNull(ClientJsonParser.nullableLong(data, "completion_tokens"), current != null ? current.completionTokens() : null),
                firstNonNull(ClientJsonParser.nullableBoolean(data, "received"), current != null ? current.received() : null)
        ));
    }

    private void applyTaskTerminal(String eventType, JsonObject data) {
        TaskState current = snapshot.task();
        String fallbackStatus = switch (eventType) {
            case "task.completed" -> "completed";
            case "task.cancelled" -> "cancelled";
            default -> "failed";
        };
        String status = ClientJsonParser.strOrDefault(data, "status", fallbackStatus);
        this.lastTerminalTask = new TaskState(
                firstNonNull(ClientJsonParser.nullableStr(data, "id"), current != null ? current.id() : null),
                firstNonNull(ClientJsonParser.nullableInt(data, "run"), current != null ? current.run() : null),
                status,
                current != null ? current.goal() : null,
                firstNonNull(ClientJsonParser.nullableStr(data, "skill"), current != null ? current.skill() : null),
                firstNonNull(ClientJsonParser.nullableStr(data, "phase"), current != null ? current.phase() : null),
                firstNonNull(ClientJsonParser.nullableInt(data, "steps"), current != null ? current.steps() : null),
                current != null ? current.progressText() : null,
                null,
                ClientJsonParser.nullableLong(data, "model_calls"),
                ClientJsonParser.nullableLong(data, "recoveries"),
                ClientJsonParser.nullableLong(data, "prompt_tokens"),
                ClientJsonParser.nullableLong(data, "completion_tokens"),
                ClientJsonParser.nullableBoolean(data, "received")
        );
        this.activeHelpTaskId = null;
        this.activeHelpText = null;
        replaceTask(null);
        syncCallbacks.onSnapshotReconcileNeeded(eventType);
    }

    private void applyTaskStopped(JsonObject data) {
        boolean confirmed = ClientJsonParser.boolOrFalse(data, "confirmed");
        showTransientNotice(confirmed ? "已停止当前任务。" : "已发送停止请求，正在核对任务状态。", 3500L);
        syncCallbacks.onSnapshotReconcileNeeded("task.stopped");
    }

    private void applyTaskResumeRejected() {
        showTransientNotice("当前条件尚未满足，无法恢复任务，请检查协助提示或环境安全。", 5000L);
        syncCallbacks.onSnapshotReconcileNeeded("task.resume_rejected");
    }

    private void syncHelpTrackingFromTask(TaskState task) {
        if (task != null && task.isWaitingForPlayer() && task.help() != null) {
            this.activeHelpTaskId = task.id();
            if (task.progressText() != null) {
                this.activeHelpText = task.progressText();
            }
        } else {
            this.activeHelpTaskId = null;
            this.activeHelpText = null;
        }
    }

    private void replaceTask(TaskState task) {
        this.snapshot = new AgentSnapshot(
                session, lastAppliedWsSeq, snapshot.lifecycle(), snapshot.model(), snapshot.auth(),
                snapshot.simulated(), snapshot.connected(), snapshot.position(), snapshot.dimension(),
                snapshot.health(), snapshot.food(), snapshot.inventory(), snapshot.inventorySlots(),
                snapshot.hasInventorySlotsField(), snapshot.equipment(), task
        );
    }

    private static <T> T firstNonNull(T first, T second) {
        return first != null ? first : second;
    }

    public synchronized WsStatus wsStatus() {
        return wsStatus;
    }

    public synchronized String session() {
        return session;
    }

    public synchronized long lastAppliedWsSeq() {
        return lastAppliedWsSeq;
    }

    public synchronized long lastSnapshotSeq() {
        return lastSnapshotSeq;
    }

    public synchronized long historySeq() {
        return historySeq;
    }

    public synchronized AgentSnapshot snapshot() {
        return snapshot;
    }

    public synchronized PublicConfig config() {
        return config;
    }

    public synchronized List<ChatMessage> messages() {
        return List.copyOf(messages);
    }

    public synchronized String connectionBanner() {
        return connectionBanner;
    }

    public synchronized String activeTransientNotice() {
        if (transientNotice == null) {
            return null;
        }
        if (clock.millis() > transientNoticeExpiresAtMs) {
            transientNotice = null;
            return null;
        }
        return transientNotice;
    }

    public synchronized boolean isAwaitingReply() {
        return awaitingReply;
    }

    public synchronized TaskState lastTerminalTask() {
        return lastTerminalTask;
    }

    public synchronized ChatMessage latestHudReply(long maxAgeMs) {
        if (latestHudReply == null) {
            return null;
        }
        if (maxAgeMs > 0 && clock.millis() - latestHudReplyAtMs > maxAgeMs) {
            return null;
        }
        return latestHudReply;
    }

    public synchronized void dismissHudReply() {
        this.latestHudReply = null;
    }

    /**
     * Builds the read-only inventory view model strictly from backend snapshot data.
     * Never merges equipment over inventory_slots to avoid duplicate counts.
     */
    public synchronized InventoryViewModel inventoryView() {
        if (snapshot.hasInventorySlotsField()) {
            Map<Integer, ItemEntry> bySlot = new LinkedHashMap<>();
            for (ItemEntry item : snapshot.inventorySlots()) {
                if (item.slot() != null && item.slot() >= 0 && item.slot() <= 45) {
                    bySlot.put(item.slot(), item);
                }
            }
            return new InventoryViewModel(true, Map.copyOf(bySlot), snapshot.inventory(), snapshot.equipment());
        }
        return new InventoryViewModel(false, Map.of(), snapshot.inventory(), snapshot.equipment());
    }
}
