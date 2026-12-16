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

function renderChatPage(initialPath = '/chat/session-1') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={[initialPath]}>
          <Routes>
            <Route path="/chat">
              <Route path=":sessionId?" element={<ChatPage />} />
            </Route>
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
    expect(screen.getByText('120 ms')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Waktu proses/ })).not.toBeInTheDocument()
  })

  it('shows expandable stage latency received from the SSE done event', async () => {
    const user = userEvent.setup()
    server.use(
      http.post('*/api/v1/chat/sessions/session-1/messages', () => {
        const frames: Array<[string, Record<string, unknown>]> = [
          ['start', { message_id: 'msg-2', session_id: 'session-1' }],
          ['token', { delta: 'Jawaban lengkap.' }],
          ['citations', { citations: [] }],
          [
            'done',
            { message_id: 'msg-2', latency_ms: { retrieval: 210, generation: 3400, total: 3650 } },
          ],
        ]
        const encoder = new TextEncoder()
        const stream = new ReadableStream<Uint8Array>({
          start(controller) {
            for (const [event, data] of frames) {
              controller.enqueue(
                encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
              )
            }
            controller.close()
          },
        })
        return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } })
      }),
    )
    renderChatPage()

    expect(await screen.findByText('Ada yang ingin ditanyakan?')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Pertanyaan'), 'Apa batas masa studi?')
    await user.keyboard('{Enter}')

    const trigger = await screen.findByRole('button', { name: 'Waktu proses 3,7 dtk' })
    await user.click(trigger)
    expect(screen.getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(screen.getByText('210 ms')).toBeInTheDocument()
    expect(screen.getByText('Penyusunan jawaban')).toBeInTheDocument()
    expect(screen.getByText('3,4 dtk')).toBeInTheDocument()
  })

  it('displays persisted latency breakdown including query rewrite for reloaded sessions', async () => {
    const user = userEvent.setup()
    server.use(
      http.get('*/api/v1/chat/sessions/session-1', () =>
        HttpResponse.json({
          ...session,
          messages: [
            {
              id: 'msg-hist',
              role: 'assistant',
              content: 'Prosedur cuti tercantum pada Pasal 25.',
              status: 'complete',
              rewritten_query: 'prosedur cuti akademik',
              citations: [],
              chunking_method: 'hierarchical',
              model: 'gpt-4o-mini',
              latency_ms: { retrieval: 200, generation: 3400, total: 5000 },
              created_at: '2026-12-03T09:05:00Z',
              feedback: null,
            },
          ],
        }),
      ),
    )
    renderChatPage()

    const trigger = await screen.findByRole('button', { name: 'Waktu proses 5,0 dtk' })
    await user.click(trigger)
    expect(screen.getByText('Penulisan ulang query')).toBeInTheDocument()
    expect(screen.getByText('1,4 dtk')).toBeInTheDocument()
    expect(screen.getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(screen.getByText('200 ms')).toBeInTheDocument()
    expect(screen.getByText('Penyusunan jawaban')).toBeInTheDocument()
    expect(screen.getByText('3,4 dtk')).toBeInTheDocument()
  })

  it('merges rewritten_query from post-stream session refetch without reload', async () => {
    const user = userEvent.setup()
    let getCount = 0
    server.use(
      http.get('*/api/v1/chat/sessions/session-1', () => {
        getCount += 1
        if (getCount === 1) return HttpResponse.json(session)
        return HttpResponse.json({
          ...session,
          messages: [
            {
              id: 'msg-2',
              role: 'assistant',
              content: 'Jawaban lanjutan.',
              status: 'complete',
              rewritten_query: 'prosedur cuti akademik',
              citations: [],
              chunking_method: 'hierarchical',
              model: 'gpt-4o-mini',
              latency_ms: { retrieval: 200, generation: 3400, total: 5000 },
              created_at: '2026-12-03T09:05:00Z',
              feedback: null,
            },
          ],
        })
      }),
      http.post('*/api/v1/chat/sessions/session-1/messages', () => {
        const frames: Array<[string, Record<string, unknown>]> = [
          ['start', { message_id: 'msg-2', session_id: 'session-1' }],
          ['token', { delta: 'Jawaban lanjutan.' }],
          ['citations', { citations: [] }],
          [
            'done',
            { message_id: 'msg-2', latency_ms: { retrieval: 200, generation: 3400, total: 5000 } },
          ],
        ]
        const encoder = new TextEncoder()
        const stream = new ReadableStream<Uint8Array>({
          start(controller) {
            for (const [event, data] of frames) {
              controller.enqueue(
                encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
              )
            }
            controller.close()
          },
        })
        return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } })
      }),
    )
    renderChatPage()

    expect(await screen.findByText('Ada yang ingin ditanyakan?')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Pertanyaan'), 'Bagaimana prosedurnya?')
    await user.keyboard('{Enter}')

    const trigger = await screen.findByRole('button', { name: 'Waktu proses 5,0 dtk' })
    await user.click(trigger)
    expect(await screen.findByText('Penulisan ulang query')).toBeInTheDocument()
    expect(screen.getByText('1,4 dtk')).toBeInTheDocument()
  })

  it('creates a session from /chat and renders the streamed answer without reload', async () => {
    const user = userEvent.setup()
    let messageSaved = false
    const createdSession = {
      id: 'session-new',
      title: 'Percakapan baru',
      created_at: '2026-12-16T06:00:00Z',
      updated_at: '2026-12-16T06:00:00Z',
    }
    server.use(
      http.post('*/api/v1/chat/sessions', () => HttpResponse.json(createdSession, { status: 201 })),
      http.get('*/api/v1/chat/sessions/session-new', () =>
        HttpResponse.json({
          ...createdSession,
          title: 'Kapan jadwal ujian PA?',
          messages: messageSaved
            ? [
                {
                  id: 'msg-u1',
                  role: 'user',
                  content: 'Kapan jadwal ujian PA?',
                  status: 'complete',
                  rewritten_query: null,
                  citations: [],
                  chunking_method: null,
                  model: null,
                  latency_ms: null,
                  created_at: '2026-12-16T06:00:01Z',
                  feedback: null,
                },
                {
                  id: 'msg-a1',
                  role: 'assistant',
                  content: 'Jadwal ujian PA pada 11-15 Januari 2027 [1].',
                  status: 'complete',
                  rewritten_query: null,
                  citations: [citation],
                  chunking_method: 'hierarchical',
                  model: 'gpt-4o-mini',
                  latency_ms: { retrieval: 150, generation: 900, total: 1050 },
                  created_at: '2026-12-16T06:00:02Z',
                  feedback: null,
                },
              ]
            : [],
        }),
      ),
      http.post('*/api/v1/chat/sessions/session-new/messages', () => {
        messageSaved = true
        const frames: Array<[string, Record<string, unknown>]> = [
          ['start', { message_id: 'msg-a1', session_id: 'session-new' }],
          ['token', { delta: 'Jadwal ujian PA ' }],
          ['token', { delta: 'pada 11-15 Januari 2027 [1].' }],
          ['citations', { citations: [citation] }],
          [
            'done',
            { message_id: 'msg-a1', latency_ms: { retrieval: 150, generation: 900, total: 1050 } },
          ],
        ]
        const encoder = new TextEncoder()
        const stream = new ReadableStream<Uint8Array>({
          start(controller) {
            for (const [event, data] of frames) {
              controller.enqueue(
                encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
              )
            }
            controller.close()
          },
        })
        return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } })
      }),
    )

    renderChatPage('/chat')

    expect(await screen.findByText('Ada yang ingin ditanyakan?')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Pertanyaan'), 'Kapan jadwal ujian PA?')
    await user.keyboard('{Enter}')

    expect(await screen.findByText(/Jadwal ujian PA pada 11-15 Januari 2027/)).toBeInTheDocument()
    expect(screen.queryByText('Ada yang ingin ditanyakan?')).not.toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Lihat sumber 1' })).toBeInTheDocument()
  })
})
