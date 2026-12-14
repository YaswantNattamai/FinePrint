import { AlertCircle, FileText, Image, Loader2, RotateCw, Trash2, Upload } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { Link } from 'react-router'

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
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useDocuments } from '@/hooks/use-documents'
import { api } from '@/lib/api'
import { DOC_TYPE_LABELS } from '@/lib/doc-types'
import { ApiError } from '@/lib/http'
import type { UserDocument } from '@/lib/types'

const ACCEPT = 'application/pdf,image/png,image/jpeg,image/webp,.txt,.md'

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export function DocumentsPage() {
  const { documents, error, refresh } = useDocuments()
  const inputRef = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState<string[]>([])
  const [uploadErrors, setUploadErrors] = useState<string[]>([])
  const [dragging, setDragging] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<UserDocument | null>(null)

  async function upload(files: File[]) {
    setUploadErrors([])
    setUploading(files.map((f) => f.name))
    // One at a time: keeps the server's processing queue fair and the errors readable.
    for (const file of files) {
      try {
        await api.uploadDocument(file)
      } catch (e) {
        const reason = e instanceof ApiError ? e.message : 'Upload failed.'
        setUploadErrors((current) => [...current, `${file.name}: ${reason}`])
      }
      setUploading((current) => current.filter((name) => name !== file.name))
      await refresh()
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    void upload(Array.from(event.dataTransfer.files))
  }

  async function retry(doc: UserDocument) {
    await api.retryDocument(doc.id).catch(() => undefined)
    await refresh()
  }

  async function remove(doc: UserDocument) {
    await api.deleteDocument(doc.id).catch(() => undefined)
    await refresh()
  }

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl space-y-6 p-4 sm:p-6">
        <div>
          <h1 className="text-2xl font-semibold">My documents</h1>
          <p className="text-sm text-muted-foreground">
            Only you can see these. Fine Print reads them so it can answer your questions with exact quotes.
          </p>
        </div>

        <div
          role="button"
          tabIndex={0}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
            dragging ? 'border-primary bg-primary/5' : 'hover:bg-muted/50'
          }`}
        >
          {uploading.length > 0 ? (
            <Loader2 className="size-8 animate-spin text-primary" />
          ) : (
            <Upload className="size-8 text-muted-foreground" />
          )}
          <p className="font-medium">
            {uploading.length > 0 ? `Uploading ${uploading[0]}…` : 'Drop a file here, or click to choose'}
          </p>
          <p className="text-xs text-muted-foreground">
            PDF, a photo of the pages (JPG, PNG, WebP), or a text file. Up to 15 MB.
          </p>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT}
            multiple
            className="hidden"
            onChange={(e) => {
              const files = Array.from(e.target.files ?? [])
              e.target.value = ''
              if (files.length > 0) void upload(files)
            }}
          />
        </div>

        {[...uploadErrors, ...(error ? [error] : [])].map((message) => (
          <Alert key={message} variant="destructive">
            <AlertCircle />
            <AlertDescription>{message}</AlertDescription>
          </Alert>
        ))}

        <div className="space-y-2">
          {documents === null &&
            Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-16 w-full" />)}
          {documents?.length === 0 && (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No documents yet. Try your lease, an insurance policy or a phone contract.
            </p>
          )}
          {documents?.map((doc) => (
            <DocumentRow
              key={doc.id}
              doc={doc}
              onRetry={() => void retry(doc)}
              onDelete={() => setPendingDelete(doc)}
            />
          ))}
        </div>
      </div>

      <AlertDialog open={pendingDelete !== null} onOpenChange={(open) => !open && setPendingDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete “{pendingDelete?.title}”?</AlertDialogTitle>
            <AlertDialogDescription>
              The file and everything Fine Print extracted from it will be permanently deleted. Past answers
              that quoted it will lose their sources.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                if (pendingDelete) void remove(pendingDelete)
                setPendingDelete(null)
              }}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

type RowProps = { doc: UserDocument; onRetry: () => void; onDelete: () => void }

function DocumentRow({ doc, onRetry, onDelete }: RowProps) {
  const Icon = doc.mimeType.startsWith('image/') ? Image : FileText
  const details = [
    doc.status === 'ready' ? DOC_TYPE_LABELS[doc.docType] : null,
    doc.pageCount ? `${doc.pageCount} page${doc.pageCount === 1 ? '' : 's'}` : null,
    formatSize(doc.sizeBytes),
  ].filter(Boolean)

  const body = (
    <>
      <Icon className="size-5 shrink-0 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{doc.title}</p>
        <p className="truncate text-xs text-muted-foreground">
          {doc.status === 'failed' ? doc.error : details.join(' · ')}
        </p>
      </div>
    </>
  )

  return (
    <div className="flex items-center gap-3 rounded-lg border p-3">
      {doc.status === 'ready' ? (
        <Link to={`/documents/${doc.id}`} className="flex min-w-0 flex-1 items-center gap-3 hover:underline">
          {body}
        </Link>
      ) : (
        <div className="flex min-w-0 flex-1 items-center gap-3">{body}</div>
      )}
      {doc.status === 'processing' && (
        <Badge variant="secondary">
          <Loader2 className="animate-spin" /> Reading…
        </Badge>
      )}
      {doc.status === 'failed' && (
        <>
          <Badge variant="destructive">Failed</Badge>
          <Button variant="ghost" size="icon-sm" aria-label="Try again" onClick={onRetry}>
            <RotateCw />
          </Button>
        </>
      )}
      <Button variant="ghost" size="icon-sm" aria-label="Delete document" onClick={onDelete}>
        <Trash2 />
      </Button>
    </div>
  )
}
