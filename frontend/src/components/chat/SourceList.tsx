import { FileText } from 'lucide-react'

import type { Citation } from '@/lib/types'

type Props = {
  citations: Citation[]
  onOpen: (citation: Citation) => void
}

export function SourceList({ citations, onOpen }: Props) {
  if (citations.length === 0) return null
  return (
    <div className="mt-4 border-t pt-3">
      <p className="mb-2 text-xs font-medium text-muted-foreground uppercase">Where this comes from</p>
      <div className="grid gap-2 sm:grid-cols-2">
        {citations.map((c) => (
          <button
            key={c.label}
            type="button"
            onClick={() => onOpen(c)}
            className="flex items-start gap-2 rounded-md border p-2 text-left text-xs transition-colors hover:bg-muted"
          >
            <span className="flex size-5 shrink-0 items-center justify-center rounded bg-primary/10 font-semibold text-primary">
              {c.label.slice(1)}
            </span>
            <span className="min-w-0">
              <span className="flex items-center gap-1 font-medium">
                <FileText className="size-3 shrink-0" />
                <span className="truncate">{c.documentTitle}</span>
                <span className="shrink-0 text-muted-foreground">· {c.page}</span>
              </span>
              <span className="line-clamp-1 text-muted-foreground">{c.section ?? 'No heading'}</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}
