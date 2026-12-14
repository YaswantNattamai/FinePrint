import { ExternalLink } from 'lucide-react'
import { useState } from 'react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { DOC_TYPE_LABELS } from '@/lib/doc-types'
import { openOriginal } from '@/lib/open-original'
import type { Citation } from '@/lib/types'

type Props = {
  citation: Citation | null
  onClose: () => void
}

// The stored chunk starts with the contextual header the pipeline prepended; show it separately.
function splitHeader(excerpt: string, title: string): [string | null, string] {
  const [first, ...rest] = excerpt.split('\n\n')
  return rest.length > 0 && first.startsWith(title) ? [first, rest.join('\n\n')] : [null, excerpt]
}

export function SourceSheet({ citation, onClose }: Props) {
  const [opening, setOpening] = useState(false)
  const [header, body] = citation ? splitHeader(citation.excerpt, citation.documentTitle) : [null, '']

  async function open() {
    if (!citation) return
    setOpening(true)
    await openOriginal(citation.documentId, citation.pageNumber)
    setOpening(false)
  }

  return (
    <Sheet open={citation !== null} onOpenChange={(isOpen) => !isOpen && onClose()}>
      <SheetContent side="right" className="w-full gap-0 sm:max-w-xl">
        {citation && (
          <>
            <SheetHeader className="border-b">
              <div className="flex flex-wrap items-center gap-2">
                <Badge>Source {citation.label.slice(1)}</Badge>
                <Badge variant="secondary">{DOC_TYPE_LABELS[citation.docType] ?? 'Document'}</Badge>
              </div>
              <SheetTitle className="pt-1">{citation.documentTitle}</SheetTitle>
              <SheetDescription>
                {citation.section ?? 'No heading'} · {citation.page}
              </SheetDescription>
              <Button variant="outline" size="sm" className="w-fit" onClick={() => void open()} disabled={opening}>
                Open original{citation.pageNumber ? ` at page ${citation.pageNumber}` : ''}
                <ExternalLink />
              </Button>
            </SheetHeader>
            <div className="flex-1 overflow-y-auto p-4">
              {header && <p className="mb-3 text-xs text-muted-foreground">{header}</p>}
              <pre className="font-sans text-sm leading-relaxed whitespace-pre-wrap">{body}</pre>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  )
}
