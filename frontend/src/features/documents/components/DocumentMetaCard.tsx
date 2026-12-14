import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { DocumentStatusBadge } from '@/features/documents/components/DocumentStatusBadge'
import { formatDateTime, methodLabel, sourceTypeLabel } from '@/features/documents/format'
import type { DocumentOut } from '@/features/documents/types'

export function DocumentMetaCard({ document }: { document: DocumentOut }) {
  const rows: Array<{ label: string; value: string }> = [
    { label: 'Kategori', value: document.category ?? '—' },
    { label: 'Tahun', value: document.year ? String(document.year) : '—' },
    { label: 'Metode chunking', value: methodLabel(document.chunking_method) },
    { label: 'Tipe sumber', value: sourceTypeLabel(document.source_type) },
    { label: 'Jumlah chunk', value: String(document.chunk_count) },
    { label: 'Dibuat', value: formatDateTime(document.created_at) },
    { label: 'Diperbarui', value: formatDateTime(document.updated_at) },
  ]

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle className="text-base">Metadata</CardTitle>
        <div className="flex items-center gap-2">
          <DocumentStatusBadge status={document.status} error={document.error_message} />
          <Badge variant={document.is_active ? 'success' : 'outline'}>
            {document.is_active ? 'Aktif' : 'Nonaktif'}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <dl className="grid gap-3 sm:grid-cols-2">
          {rows.map((row) => (
            <div key={row.label} className="min-w-0">
              <dt className="text-xs text-muted-foreground">{row.label}</dt>
              <dd className="truncate text-sm font-medium">{row.value}</dd>
            </div>
          ))}
        </dl>
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">Doc key</p>
          <p className="truncate font-mono text-xs">{document.doc_key}</p>
        </div>
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">SHA-256</p>
          <p className="truncate font-mono text-xs" title={document.sha256}>
            {document.sha256}
          </p>
        </div>
        {document.source_url && (
          <div className="min-w-0">
            <p className="text-xs text-muted-foreground">Sumber</p>
            <a
              href={document.source_url}
              target="_blank"
              rel="noreferrer"
              className="block truncate text-sm text-primary hover:underline"
            >
              {document.source_url}
            </a>
          </div>
        )}
        {document.error_message && (
          <p className="rounded-md border border-destructive/30 bg-destructive/10 p-2 text-sm text-destructive">
            {document.error_message}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
