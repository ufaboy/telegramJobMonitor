export interface Env {
  MONITOR_KV: KVNamespace;
  TELEGRAM_BOT_TOKEN: string;
  TELEGRAM_WEBHOOK_SECRET: string;
  ALLOWED_CHAT_ID: string;
  INTERNAL_API_SECRET: string;
  // Optional: required only for /check command (GitHub Actions workflow_dispatch)
  GITHUB_PAT?: string;
  GITHUB_REPO?: string;
  GITHUB_WORKFLOW_ID?: string;
  GITHUB_REF?: string;
}

export interface MonitorConfig {
  channels: string[];
  keywords: string[];
  stopwords: string[];
  profile: string;
  llm_enabled: boolean;
  paused: boolean;
}

export interface LastRunStats {
  timestamp: string;
  checked_channels: number;
  new_messages: number;
  stage1_matched: number;
  llm_matched: number;
  sent: number;
  errors: string[];
}

export interface MonitorState {
  channels: Record<string, number>;
  seen_hashes: Record<string, string>;
  last_run: LastRunStats | null;
}

export interface TelegramChat {
  id: number;
  type: string;
}

export interface TelegramMessage {
  message_id: number;
  chat: TelegramChat;
  text?: string;
}

export interface TelegramUpdate {
  update_id: number;
  message?: TelegramMessage;
}
