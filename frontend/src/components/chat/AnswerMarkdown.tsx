import type { ReactNode } from 'react'

import { CitationChip } from '@/components/chat/CitationChip'
import type { Citation } from '@/lib/types'

// A deliberately small Markdown subset (paragraphs, bullets, headings, tables, **bold**)
// plus [S1]-style citation chips. The assistant's output format is controlled by our prompt,
// so a full Markdown library isn't worth the dependency.

type Props = {
  text: string
  citations: Map<string, Citation>
  onOpenCitation: (citation: Citation) => void
}

const INLINE = /(\*\*[^*]+\*\*|\[\s*S\d+(?:\s*[,;]\s*S\d+)*\s*\])/g

function renderInline(text: string, props: Props, keyPrefix: string): ReactNode[] {
  return text.split(INLINE).map((piece, i) => {
    const key = `${keyPrefix}-${i}`
    if (piece.startsWith('**') && piece.endsWith('**')) {
      return <strong key={key}>{piece.slice(2, -2)}</strong>
    }
    if (/^\[\s*S\d+/.test(piece)) {
      const labels = piece.match(/S\d+/g) ?? []
      return (
        <span key={key} className="whitespace-nowrap">
          {labels.map((label) => (
            <CitationChip
              key={label}
              label={label}
              citation={props.citations.get(label)}
              onOpen={props.onOpenCitation}
            />
          ))}
        </span>
      )
    }
    return piece
  })
}

function Table({ rows, props, k }: { rows: string[]; props: Props; k: string }) {
  const cells = rows
    .filter((row) => !/^\|\s*:?-{2,}/.test(row)) // drop |---|---| separator rows
    .map((row) =>
      row
        .replace(/^\||\|$/g, '')
        .split('|')
        .map((c) => c.trim()),
    )
  const [head, ...body] = cells
  return (
    <div className="my-3 overflow-x-auto rounded-md border">
      <table className="w-full text-sm">
        <thead className="bg-muted/60">
          <tr>
            {head?.map((cell, i) => (
              <th key={i} className="px-3 py-1.5 text-left font-medium">
                {renderInline(cell, props, `${k}-h${i}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, r) => (
            <tr key={r} className="border-t">
              {row.map((cell, c) => (
                <td key={c} className="px-3 py-1.5 align-top">
                  {renderInline(cell, props, `${k}-${r}-${c}`)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function AnswerMarkdown(props: Props) {
  // Give headings their own block so "### Money\n- bullet" renders as heading + list.
  const blocks = props.text.replace(/^(#{1,6}\s.+)$/gm, '\n$1\n').trim().split(/\n{2,}/)
  return (
    <div className="space-y-2 leading-relaxed">
      {blocks.map((block, b) => {
        const lines = block.split('\n').filter((l) => l.trim())
        const k = `b${b}`
        if (lines.length === 0) return null
        if (lines.every((l) => l.trim().startsWith('|'))) {
          return <Table key={k} rows={lines.map((l) => l.trim())} props={props} k={k} />
        }
        if (lines.every((l) => /^\s*([-*]|\d+\.)\s+/.test(l))) {
          const ordered = /^\s*\d+\./.test(lines[0])
          const List = ordered ? 'ol' : 'ul'
          return (
            <List key={k} className={`${ordered ? 'list-decimal' : 'list-disc'} space-y-1 pl-5`}>
              {lines.map((l, i) => (
                <li key={i} className={/^\s{2,}/.test(l) ? 'ml-4' : undefined}>
                  {renderInline(l.replace(/^\s*([-*]|\d+\.)\s+/, ''), props, `${k}-${i}`)}
                </li>
              ))}
            </List>
          )
        }
        const heading = /^(#{1,4})\s+(.*)$/.exec(lines[0])
        if (heading && lines.length === 1) {
          return (
            <h3 key={k} className="pt-2 font-semibold">
              {renderInline(heading[2], props, k)}
            </h3>
          )
        }
        return (
          <p key={k}>
            {lines.map((l, i) => (
              <span key={i}>
                {i > 0 && <br />}
                {renderInline(l, props, `${k}-${i}`)}
              </span>
            ))}
          </p>
        )
      })}
    </div>
  )
}
