import { getConfig, getState, saveState } from "./storage";
import { handleCommand, sendTelegramMessage } from "./telegram";
import type { Env, MonitorState, TelegramUpdate } from "./types";

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
}

function isAuthorizedInternal(request: Request, env: Env): boolean {
  if (!env.INTERNAL_API_SECRET) return false;
  const auth = request.headers.get("Authorization") ?? "";
  return auth === `Bearer ${env.INTERNAL_API_SECRET}`;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const { pathname } = url;
    const method = request.method.toUpperCase();

    if (method === "GET" && pathname === "/health") {
      return jsonResponse({ ok: true });
    }

    if (method === "POST" && pathname === "/webhook") {
      const secretHeader = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
      );
      if (
        !env.TELEGRAM_WEBHOOK_SECRET ||
        secretHeader !== env.TELEGRAM_WEBHOOK_SECRET
      ) {
        return jsonResponse({ error: "Unauthorized" }, 401);
      }

      let update: TelegramUpdate;
      try {
        update = (await request.json()) as TelegramUpdate;
      } catch {
        return jsonResponse({ error: "Invalid JSON" }, 400);
      }

      const message = update.message;
      if (!message || typeof message.text !== "string") {
        return jsonResponse({ ok: true });
      }

      // Always return 200 for non-owners so Telegram does not retry webhook deliveries.
      if (String(message.chat.id) !== String(env.ALLOWED_CHAT_ID)) {
        return jsonResponse({ ok: true });
      }

      const reply = await handleCommand(env, message.text);
      await sendTelegramMessage(env.TELEGRAM_BOT_TOKEN, message.chat.id, reply);
      return jsonResponse({ ok: true });
    }

    if (pathname.startsWith("/api/")) {
      if (!isAuthorizedInternal(request, env)) {
        return jsonResponse({ error: "Unauthorized" }, 401);
      }

      if (method === "GET" && pathname === "/api/config") {
        const config = await getConfig(env.MONITOR_KV);
        return jsonResponse(config);
      }

      if (method === "GET" && pathname === "/api/state") {
        const state = await getState(env.MONITOR_KV);
        return jsonResponse(state);
      }

      if (method === "PUT" && pathname === "/api/state") {
        let body: MonitorState;
        try {
          body = (await request.json()) as MonitorState;
        } catch {
          return jsonResponse({ error: "Invalid JSON" }, 400);
        }

        const sanitized: MonitorState = {
          channels:
            body.channels &&
            typeof body.channels === "object" &&
            !Array.isArray(body.channels)
              ? body.channels
              : {},
          seen_hashes:
            body.seen_hashes &&
            typeof body.seen_hashes === "object" &&
            !Array.isArray(body.seen_hashes)
              ? body.seen_hashes
              : {},
          last_run: body.last_run ?? null,
        };

        await saveState(env.MONITOR_KV, sanitized);
        return jsonResponse({ ok: true });
      }

      return jsonResponse({ error: "Not found" }, 404);
    }

    return jsonResponse({ error: "Not found" }, 404);
  },
};
