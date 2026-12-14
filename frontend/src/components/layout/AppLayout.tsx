import { Menu } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Outlet, useLocation, useMatch, useNavigate } from 'react-router'

import { AppSidebar } from '@/components/layout/AppSidebar'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { api } from '@/lib/api'
import type { Thread } from '@/lib/types'
import type { FreshChat, LayoutContext } from '@/components/layout/layout-context'

export function AppLayout() {
  const navigate = useNavigate()
  const location = useLocation()
  const activeThreadId = useMatch('/chat/:threadId')?.params.threadId
  const [threads, setThreads] = useState<Thread[] | null>(null)
  const [threadsError, setThreadsError] = useState<string | null>(null)
  const [fresh, setFresh] = useState<FreshChat>(() => ({ id: crypto.randomUUID(), draft: '' }))
  const [menuOpen, setMenuOpen] = useState(false)
  const [menuPath, setMenuPath] = useState(location.pathname)
  // Close the mobile menu whenever the user navigates (state adjusted during render, no effect).
  if (menuPath !== location.pathname) {
    setMenuPath(location.pathname)
    setMenuOpen(false)
  }

  const refreshThreads = useCallback(() => {
    api.listThreads().then(
      (list) => {
        setThreads(list)
        setThreadsError(null)
      },
      () => {
        setThreads((current) => current ?? [])
        setThreadsError('Could not load your conversations.')
      },
    )
  }, [])

  useEffect(() => {
    void api.me().catch(() => undefined) // makes sure the profile row exists
    refreshThreads()
  }, [refreshThreads])

  const newChat = useCallback(
    (draft = '') => {
      setFresh({ id: crypto.randomUUID(), draft })
      navigate('/chat')
    },
    [navigate],
  )

  async function deleteThread(id: string) {
    await api.deleteThread(id)
    if (id === activeThreadId) newChat()
    refreshThreads()
  }

  const sidebar = (
    <AppSidebar
      threads={threads}
      activeThreadId={activeThreadId}
      onNewChat={() => newChat()}
      onDeleteThread={(id) => void deleteThread(id)}
    />
  )

  return (
    <div className="flex h-svh">
      <aside className="hidden w-72 shrink-0 border-r bg-sidebar text-sidebar-foreground md:flex">
        {sidebar}
      </aside>
      <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
        <SheetContent side="left" className="w-72 bg-sidebar p-0">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          {sidebar}
        </SheetContent>
      </Sheet>
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b px-3 py-2 md:hidden">
          <Button variant="ghost" size="icon-sm" aria-label="Open menu" onClick={() => setMenuOpen(true)}>
            <Menu />
          </Button>
          <span className="font-semibold">Fine Print</span>
        </div>
        <Outlet context={{ threads, threadsError, refreshThreads, fresh, newChat } satisfies LayoutContext} />
      </main>
    </div>
  )
}
