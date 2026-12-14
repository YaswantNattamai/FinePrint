import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { Citation } from '@/lib/types'

type Props = {
  label: string
  citation: Citation | undefined
  onOpen: (citation: Citation) => void
}

const chip =
  'mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded px-1 align-text-top text-[11px] font-semibold tabular-nums'

export function CitationChip({ label, citation, onOpen }: Props) {
  const number = label.slice(1)
  if (!citation) {
    // While streaming, citations arrive only after the answer passes the grounding check.
    return <span className={`${chip} bg-muted text-muted-foreground`}>{number}</span>
  }
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <button
            type="button"
            onClick={() => onOpen(citation)}
            className={`${chip} cursor-pointer bg-primary/10 text-primary hover:bg-primary hover:text-primary-foreground`}
            aria-label={`Open source ${number}`}
          />
        }
      >
        {number}
      </TooltipTrigger>
      <TooltipContent>
        {citation.documentTitle} · {citation.page}
      </TooltipContent>
    </Tooltip>
  )
}
