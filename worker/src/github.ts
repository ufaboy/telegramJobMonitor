import type { Env } from "./types";

export interface DispatchResult {
  ok: boolean;
  message: string;
}

export async function triggerMonitorWorkflow(env: Env): Promise<DispatchResult> {
  const pat = env.GITHUB_PAT?.trim();
  const repo = env.GITHUB_REPO?.trim();
  const workflowId = env.GITHUB_WORKFLOW_ID?.trim() || "monitor.yml";
  const ref = env.GITHUB_REF?.trim() || "main";

  if (!pat || !repo) {
    const missing: string[] = [];
    if (!pat) missing.push("GITHUB_PAT");
    if (!repo) missing.push("GITHUB_REPO");
    return {
      ok: false,
      message:
        `Команда /check не настроена. Добавь секреты Worker: ${missing.join(", ")} ` +
        `(при необходимости также GITHUB_WORKFLOW_ID и GITHUB_REF).`,
    };
  }

  const url = `https://api.github.com/repos/${repo}/actions/workflows/${encodeURIComponent(workflowId)}/dispatches`;

  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${pat}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "telegram-job-monitor",
        "Content-Type": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref }),
    });

    if (response.status === 204 || response.ok) {
      return {
        ok: true,
        message: `Запуск проверки отправлен в GitHub Actions (${repo}, ветка ${ref}, workflow ${workflowId}).`,
      };
    }

    const errorBody = await response.text();
    const shortError = errorBody.slice(0, 300);
    return {
      ok: false,
      message: `Не удалось запустить workflow (HTTP ${response.status}): ${shortError}`,
    };
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    return {
      ok: false,
      message: `Ошибка сети при обращении к GitHub API: ${detail}`,
    };
  }
}
