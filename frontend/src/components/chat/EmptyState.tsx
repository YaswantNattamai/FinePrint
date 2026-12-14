import { FileSearch, Loader2, Upload } from 'lucide-react'
import { Link } from 'react-router'

import { buttonVariants } from '@/components/ui/button'
import { suggestedQuestions } from '@/lib/doc-types'
import type { UserDocument } from '@/lib/types'

type Props = {
  documents: UserDocument[] | null
  onPick: (question: string) => void
}

export function EmptyState({ documents, onPick }: Props) {
  const ready = documents?.filter((d) => d.status === 'ready') ?? []
  const processing = documents?.some((d) => d.status === 'processing') ?? false

  if (documents !== null && ready.length === 0) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-center gap-4 py-16 text-center">
        <div className="flex size-12 items-center justify-center rounded-full bg-primary/10 text-primary">
          {processing ? <Loader2 className="size-6 animate-spin" /> : <Upload className="size-6" />}
        </div>
        <div>
          <h2 className="text-xl font-semibold">
            {processing ? 'Reading your document…' : 'Start by adding a document'}
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {processing
              ? 'This usually takes under a minute. You can ask questions once it’s ready.'
              : 'Upload a lease, insurance policy, contract or terms of service — a PDF or a photo of the pages.'}
          </p>
        </div>
        {!processing && (
          <Link to="/documents" className={buttonVariants()}>
            <Upload /> Upload a document
          </Link>
        )}
      </div>
    )
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col items-center gap-6 py-12 text-center">
      <div className="flex size-12 items-center justify-center rounded-full bg-primary/10 text-primary">
        <FileSearch className="size-6" />
      </div>
      <div>
        <h2 className="text-xl font-semibold">What do you want to know?</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Answers come only from your {ready.length === 1 ? 'document' : `${ready.length} documents`},
          and every point links to the exact clause.
        </p>
      </div>
      <div className="grid w-full gap-2 sm:grid-cols-2">
        {suggestedQuestions(ready.map((d) => d.docType)).map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => onPick(q)}
            className="rounded-lg border p-3 text-left text-sm transition-colors hover:bg-muted"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
