import { Loader2, Search } from 'lucide-react'

import type { ToolStatus } from '@/lib/types'

export function StatusLine({ status }: { status: ToolStatus | null }) {
  let text = 'Thinking…'
  if (status?.kind === 'search') text = `Searching your documents: “${status.query}”`
  else if (status?.kind === 'read') text = `Reading around source ${status.label.slice(1)}…`
  const Icon = status?.kind === 'search' ? Search : Loader2
  return (
    <div className="flex items-center gap-2 text-sm text-muted-foreground">
      <Icon className={`size-4 shrink-0 ${status?.kind === 'search' ? '' : 'animate-spin'}`} />
      <span className="truncate">{text}</span>
    </div>
  )
}
