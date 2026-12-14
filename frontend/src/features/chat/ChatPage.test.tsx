import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ToastProvider } from '@/components/ToastProvider'
import ChatPage from '@/features/chat/ChatPage'
import type { Citation } from '@/features/chat/types'

const citation: Citation = {
  n: 1,
  chunk_id: 'chunk-1',
  doc_id: 'peraturan-akademik-2024',
  title: 'Peraturan Akademik PENS 2024',
  bab: 'BAB V',
  pasal: 'Pasal 25',
  ayat: '(2)',
  snippet: 'Cuti akademik diajukan kepada kepala departemen paling lambat dua minggu.',
}

const session = {
  id: 'session-1',
  title: 'Cuti akademik',
  created_at: '2026-12-03T09:00:00Z',
  updated_at: '2026-12-03T09:00:00Z',
  messages: [],
}

let postedContent: string | null = null

const server = setupServer(
  http.get('*/api/v1/chat/sessions', () =>
    HttpResponse.json({ items: [], total: 0, page: 1, size: 50 }),
  ),
  http.get('*/api/v1/chat/sessions/session-1', () => HttpResponse.json(session)),
  http.post('*/api/v1/chat/sessions/session-1/messages', async ({ request }) => {
    postedContent = ((await request.json()) as { content: string }).content
    const frames: Array<[string, Record<string, unknown>]> = [
      ['start', { message_id: 'msg-1', session_id: 'session-1' }],
      ['token', { delta: 'Cuti akademik ' }],
      ['token', { delta: 'diatur pada Pasal 25 [1].' }],
      ['citations', { citations: [citation] }],
      ['done', { message_id: 'msg-1', latency_ms: { total: 120 } }],
    ]
    const encoder = new TextEncoder()
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const [event, data] of frames) {
          controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`))
        }
        controller.close()
      },
    })
    return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } })
  }),
)

beforeAll(() => server.listen())
afterEach(() => {
  server.resetHandlers()
  postedContent = null
})
afterAll(() => server.close())

function renderChatPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/chat/session-1']}>
          <Routes>
            <Route path="/chat/:sessionId" element={<ChatPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('ChatPage streaming', () => {
  it('streams the answer and shows its citation', async () => {
    const user = userEvent.setup()
    renderChatPage()

    expect(await screen.findByText('Ada yang ingin ditanyakan?')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Pertanyaan'), 'Apa aturan cuti akademik?')
    await user.keyboard('{Enter}')

    expect(await screen.findByText(/Cuti akademik diatur pada Pasal 25/)).toBeInTheDocument()
    expect(postedContent).toBe('Apa aturan cuti akademik?')
    expect(await screen.findByRole('button', { name: 'Lihat sumber 1' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Jawaban membantu' })).toBeInTheDocument()
  })
})
