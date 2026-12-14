import { useOutletContext } from 'react-router'

import type { Thread } from '@/lib/types'

/** A chat that has no thread on the server yet; the backend creates it on the first answer. */
export type FreshChat = { id: string; draft: string }

export type LayoutContext = {
  threads: Thread[] | null
  threadsError: string | null
  refreshThreads: () => void
  fresh: FreshChat
  newChat: (draft?: string) => void
}

export function useLayout() {
  return useOutletContext<LayoutContext>()
}
