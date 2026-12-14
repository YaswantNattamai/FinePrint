import { ShieldAlert, ShieldCheck } from 'lucide-react'

import { AnswerMarkdown } from '@/components/chat/AnswerMarkdown'
import { SourceList } from '@/components/chat/SourceList'
import type { ChatUIMessage, Citation } from '@/lib/types'

type Props = {
  message: ChatUIMessage
  /** The assistant run for this message failed (e.g. the citation check rejected it). */
  failed: boolean
  streaming: boolean
  onOpenCitation: (citation: Citation) => void
}

function textOf(message: ChatUIMessage): string {
  return message.parts.map((p) => (p.type === 'text' ? p.text : '')).join('')
}

function citationsOf(message: ChatUIMessage): Citation[] {
  for (const part of message.parts) {
    if (part.type === 'data-citations') return part.data
  }
  return []
}

export function ChatMessage({ message, failed, streaming, onOpenCitation }: Props) {
  const text = textOf(message)

  if (message.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl bg-primary px-4 py-2 whitespace-pre-wrap text-primary-foreground">
          {text}
        </div>
      </div>
    )
  }

  const citations = citationsOf(message)
  const byLabel = new Map(citations.map((c) => [c.label, c]))
  const verified = citations.length > 0 && !streaming && !failed

  return (
    <div className={`rounded-xl border bg-card p-4 ${failed ? 'border-destructive/50 opacity-80' : ''}`}>
      {text ? (
        <AnswerMarkdown text={text} citations={byLabel} onOpenCitation={onOpenCitation} />
      ) : null}
      {failed && (
        <p className="mt-3 flex items-center gap-1.5 text-xs font-medium text-destructive">
          <ShieldAlert className="size-3.5" /> Unverified: this answer did not pass the citation
          check. Do not rely on it.
        </p>
      )}
      {verified && (
        <p className="mt-3 flex items-center gap-1.5 text-xs text-muted-foreground">
          <ShieldCheck className="size-3.5" /> Every source is a quote from your own documents.
        </p>
      )}
      <SourceList citations={citations} onOpen={onOpenCitation} />
    </div>
  )
}
