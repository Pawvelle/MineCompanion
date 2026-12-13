package com.minecompanion.client.core;

import com.minecompanion.client.core.ClientModels.HelpRequest;
import com.minecompanion.client.core.ClientModels.TaskState;
import java.util.List;

/**
 * Pure-Java presentation logic for player collaboration cards ({@code task.help_requested}).
 */
public final class HelpCardLogic {
    private HelpCardLogic() {}

    public record HelpCardModel(
            String taskId,
            String kind,
            String title,
            String subtitle,
            String goal,
            List<String> itemOptions,
            int count,
            boolean showFollowMeAction,
            String followMeText
    ) {}

    public static HelpCardModel fromTask(TaskState task) {
        if (task == null || !task.isWaitingForPlayer() || task.help() == null) {
            return null;
        }
        HelpRequest help = task.help();
        String kind = help.kind();
        String title = ErrorLocalizer.localizeHelpKind(kind);
        String target = help.target();
        String subtitle = switch (kind) {
            case "tool" -> target != null && !target.isBlank()
                    ? "目标 " + target + " 需要工具（" + help.count() + " 把）"
                    : "请给予可用工具（" + help.count() + " 把）";
            case "materials" -> target != null && !target.isBlank()
                    ? "合成或推进 " + target + " 缺少材料（需要 " + help.count() + " 个）"
                    : "缺少所需材料（" + help.count() + " 个）";
            case "mine" -> "请点击「跟我去」带路前往矿点，或发送 32 格内坐标";
            case "route" -> "当前路线受阻，可点击「跟我去」引导通过";
            case "safety" -> "周边存在危险，处理安全后可继续或带路离开";
            default -> "伙伴正在等待你的协助";
        };
        boolean showFollowMe = switch (kind) {
            case "mine", "route", "player", "safety" -> true;
            default -> false;
        };
        return new HelpCardModel(
                task.id(),
                kind,
                title,
                subtitle,
                task.goal(),
                help.options(),
                help.count(),
                showFollowMe,
                "跟我去"
        );
    }
}
