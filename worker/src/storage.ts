import type { MonitorConfig, MonitorState } from "./types";

const CONFIG_KEY = "config";
const STATE_KEY = "state";

export const DEFAULT_CONFIG: MonitorConfig = {
  channels: [],
  keywords: [],
  stopwords: [],
  profile: "",
  llm_enabled: true,
  paused: false,
};

export const DEFAULT_STATE: MonitorState = {
  channels: {},
  seen_hashes: {},
  last_run: null,
};

export async function getConfig(kv: KVNamespace): Promise<MonitorConfig> {
  const raw = await kv.get<Partial<MonitorConfig>>(CONFIG_KEY, "json");
  if (!raw || typeof raw !== "object") {
    return {
      channels: [],
      keywords: [],
      stopwords: [],
      profile: "",
      llm_enabled: true,
      paused: false,
    };
  }
  return {
    channels: Array.isArray(raw.channels)
      ? raw.channels.filter((x): x is string => typeof x === "string")
      : [],
    keywords: Array.isArray(raw.keywords)
      ? raw.keywords.filter((x): x is string => typeof x === "string")
      : [],
    stopwords: Array.isArray(raw.stopwords)
      ? raw.stopwords.filter((x): x is string => typeof x === "string")
      : [],
    profile: typeof raw.profile === "string" ? raw.profile : "",
    llm_enabled: typeof raw.llm_enabled === "boolean" ? raw.llm_enabled : true,
    paused: typeof raw.paused === "boolean" ? raw.paused : false,
  };
}

export async function saveConfig(
  kv: KVNamespace,
  config: MonitorConfig
): Promise<void> {
  await kv.put(CONFIG_KEY, JSON.stringify(config));
}

export async function getState(kv: KVNamespace): Promise<MonitorState> {
  const raw = await kv.get<Partial<MonitorState>>(STATE_KEY, "json");
  if (!raw || typeof raw !== "object") {
    return {
      channels: {},
      seen_hashes: {},
      last_run: null,
    };
  }
  return {
    channels:
      raw.channels && typeof raw.channels === "object" && !Array.isArray(raw.channels)
        ? raw.channels
        : {},
    seen_hashes:
      raw.seen_hashes &&
      typeof raw.seen_hashes === "object" &&
      !Array.isArray(raw.seen_hashes)
        ? raw.seen_hashes
        : {},
    last_run: raw.last_run ?? null,
  };
}

export async function saveState(
  kv: KVNamespace,
  state: MonitorState
): Promise<void> {
  await kv.put(STATE_KEY, JSON.stringify(state));
}
