export type User = {
  id: string;
  username: string;
  display_name: string | null;
  avatar_url: string | null;
};

export type Source = {
  title: string;
  url: string;
  snippet: string;
  published_date?: string | null;
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  created_at: string;
};

export type Conversation = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type Page<T> = {
  items: T[];
  limit: number;
  offset: number;
  total: number;
};

export type ChatResponse = {
  user_message: Message;
  assistant_message: Message;
  search_warning: string | null;
};

export type ModelProvider = "openrouter" | "groq";

export type ProviderOption = {
  id: ModelProvider;
  name: string;
  model: string;
  available: boolean;
};
