package com.minecompanion.client.mc.ui;

import com.minecompanion.client.core.ClientModels.AgentSnapshot;
import com.minecompanion.client.core.ClientModels.WsStatus;
import com.minecompanion.client.core.ErrorLocalizer;

/** Both editors must keep a draft until the transport and the game are ready. */
public enum ChatAvailability {
    OFFLINE("尚未连接", "连接"),
    CONNECTING("正在连接", "连接中"),
    JOINING("正在加入世界", "等待中"),
    READY("已在世界中", "发送");

    public final String status;
    public final String action;

    ChatAvailability(String status, String action) {
        this.status = status;
        this.action = action;
    }

    public static ChatAvailability of(WsStatus transport, AgentSnapshot snapshot) {
        return switch (transport) {
            case DISCONNECTED, ERROR -> OFFLINE;
            case CONNECTING, RECONNECTING -> CONNECTING;
            case CONNECTED -> snapshot.connected() ? READY : JOINING;
        };
    }

    public boolean enabled(String draft) {
        return this == OFFLINE || (this == READY && !draft.isBlank());
    }

    public String subtitle(AgentSnapshot snapshot) {
        if (this != READY) return status;
        var task = snapshot.task();
        String label = task != null && (task.isActive() || task.isPausedOrWaiting())
                ? ErrorLocalizer.activity(task) : status;
        return snapshot.simulated() ? "模拟 · " + label : label;
    }
}
