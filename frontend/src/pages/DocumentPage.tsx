import { AlertCircle, ArrowLeft, ExternalLink, MessageSquare } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { AnswerMarkdown } from '@/components/chat/AnswerMarkdown'
import { SourceSheet } from '@/components/chat/SourceSheet'
import { useLayout } from '@/components/layout/layout-context'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { DOC_TYPE_LABELS } from '@/lib/doc-types'
import { ApiError } from '@/lib/http'
import { openOriginal } from '@/lib/open-original'
import type { Citation, DocumentDetail } from '@/lib/types'

export function DocumentPage() {
  const { documentId = '' } = useParams()
  const navigate = useNavigate()
  const { newChat } = useLayout()
  const [doc, setDoc] = useState<DocumentDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [openCitation, setOpenCitation] = useState<Citation | null>(null)

  useEffect(() => {
    let cancelled = false
    api.getDocument(documentId).then(
      (detail) => !cancelled && setDoc(detail),
      (e: unknown) => {
        if (cancelled) return
        if (e instanceof ApiError && (e.status === 404 || e.status === 403)) navigate('/documents', { replace: true })
        else setError(e instanceof ApiError ? e.message : 'Could not load this document.')
      },
    )
    return () => {
      cancelled = true
    }
  }, [documentId, navigate])

  const citations = useMemo(
    () => new Map((doc?.summary?.citations ?? []).map((c) => [c.label, c])),
    [doc],
  )

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl space-y-6 p-4 sm:p-6">
        <Link to="/documents" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="size-4" /> My documents
        </Link>

        {error && (
          <Alert variant="destructive">
            <AlertCircle />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {!doc && !error && (
          <div className="space-y-4">
            <Skeleton className="h-8 w-2/3" />
            <Skeleton className="h-64 w-full" />
          </div>
        )}

        {doc && (
          <>
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-2xl font-semibold">{doc.title}</h1>
                <Badge variant="secondary">{DOC_TYPE_LABELS[doc.docType]}</Badge>
              </div>
              <p className="text-sm text-muted-foreground">
                {doc.filename}
                {doc.pageCount ? ` · ${doc.pageCount} page${doc.pageCount === 1 ? '' : 's'}` : ''}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button onClick={() => newChat(`About “${doc.title}”: `)}>
                  <MessageSquare /> Ask about this document
                </Button>
                <Button variant="outline" onClick={() => void openOriginal(doc.id, null)}>
                  <ExternalLink /> Open original
                </Button>
              </div>
            </div>

            <section className="rounded-xl border p-4 sm:p-6">
              <h2 className="mb-1 text-lg font-semibold">Key terms</h2>
              <p className="mb-4 text-xs text-muted-foreground">
                A plain-English summary. Tap a source chip to see the exact wording.
              </p>
              {doc.summary ? (
                <AnswerMarkdown text={doc.summary.text} citations={citations} onOpenCitation={setOpenCitation} />
              ) : (
                <p className="text-sm text-muted-foreground">
                  We couldn’t produce a reliable summary for this document, but you can still ask questions about it.
                </p>
              )}
            </section>
            <p className="text-xs text-muted-foreground">
              Fine Print explains what your documents say. It isn’t legal advice.
            </p>
          </>
        )}
      </div>
      <SourceSheet citation={openCitation} onClose={() => setOpenCitation(null)} />
    </div>
  )
}
