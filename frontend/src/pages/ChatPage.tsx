import { AlertCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { ChatView } from '@/components/chat/ChatView'
import { useLayout } from '@/components/layout/layout-context'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { ApiError } from '@/lib/http'
import type { ChatUIMessage } from '@/lib/types'

export function ChatPage() {
  const { threadId } = useParams()
  const navigate = useNavigate()
  const { fresh, threadsError, refreshThreads } = useLayout()

  const activeId = threadId ?? fresh.id
  const isFresh = activeId === fresh.id

  const [history, setHistory] = useState<{ id: string; messages: ChatUIMessage[] } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (isFresh) return
    let cancelled = false
    api.threadMessages(activeId).then(
      (messages) => !cancelled && setHistory({ id: activeId, messages }),
      (e: unknown) => {
        if (cancelled) return
        if (e instanceof ApiError && (e.status === 404 || e.status === 403)) navigate('/chat', { replace: true })
        else setError(e instanceof ApiError ? e.message : 'Could not load this conversation.')
      },
    )
    return () => {
      cancelled = true
    }
  }, [activeId, isFresh, navigate])

  const initialMessages = isFresh ? [] : history?.id === activeId ? history.messages : null
  const shownError = error ?? threadsError

  return (
    <>
      {shownError && (
        <Alert variant="destructive" className="m-4 w-auto">
          <AlertCircle />
          <AlertDescription>{shownError}</AlertDescription>
        </Alert>
      )}
      {initialMessages === null ? (
        <div className="mx-auto w-full max-w-3xl space-y-4 p-6">
          <Skeleton className="ml-auto h-10 w-2/3" />
          <Skeleton className="h-40 w-full" />
        </div>
      ) : (
        <ChatView
          key={activeId}
          threadId={activeId}
          initialMessages={initialMessages}
          initialDraft={isFresh ? fresh.draft : ''}
          onFirstSend={() => isFresh && navigate(`/chat/${activeId}`, { replace: true })}
          onTurnFinished={refreshThreads}
        />
      )}
    </>
  )
}
