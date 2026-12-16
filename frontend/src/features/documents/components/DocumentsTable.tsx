import { Eye, FileUp, RefreshCw, Trash2 } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { DocumentStatusBadge } from '@/features/documents/components/DocumentStatusBadge'
import { Pagination } from '@/components/Pagination'
import { formatDateTime, methodLabel } from '@/features/documents/format'
import type { DocumentOut } from '@/features/documents/types'

interface DocumentsTableProps {
  documents: DocumentOut[]
  total: number
  page: number
  size: number
  togglingId: string | null
  onPageChange: (page: number) => void
  onToggleActive: (document: DocumentOut, isActive: boolean) => void
  onReindex: (document: DocumentOut) => void
  onReplaceFile: (document: DocumentOut) => void
  onDelete: (document: DocumentOut) => void
}

export function DocumentsTable({
  documents,
  total,
  page,
  size,
  togglingId,
  onPageChange,
  onToggleActive,
  onReindex,
  onReplaceFile,
  onDelete,
}: DocumentsTableProps) {
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <Table className="min-w-[57rem] table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead>Judul</TableHead>
            <TableHead className="w-[7.5rem]">Kategori</TableHead>
            <TableHead className="w-[3.5rem]">Tahun</TableHead>
            <TableHead className="w-[6.5rem]">Metode</TableHead>
            <TableHead className="w-[4.25rem] text-right">Chunk</TableHead>
            <TableHead className="w-[7rem]">Status</TableHead>
            <TableHead className="w-[3.75rem]">Aktif</TableHead>
            <TableHead className="w-[9rem]">Diperbarui</TableHead>
            <TableHead className="w-[9.25rem] text-right">Aksi</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {documents.length === 0 ? (
            <TableRow>
              <TableCell colSpan={9} className="py-10 text-center text-muted-foreground">
                Belum ada dokumen yang cocok dengan filter ini.
              </TableCell>
            </TableRow>
          ) : (
            documents.map((document) => (
              <TableRow key={document.id}>
                <TableCell>
                  <Link
                    to={`/admin/documents/${document.id}`}
                    title={document.title}
                    className="block truncate font-medium hover:underline"
                  >
                    {document.title}
                  </Link>
                  <p
                    className="truncate font-mono text-xs text-muted-foreground"
                    title={document.title}
                  >
                    {document.doc_key}
                  </p>
                </TableCell>
                <TableCell className="truncate" title={document.category ?? undefined}>
                  {document.category ?? '—'}
                </TableCell>
                <TableCell className="whitespace-nowrap">{document.year ?? '—'}</TableCell>
                <TableCell className="whitespace-nowrap">
                  {methodLabel(document.chunking_method)}
                </TableCell>
                <TableCell className="text-right tabular-nums">{document.chunk_count}</TableCell>
                <TableCell>
                  <DocumentStatusBadge status={document.status} error={document.error_message} />
                </TableCell>
                <TableCell>
                  <Switch
                    checked={document.is_active}
                    label={`Aktifkan ${document.title}`}
                    disabled={togglingId === document.id}
                    onCheckedChange={(checked) => onToggleActive(document, checked)}
                  />
                </TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">
                  {formatDateTime(document.updated_at)}
                </TableCell>
                <TableCell>
                  <div className="flex items-center justify-end gap-1">
                    <Button variant="ghost" size="icon-sm" asChild>
                      <Link
                        to={`/admin/documents/${document.id}`}
                        aria-label={`Detail ${document.title}`}
                      >
                        <Eye className="size-3.5" aria-hidden="true" />
                      </Link>
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Proses ulang ${document.title}`}
                      onClick={() => onReindex(document)}
                    >
                      <RefreshCw className="size-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Ganti file ${document.title}`}
                      onClick={() => onReplaceFile(document)}
                    >
                      <FileUp className="size-3.5" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                      aria-label={`Hapus ${document.title}`}
                      onClick={() => onDelete(document)}
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
      <Pagination page={page} size={size} total={total} onPageChange={onPageChange} />
    </div>
  )
}
