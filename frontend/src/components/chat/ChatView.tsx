import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport } from 'ai'
import { AlertCircle } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'

import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatMessage } from '@/components/chat/ChatMessage'
import { EmptyState } from '@/components/chat/EmptyState'
import { SourceSheet } from '@/components/chat/SourceSheet'
import { StatusLine } from '@/components/chat/StatusLine'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { env } from '@/lib/env'
import { getAccessToken } from '@/lib/supabase'
import { useDocuments } from '@/hooks/use-documents'
import type { ChatUIMessage, Citation, ToolStatus } from '@/lib/types'

type Props = {
  threadId: string
  initialMessages: ChatUIMessage[]
  initialDraft?: string
  onFirstSend: () => void
  onTurnFinished: () => void
}

export function ChatView({
  threadId,
  initialMessages,
  initialDraft,
  onFirstSend,
  onTurnFinished,
}: Props) {
  const { documents } = useDocuments()
  const [toolStatus, setToolStatus] = useState<ToolStatus | null>(null)
  const [openCitation, setOpenCitation] = useState<Citation | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  // The browser streams straight to FastAPI with the user's Supabase token.
  const transport = useMemo(
    () =>
      new DefaultChatTransport<ChatUIMessage>({
        api: `${env.apiBaseUrl}/chat/stream`,
        headers: async (): Promise<Record<string, string>> => {
          const token = await getAccessToken()
          return token ? { Authorization: `Bearer ${token}` } : {}
        },
        // History lives in the database; only the new question needs to travel.
        prepareSendMessagesRequest: ({ id, messages, headers }) => ({
          headers,
          body: { id, messages: messages.slice(-1) },
        }),
      }),
    [],
  )

  const { messages, sendMessage, status, error, stop } = useChat<ChatUIMessage>({
    id: threadId,
    messages: initialMessages,
    transport,
    onData: (part) => {
      if (part.type === 'data-status') setToolStatus(part.data)
    },
    onFinish: () => {
      setToolStatus(null)
      onTurnFinished()
    },
    onError: () => setToolStatus(null),
  })

  const busy = status === 'submitted' || status === 'streaming'
  const last = messages.at(-1)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, status])

  function send(text: string) {
    if (messages.length === 0) onFirstSend()
    setToolStatus(null)
    void sendMessage({ text })
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-6">
          {messages.length === 0 && <EmptyState documents={documents} onPick={send} />}
          {messages.map((message) => (
            <ChatMessage
              key={message.id}
              message={message}
              streaming={busy && message.id === last?.id}
              failed={status === 'error' && message.role === 'assistant' && message.id === last?.id}
              onOpenCitation={setOpenCitation}
            />
          ))}
          {busy && last?.role !== 'assistant' && <StatusLine status={toolStatus} />}
          {busy && last?.role === 'assistant' && toolStatus && <StatusLine status={toolStatus} />}
          {error && (
            <Alert variant="destructive">
              <AlertCircle />
              <AlertTitle>Something went wrong</AlertTitle>
              <AlertDescription>{friendlyError(error)}</AlertDescription>
            </Alert>
          )}
          <div ref={bottomRef} />
        </div>
      </div>
      <div className="border-t bg-background">
        <div className="mx-auto max-w-3xl px-4 py-3">
          <ChatComposer
            busy={busy}
            initialText={initialDraft}
            onSend={send}
            onStop={() => void stop()}
          />
          <p className="mt-2 text-center text-xs text-muted-foreground">
            Fine Print explains what your documents say. It isn’t legal advice.
          </p>
        </div>
      </div>
      <SourceSheet citation={openCitation} onClose={() => setOpenCitation(null)} />
    </div>
  )
}

function friendlyError(error: Error): string {
  const message = error.message || 'Unknown error'
  if (/failed to fetch|networkerror|load failed/i.test(message)) {
    return 'Cannot reach the server. Check your connection and that the backend is running.'
  }
  // HTTP errors arrive as the raw FastAPI body, e.g. {"detail":"Invalid or expired session"}.
  try {
    const parsed: unknown = JSON.parse(message)
    if (parsed && typeof parsed === 'object' && 'detail' in parsed) {
      return String((parsed as { detail: unknown }).detail)
    }
  } catch {
    // not JSON: a stream error message, already human readable
  }
  return message
}
