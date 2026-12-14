import { request } from '@/lib/http'
import type { ChatUIMessage, DocumentDetail, Thread, UserDocument } from '@/lib/types'

const UPLOAD_TIMEOUT_MS = 120_000

function uploadForm(file: File, title?: string): FormData {
  const form = new FormData()
  form.append('file', file)
  if (title) form.append('title', title)
  return form
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  delete: <T>(path: string) => request<T>('DELETE', path),

  me: () => request<{ id: string; email: string }>('GET', '/me'),
  deleteAccount: () => request<void>('DELETE', '/me'),

  listThreads: () => request<Thread[]>('GET', '/threads'),
  threadMessages: (id: string) => request<ChatUIMessage[]>('GET', `/threads/${id}/messages`),
  renameThread: (id: string, title: string) => request<Thread>('PATCH', `/threads/${id}`, { title }),
  deleteThread: (id: string) => request<void>('DELETE', `/threads/${id}`),

  listDocuments: () => request<UserDocument[]>('GET', '/documents'),
  getDocument: (id: string) => request<DocumentDetail>('GET', `/documents/${id}`),
  uploadDocument: (file: File, title?: string) =>
    request<UserDocument>('POST', '/documents', uploadForm(file, title), UPLOAD_TIMEOUT_MS),
  retryDocument: (id: string) => request<UserDocument>('POST', `/documents/${id}/retry`),
  deleteDocument: (id: string) => request<void>('DELETE', `/documents/${id}`),
  documentFileUrl: (id: string) => request<{ url: string }>('GET', `/documents/${id}/file`),
}
