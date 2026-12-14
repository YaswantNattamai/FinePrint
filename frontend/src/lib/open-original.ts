import { api } from '@/lib/api'

/** Opens the original uploaded file (short-lived signed URL), at a page when known. */
export async function openOriginal(documentId: string, page: number | null): Promise<void> {
  // Open the tab synchronously (inside the click) so popup blockers allow it.
  const tab = window.open('about:blank', '_blank')
  try {
    const { url } = await api.documentFileUrl(documentId)
    const target = page ? `${url}#page=${page}` : url
    if (tab) tab.location.href = target
    else window.location.href = target
  } catch {
    tab?.close()
  }
}
