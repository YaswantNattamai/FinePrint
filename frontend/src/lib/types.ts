import type { UIMessage } from 'ai'

export type Thread = {
  id: string
  title: string
  createdAt: string
  updatedAt: string
}

export type DocType =
  | 'lease'
  | 'insurance'
  | 'employment'
  | 'subscription'
  | 'loan'
  | 'warranty'
  | 'terms_of_service'
  | 'medical'
  | 'other'

export type DocumentStatus = 'processing' | 'ready' | 'failed'

export type UserDocument = {
  id: string
  title: string
  docType: DocType
  filename: string
  mimeType: string
  sizeBytes: number
  status: DocumentStatus
  error: string | null
  pageCount: number | null
  createdAt: string
  processedAt: string | null
}

export type Citation = {
  label: string
  chunkId: string
  documentId: string
  documentTitle: string
  docType: DocType
  section: string | null
  page: string
  pageNumber: number | null
  excerpt: string
}

export type KeyTermsSummary = {
  text: string
  citations: Citation[]
}

export type DocumentDetail = UserDocument & { summary: KeyTermsSummary | null }

export type ToolStatus = { kind: 'search'; query: string } | { kind: 'read'; label: string }

// Custom data parts streamed by the backend: `data-citations` (kept) and `data-status` (transient).
export type ChatDataParts = {
  citations: Citation[]
  status: ToolStatus
}

export type ChatUIMessage = UIMessage<never, ChatDataParts>
