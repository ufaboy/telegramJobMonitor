import { triggerMonitorWorkflow } from "./github";
import { getConfig, getState, saveConfig } from "./storage";
import type { Env } from "./types";

const TELEGRAM_API_BASE = "https://api.telegram.org";

export async function sendTelegramMessage(
  token: string,
  chatId: string | number,
  text: string,
  parseMode?: "HTML" | "MarkdownV2"
): Promise<void> {
  const payload: Record<string, unknown> = {
    chat_id: chatId,
    text,
    disable_web_page_preview: true,
  };
  if (parseMode) {
    payload.parse_mode = parseMode;
  }

  const response = await fetch(`${TELEGRAM_API_BASE}/bot${token}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const body = await response.text();
    console.error(`Telegram sendMessage failed (${response.status}): ${body}`);
  }
}

export function normalizeChannel(raw: string): string | null {
  let value = raw.trim();
  if (!value) return null;

  value = value.replace(/^https?:\/\/(www\.)?t\.me\//i, "");
  value = value.replace(/^(www\.)?t\.me\//i, "");
  value = value.replace(/^@+/, "");
  value = value.split(/[/?#]/)[0].trim().toLowerCase();

  // Telegram public usernames: 5-32 chars, letters, digits, underscores (also allow 4+ for legacy/edge cases)
  if (!/^[a-z][a-z0-9_]{3,31}$/.test(value)) {
    return null;
  }
  return value;
}

export function parseListArg(raw: string): string[] {
  return raw
    .split(/[,\n]+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
}

function parseChannelsArg(raw: string): string[] {
  return raw
    .split(/[\s,]+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
}

function formatHelp(): string {
  return [
    "Доступные команды:",
    "",
    "Каналы:",
    "/channels — список отслеживаемых каналов",
    "/add_channel @name1 @name2 — добавить каналы",
    "/remove_channel @name — удалить канал",
    "",
    "Ключевые слова (этап 1):",
    "/keywords — список ключевых слов",
    "/add_keyword python, django, remote — добавить (через запятую или с новой строки)",
    "/remove_keyword python, django — удалить",
    "",
    "Стоп-слова:",
    "/stopwords — список стоп-слов",
    "/add_stopword junior, intern — добавить",
    "/remove_stopword junior — удалить",
    "",
    "Профиль для Gemini (этап 2):",
    "/profile — показать текущий профиль",
    "/set_profile <описание опыта и требований> — обновить профиль",
    "/llm on|off — включить/выключить проверку через Gemini",
    "",
    "Управление:",
    "/status — статус и статистика последнего запуска",
    "/check — вручную запустить проверку (GitHub Actions)",
    "/pause — поставить мониторинг на паузу",
    "/resume — возобновить мониторинг",
    "/help — показать эту справку",
  ].join("\n");
}

function addUniqueCaseInsensitive(
  current: string[],
  incoming: string[]
): { next: string[]; added: string[]; skipped: string[] } {
  const existingLower = new Set(current.map((s) => s.toLowerCase()));
  const next = [...current];
  const added: string[] = [];
  const skipped: string[] = [];

  for (const item of incoming) {
    const key = item.toLowerCase();
    if (existingLower.has(key)) {
      skipped.push(item);
    } else {
      existingLower.add(key);
      next.push(item);
      added.push(item);
    }
  }
  return { next, added, skipped };
}

function removeCaseInsensitive(
  current: string[],
  toRemove: string[]
): { next: string[]; removed: string[]; notFound: string[] } {
  const removeMap = new Map(toRemove.map((s) => [s.toLowerCase(), s]));
  const foundLower = new Set<string>();
  const next: string[] = [];

  for (const item of current) {
    const key = item.toLowerCase();
    if (removeMap.has(key)) {
      foundLower.add(key);
    } else {
      next.push(item);
    }
  }

  const removed: string[] = [];
  const notFound: string[] = [];
  for (const [key, original] of removeMap.entries()) {
    if (foundLower.has(key)) {
      removed.push(original);
    } else {
      notFound.push(original);
    }
  }

  return { next, removed, notFound };
}

export async function handleCommand(env: Env, rawText: string): Promise<string> {
  const trimmed = rawText.trim();
  if (!trimmed.startsWith("/")) {
    return "Используй команды вида /help, чтобы управлять мониторингом.";
  }

  const spaceIdx = trimmed.search(/\s/);
  const commandToken = spaceIdx === -1 ? trimmed : trimmed.slice(0, spaceIdx);
  const args = spaceIdx === -1 ? "" : trimmed.slice(spaceIdx).trim();
  // Strip @BotUsername suffix if sent in command
  const command = commandToken.split("@")[0].toLowerCase();

  switch (command) {
    case "/start":
    case "/help":
      return formatHelp();

    case "/channels": {
      const config = await getConfig(env.MONITOR_KV);
      if (config.channels.length === 0) {
        return "Список каналов пуст. Добавь канал командой:\n/add_channel @example_jobs";
      }
      return (
        `Каналы (${config.channels.length}):\n` +
        config.channels.map((ch) => `- @${ch}`).join("\n")
      );
    }

    case "/add_channel": {
      if (!args) {
        return "Укажи один или несколько каналов, например:\n/add_channel @python_jobs https://t.me/golang_jobs";
      }
      const tokens = parseChannelsArg(args);
      const valid: string[] = [];
      const invalid: string[] = [];

      for (const token of tokens) {
        const normalized = normalizeChannel(token);
        if (normalized) {
          valid.push(normalized);
        } else {
          invalid.push(token);
        }
      }

      if (valid.length === 0) {
        return `Не удалось распознать каналы: ${invalid.join(", ")}`;
      }

      const config = await getConfig(env.MONITOR_KV);
      const { next, added, skipped } = addUniqueCaseInsensitive(
        config.channels,
        valid
      );
      config.channels = next;
      await saveConfig(env.MONITOR_KV, config);

      const parts: string[] = [];
      if (added.length > 0) {
        parts.push(`Добавлены: ${added.map((c) => `@${c}`).join(", ")}`);
      }
      if (skipped.length > 0) {
        parts.push(`Уже в списке: ${skipped.map((c) => `@${c}`).join(", ")}`);
      }
      if (invalid.length > 0) {
        parts.push(`Некорректные: ${invalid.join(", ")}`);
      }
      parts.push(`Всего каналов: ${config.channels.length}`);
      return parts.join("\n");
    }

    case "/remove_channel": {
      if (!args) {
        return "Укажи канал для удаления, например:\n/remove_channel @python_jobs";
      }
      const tokens = parseChannelsArg(args);
      const normalized = tokens
        .map(normalizeChannel)
        .filter((x): x is string => x !== null);
      if (normalized.length === 0) {
        return "Не удалось распознать имя канала.";
      }

      const config = await getConfig(env.MONITOR_KV);
      const { next, removed, notFound } = removeCaseInsensitive(
        config.channels,
        normalized
      );
      config.channels = next;
      await saveConfig(env.MONITOR_KV, config);

      const parts: string[] = [];
      if (removed.length > 0) {
        parts.push(`Удалены: ${removed.map((c) => `@${c}`).join(", ")}`);
      }
      if (notFound.length > 0) {
        parts.push(`Не найдены: ${notFound.map((c) => `@${c}`).join(", ")}`);
      }
      parts.push(`Всего каналов: ${config.channels.length}`);
      return parts.join("\n");
    }

    case "/keywords": {
      const config = await getConfig(env.MONITOR_KV);
      if (config.keywords.length === 0) {
        return "Ключевые слова не заданы — на этапе 1 будут проходить все посты (кроме стоп-слов).";
      }
      return (
        `Ключевые слова (${config.keywords.length}):\n` +
        config.keywords.map((k) => `- ${k}`).join("\n")
      );
    }

    case "/add_keyword": {
      if (!args) {
        return "Укажи ключевые слова через запятую или с новой строки, например:\n/add_keyword python, fastapi, remote";
      }
      const items = parseListArg(args);
      if (items.length === 0) {
        return "Список ключевых слов пуст.";
      }
      const config = await getConfig(env.MONITOR_KV);
      const { next, added, skipped } = addUniqueCaseInsensitive(
        config.keywords,
        items
      );
      config.keywords = next;
      await saveConfig(env.MONITOR_KV, config);

      const parts: string[] = [];
      if (added.length > 0) parts.push(`Добавлены: ${added.join(", ")}`);
      if (skipped.length > 0) parts.push(`Уже были: ${skipped.join(", ")}`);
      parts.push(`Всего ключевых слов: ${config.keywords.length}`);
      return parts.join("\n");
    }

    case "/remove_keyword": {
      if (!args) {
        return "Укажи ключевые слова для удаления, например:\n/remove_keyword python, fastapi";
      }
      const items = parseListArg(args);
      const config = await getConfig(env.MONITOR_KV);
      const { next, removed, notFound } = removeCaseInsensitive(
        config.keywords,
        items
      );
      config.keywords = next;
      await saveConfig(env.MONITOR_KV, config);

      const parts: string[] = [];
      if (removed.length > 0) parts.push(`Удалены: ${removed.join(", ")}`);
      if (notFound.length > 0) parts.push(`Не найдены: ${notFound.join(", ")}`);
      parts.push(`Всего ключевых слов: ${config.keywords.length}`);
      return parts.join("\n");
    }

    case "/stopwords": {
      const config = await getConfig(env.MONITOR_KV);
      if (config.stopwords.length === 0) {
        return "Стоп-слова не заданы.";
      }
      return (
        `Стоп-слова (${config.stopwords.length}):\n` +
        config.stopwords.map((s) => `- ${s}`).join("\n")
      );
    }

    case "/add_stopword": {
      if (!args) {
        return "Укажи стоп-слова через запятую или с новой строки, например:\n/add_stopword junior, intern, стажёр";
      }
      const items = parseListArg(args);
      if (items.length === 0) {
        return "Список стоп-слов пуст.";
      }
      const config = await getConfig(env.MONITOR_KV);
      const { next, added, skipped } = addUniqueCaseInsensitive(
        config.stopwords,
        items
      );
      config.stopwords = next;
      await saveConfig(env.MONITOR_KV, config);

      const parts: string[] = [];
      if (added.length > 0) parts.push(`Добавлены: ${added.join(", ")}`);
      if (skipped.length > 0) parts.push(`Уже были: ${skipped.join(", ")}`);
      parts.push(`Всего стоп-слов: ${config.stopwords.length}`);
      return parts.join("\n");
    }

    case "/remove_stopword": {
      if (!args) {
        return "Укажи стоп-слова для удаления, например:\n/remove_stopword junior, intern";
      }
      const items = parseListArg(args);
      const config = await getConfig(env.MONITOR_KV);
      const { next, removed, notFound } = removeCaseInsensitive(
        config.stopwords,
        items
      );
      config.stopwords = next;
      await saveConfig(env.MONITOR_KV, config);

      const parts: string[] = [];
      if (removed.length > 0) parts.push(`Удалены: ${removed.join(", ")}`);
      if (notFound.length > 0) parts.push(`Не найдены: ${notFound.join(", ")}`);
      parts.push(`Всего стоп-слов: ${config.stopwords.length}`);
      return parts.join("\n");
    }

    case "/profile": {
      const config = await getConfig(env.MONITOR_KV);
      if (!config.profile) {
        return "Профиль для Gemini не задан. Установи его командой:\n/set_profile Middle+ Python backend разработчик, ищу удалёнку...";
      }
      return `Текущий профиль:\n\n${config.profile}`;
    }

    case "/set_profile": {
      if (!args) {
        return "Передай описание своего профиля после команды:\n/set_profile Senior Go/Python разработчик, удалённо, от $4000";
      }
      const config = await getConfig(env.MONITOR_KV);
      config.profile = args;
      await saveConfig(env.MONITOR_KV, config);
      return "Профиль для Gemini обновлён.";
    }

    case "/llm": {
      const mode = args.toLowerCase();
      if (mode !== "on" && mode !== "off") {
        const config = await getConfig(env.MONITOR_KV);
        return `Gemini сейчас: ${config.llm_enabled ? "включён" : "выключен"}.\nИспользование: /llm on или /llm off`;
      }
      const config = await getConfig(env.MONITOR_KV);
      config.llm_enabled = mode === "on";
      await saveConfig(env.MONITOR_KV, config);
      return `Проверка через Gemini ${config.llm_enabled ? "включена" : "выключена"}.`;
    }

    case "/pause": {
      const config = await getConfig(env.MONITOR_KV);
      config.paused = true;
      await saveConfig(env.MONITOR_KV, config);
      return "Мониторинг поставлен на паузу. Для запуска используй /resume.";
    }

    case "/resume": {
      const config = await getConfig(env.MONITOR_KV);
      config.paused = false;
      await saveConfig(env.MONITOR_KV, config);
      return "Мониторинг возобновлён.";
    }

    case "/status": {
      const [config, state] = await Promise.all([
        getConfig(env.MONITOR_KV),
        getState(env.MONITOR_KV),
      ]);
      const lines = [
        `Статус: ${config.paused ? "на паузе" : "активен"}`,
        `LLM (Gemini): ${config.llm_enabled ? "включён" : "выключен"}`,
        `Каналов: ${config.channels.length}`,
        `Ключевых слов: ${config.keywords.length}`,
        `Стоп-слов: ${config.stopwords.length}`,
        `Профиль задан: ${config.profile ? "да" : "нет"}`,
        `Хэшей в дедупликации: ${Object.keys(state.seen_hashes).length}`,
      ];

      if (state.last_run) {
        const r = state.last_run;
        lines.push(
          "",
          "Последний запуск:",
          `Время (UTC): ${r.timestamp}`,
          `Проверено каналов: ${r.checked_channels}`,
          `Новых сообщений: ${r.new_messages}`,
          `Прошли этап 1: ${r.stage1_matched}`,
          `Прошли Gemini: ${r.llm_matched}`,
          `Отправлено уведомлений: ${r.sent}`
        );
        if (r.errors.length > 0) {
          lines.push(`Ошибки (${r.errors.length}):`);
          for (const err of r.errors.slice(0, 5)) {
            lines.push(`- ${err}`);
          }
        }
      } else {
        lines.push("", "Запусков мониторинга ещё не было.");
      }

      return lines.join("\n");
    }

    case "/check": {
      const result = await triggerMonitorWorkflow(env);
      return result.message;
    }

    default:
      return `Неизвестная команда: ${command}\nОтправь /help для списка команд.`;
  }
}
