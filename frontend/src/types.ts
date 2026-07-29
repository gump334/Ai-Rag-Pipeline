export interface SourceRef {
  doc_name: string;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: SourceRef[];
}
