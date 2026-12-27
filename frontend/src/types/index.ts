export interface Account {
  id: number;
  account_type: "userbot" | "bot";
  label: string;
  telegram_id?: number | null;
  username?: string | null;
  phone?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Chat {
  id: number;
  account_id: number;
  tg_chat_id: number;
  title: string;
  username?: string | null;
  chat_type: string;
  status: "active" | "cooldown" | "problem";
  cooldown_until?: string | null;
  last_error?: string | null;
  updated_at: string;
  folder_ids: number[];
}

export interface ChatFolder {
  id: number;
  name: string;
  chat_ids: number[];
  created_at: string;
}

export interface PostMedia {
  id: number;
  media_type: "photo" | "video" | "document" | "animation";
  file_name: string;
  mime_type?: string | null;
  position: number;
  url: string;
}

export interface Post {
  id: number;
  title: string;
  text: string;
  parse_mode: "HTML" | "plain";
  publish_mode: "copy" | "forward";
  source_chat_id?: number | null;
  source_chat_username?: string | null;
  source_message_id?: number | null;
  can_forward: boolean;
  media: PostMedia[];
  created_at: string;
  updated_at: string;
}

export interface Campaign {
  id: number;
  name: string;
  is_active: boolean;
  interval_minutes: number;
  jitter_minutes: number;
  delay_min_sec: number;
  delay_max_sec: number;
  rotation_mode: "round_robin" | "random" | "all";
  add_promo_footer: boolean;
  last_post_index: number;
  next_run_at?: string | null;
  last_run_at?: string | null;
  post_ids: number[];
  chat_ids: number[];
  folder_ids: number[];
  created_at: string;
}

export interface SendLog {
  id: number;
  campaign_id?: number | null;
  post_id?: number | null;
  account_id?: number | null;
  chat_id?: number | null;
  chat_title: string;
  status: "sent" | "skipped_temp" | "failed_perm";
  error_message?: string | null;
  created_at: string;
}
