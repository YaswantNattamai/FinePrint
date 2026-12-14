import { ArrowUp, Square } from 'lucide-react'
import { useState, type FormEvent, type KeyboardEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'

type Props = {
  busy: boolean
  initialText?: string
  onSend: (text: string) => void
  onStop: () => void
}

export function ChatComposer({ busy, initialText = '', onSend, onStop }: Props) {
  const [text, setText] = useState(initialText)

  function submit(event?: FormEvent) {
    event?.preventDefault()
    const question = text.trim()
    if (!question || busy) return
    onSend(question)
    setText('')
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event)
  }

  return (
    <form onSubmit={submit} className="relative">
      <Textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder="Ask about your documents… (Shift+Enter for a new line)"
        autoFocus={Boolean(initialText)}
        rows={2}
        maxLength={4000}
        className="max-h-48 min-h-14 resize-none pr-12"
      />
      {busy ? (
        <Button type="button" size="icon-sm" variant="secondary" onClick={onStop} className="absolute right-2 bottom-2" aria-label="Stop">
          <Square />
        </Button>
      ) : (
        <Button type="submit" size="icon-sm" disabled={!text.trim()} className="absolute right-2 bottom-2" aria-label="Send">
          <ArrowUp />
        </Button>
      )}
    </form>
  )
}
