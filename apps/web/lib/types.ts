export type DocumentStatus = "queued" | "processing" | "ready" | "failed";

export type Doc = {
  id: string;
  title: string;
  mime: string;
  status: DocumentStatus;
  error: string | null;
  page_count: number | null;
  created_at: string;
};

export type Source = {
  marker: number;
  chunk_id: string | null;
  /** Null once the document is deleted. The copied title, page and text remain. */
  document_id: string | null;
  document_title: string;
  page: number;
  quoted_text: string;
};

export type MessageStatus = "complete" | "cancelled" | "failed" | "not_found" | "streaming";

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: MessageStatus;
  latency_ms?: number | null;
  citations: Source[];
  error?: string;
};

export type Conversation = { id: string; title: string; created_at: string };

/** What the source pane shows: a document, and the passage to highlight if there is one. */
export type View = {
  documentId: string | null;
  title: string;
  mime: string | null;
  page: number;
  marker?: number;
  quote?: string;
  /** Changes on every click, so choosing the same citation twice scrolls to it again. */
  key: number;
};
