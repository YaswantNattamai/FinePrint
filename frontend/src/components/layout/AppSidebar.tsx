import { FileText, LogOut, MessageSquare, Plus, Trash2, UserX } from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink } from 'react-router'

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/use-auth'
import type { Thread } from '@/lib/types'

type Props = {
  threads: Thread[] | null
  activeThreadId: string | undefined
  onNewChat: () => void
  onDeleteThread: (id: string) => void
}

const navClass = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-sidebar-accent ${
    isActive ? 'bg-sidebar-accent font-medium' : ''
  }`

export function AppSidebar({ threads, activeThreadId, onNewChat, onDeleteThread }: Props) {
  const { session, signOut } = useAuth()
  const [pendingDelete, setPendingDelete] = useState<Thread | null>(null)
  const [confirmAccount, setConfirmAccount] = useState(false)
  const [deletingAccount, setDeletingAccount] = useState(false)
  const [accountError, setAccountError] = useState<string | null>(null)

  async function deleteAccount() {
    setDeletingAccount(true)
    setAccountError(null)
    try {
      await api.deleteAccount()
      await signOut()
    } catch {
      setAccountError('Could not delete your account. Please try again.')
      setDeletingAccount(false)
    }
  }

  return (
    <div className="flex h-full w-full flex-col">
      <div className="p-4">
        <p className="font-semibold">Fine Print</p>
        <p className="text-xs text-muted-foreground">Your documents, in plain English</p>
      </div>
      <div className="space-y-1 px-3">
        <Button variant="outline" className="mb-2 w-full justify-start" onClick={onNewChat}>
          <Plus /> New question
        </Button>
        <NavLink to="/documents" className={navClass}>
          <FileText className="size-4 text-muted-foreground" /> My documents
        </NavLink>
      </div>
      <nav className="mt-4 flex-1 overflow-y-auto px-3">
        <p className="px-2 pb-1 text-xs font-medium text-muted-foreground">Recent questions</p>
        {threads === null &&
          Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="mb-2 h-8 w-full" />)}
        {threads?.length === 0 && (
          <p className="px-2 py-1 text-sm text-muted-foreground">Nothing asked yet.</p>
        )}
        {threads?.map((thread) => (
          <div
            key={thread.id}
            className={`group flex items-center rounded-md text-sm hover:bg-sidebar-accent ${
              thread.id === activeThreadId ? 'bg-sidebar-accent font-medium' : ''
            }`}
          >
            <Link to={`/chat/${thread.id}`} className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5">
              <MessageSquare className="size-3.5 shrink-0 text-muted-foreground" />
              <span className="truncate">{thread.title}</span>
            </Link>
            <Button
              variant="ghost"
              size="icon-xs"
              className="mr-1 opacity-100 md:opacity-0 md:group-hover:opacity-100"
              aria-label="Delete conversation"
              onClick={() => setPendingDelete(thread)}
            >
              <Trash2 />
            </Button>
          </div>
        ))}
      </nav>
      <div className="space-y-1 border-t p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-xs text-muted-foreground">{session?.user.email}</span>
          <Button variant="ghost" size="icon-sm" onClick={() => void signOut()} aria-label="Sign out">
            <LogOut />
          </Button>
        </div>
        <button
          type="button"
          className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-destructive"
          onClick={() => setConfirmAccount(true)}
        >
          <UserX className="size-3.5" /> Delete my account and data
        </button>
      </div>

      <AlertDialog open={pendingDelete !== null} onOpenChange={(open) => !open && setPendingDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              “{pendingDelete?.title}” will be permanently removed. Your documents are not affected.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                if (pendingDelete) onDeleteThread(pendingDelete.id)
                setPendingDelete(null)
              }}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={confirmAccount} onOpenChange={(open) => !deletingAccount && setConfirmAccount(open)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete your account?</AlertDialogTitle>
            <AlertDialogDescription>
              Every document you uploaded, everything extracted from them, and all your conversations
              will be permanently deleted. This can’t be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {accountError && <p className="text-sm text-destructive">{accountError}</p>}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deletingAccount}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={deletingAccount}
              onClick={(event) => {
                event.preventDefault()
                void deleteAccount()
              }}
            >
              {deletingAccount ? 'Deleting…' : 'Delete everything'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
