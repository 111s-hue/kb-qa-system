export interface User {
  id: number;
  username: string;
  role: "admin" | "member";
  is_active: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface DocumentItem {
  id: number;
  title: string;
  filename: string;
  file_type: string;
  file_size: number;
  tags: string[];
  category?: string;
  status: "pending" | "parsing" | "published" | "failed";
  error_message?: string;
  chunk_count: number;
  revision: number;
  created_at: string;
}

export interface Citation {
  source_id: string;
  chunk_id: number;
  document_id: number;
  document_title: string;
  heading_path?: string;
  page_number?: number;
  start_line?: number;
  snippet: string;
  score: number;
}

export interface MessageItem {
  id: number;
  role: "user" | "assistant";
  content: string;
  status: string;
  citations?: Citation[];
  is_rejected: boolean;
  latency_ms?: number;
  feedback_rating?: "helpful" | "wrong";
  feedback_comment?: string | null;
  created_at: string;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface FeedbackAdminItem {
  id: number;
  message_id: number;
  conversation_id: number;
  conversation_title: string;
  user_id: number;
  username: string;
  rating: "helpful" | "wrong";
  comment?: string | null;
  question: string;
  answer: string;
  created_at: string;
  updated_at: string;
}

export interface FeedbackSummary {
  total: number;
  helpful: number;
  wrong: number;
  helpful_rate: number;
}

export interface ChunkContext {
  id: number;
  document_id: number;
  document_title: string;
  content: string;
  heading_path?: string;
  page_number?: number;
  start_line?: number;
  end_line?: number;
  previous_content?: string;
  next_content?: string;
}
