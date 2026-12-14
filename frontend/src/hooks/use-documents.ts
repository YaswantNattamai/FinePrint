import { useCallback, useEffect, useState } from 'react'

import { api } from '@/lib/api'
import { ApiError } from '@/lib/http'
import type { UserDocument } from '@/lib/types'

const POLL_MS = 3000

/** The user's documents; polls while any of them is still being processed. */
export function useDocuments() {
  const [documents, setDocuments] = useState<UserDocument[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setDocuments(await api.listDocuments())
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not load your documents.')
      setDocuments((current) => current ?? [])
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    api.listDocuments().then(
      (list) => !cancelled && setDocuments(list),
      () => {
        if (cancelled) return
        setError('Could not load your documents.')
        setDocuments([])
      },
    )
    return () => {
      cancelled = true
    }
  }, [])

  const processing = documents?.some((d) => d.status === 'processing') ?? false
  useEffect(() => {
    if (!processing) return
    const timer = window.setInterval(() => void refresh(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [processing, refresh])

  return { documents, error, refresh }
}
