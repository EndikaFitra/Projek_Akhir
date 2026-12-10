import { Eye } from 'lucide-react'

import { Pagination } from '@/components/Pagination'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatDateTime, methodLabel } from '@/features/documents/format'
import { conversationRoleLabel, latencyTotal } from '@/features/conversations/format'
import type { ConversationMessage } from '@/features/conversations/types'

interface ConversationsTableProps {
  messages: ConversationMessage[]
  total: number
  page: number
  size: number
  onPageChange: (page: number) => void
  onOpen: (message: ConversationMessage) => void
}

export function ConversationsTable({
  messages,
  total,
  page,
  size,
  onPageChange,
  onOpen,
}: ConversationsTableProps) {
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Waktu</TableHead>
            <TableHead>Pengguna</TableHead>
            <TableHead>Peran</TableHead>
            <TableHead>Pesan</TableHead>
            <TableHead>Rating</TableHead>
            <TableHead className="text-right">Latensi</TableHead>
            <TableHead className="text-right">Aksi</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {messages.length === 0 ? (
            <TableRow>
              <TableCell colSpan={7} className="py-10 text-center text-muted-foreground">
                Belum ada pesan yang cocok dengan filter ini.
              </TableCell>
            </TableRow>
          ) : (
            messages.map((message) => {
              const latency = latencyTotal(message.latency_ms)
              return (
                <TableRow key={message.id}>
                  <TableCell className="whitespace-nowrap text-muted-foreground">
                    {formatDateTime(message.created_at)}
                  </TableCell>
                  <TableCell className="max-w-[14rem] truncate">{message.user_email}</TableCell>
                  <TableCell>
                    <Badge variant={message.role === 'assistant' ? 'secondary' : 'outline'}>
                      {conversationRoleLabel(message.role)}
                    </Badge>
                  </TableCell>
                  <TableCell className="max-w-[24rem]">
                    <p className="truncate">{message.content}</p>
                    {message.chunking_method && (
                      <p className="text-xs text-muted-foreground">
                        {methodLabel(message.chunking_method)}
                      </p>
                    )}
                  </TableCell>
                  <TableCell>
                    {message.rating === null ? (
                      <span className="text-muted-foreground">—</span>
                    ) : (
                      <span aria-label={message.rating === 1 ? 'Rating positif' : 'Rating negatif'}>
                        {message.rating === 1 ? '👍' : '👎'}
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap tabular-nums">
                    {latency === null ? '—' : `${latency} ms`}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Detail pesan ${message.id}`}
                      onClick={() => onOpen(message)}
                    >
                      <Eye className="size-3.5" aria-hidden="true" />
                    </Button>
                  </TableCell>
                </TableRow>
              )
            })
          )}
        </TableBody>
      </Table>
      <Pagination page={page} size={size} total={total} onPageChange={onPageChange} label="pesan" />
    </div>
  )
}
