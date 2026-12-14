import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

import ConversationsPage from '@/features/conversations/ConversationsPage'

const assistantMessage = {
  id: 'msg-a',
  session_id: 'session-1',
  user_email: 'budi@pens.ac.id',
  role: 'assistant',
  content: 'Cuti akademik diajukan kepada kepala departemen.',
  rewritten_query: 'prosedur cuti akademik',
  chunking_method: 'hierarchical',
  model: 'gpt-4o-mini',
  latency_ms: { total: 1200, retrieval: 300 },
  status: 'complete',
  rating: 1,
  created_at: '2026-12-03T09:30:00Z',
}

const userMessage = {
  ...assistantMessage,
  id: 'msg-u',
  role: 'user',
  content: 'Apa aturan cuti akademik?',
  rewritten_query: null,
  model: null,
  latency_ms: null,
  rating: null,
}

const detail = {
  message: assistantMessage,
  question: 'Apa aturan cuti akademik?',
  answer: 'Cuti akademik diajukan kepada kepala departemen paling lambat dua minggu sebelum cuti.',
  contexts: [
    {
      rank: 1,
      chunk_id: 'chunk-a',
      dense_rank: 2,
      bm25_rank: 5,
      rrf_score: 0.0328,
      text_snapshot: 'Pasal 25 ayat 2 mengatur pengajuan cuti akademik.',
    },
  ],
}

let lastUrl = ''

const server = setupServer(
  http.get('*/api/v1/admin/settings', () =>
    HttpResponse.json({
      active_chunking_method: 'hierarchical',
      available_methods: ['hierarchical'],
    }),
  ),
  http.get('*/api/v1/admin/conversations', ({ request }) => {
    lastUrl = request.url
    return HttpResponse.json({
      items: [assistantMessage, userMessage],
      total: 2,
      page: 1,
      size: 20,
    })
  }),
  http.get('*/api/v1/admin/conversations/msg-a', () => HttpResponse.json(detail)),
)

beforeAll(() => server.listen())
afterEach(() => {
  cleanup()
  server.resetHandlers()
  lastUrl = ''
})
afterAll(() => server.close())

function renderConversationsPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ConversationsPage />
    </QueryClientProvider>,
  )
}

describe('ConversationsPage', () => {
  it('opens the drawer with the question, answer and retrieval scores', async () => {
    const user = userEvent.setup()
    renderConversationsPage()

    expect(await screen.findByText('Apa aturan cuti akademik?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Detail pesan msg-a' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Detail percakapan')).toBeInTheDocument()
    expect(within(dialog).getByText('Apa aturan cuti akademik?')).toBeInTheDocument()
    expect(
      within(dialog).getByText(/Cuti akademik diajukan kepada kepala departemen paling lambat/),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Konteks terambil (1)')).toBeInTheDocument()
    expect(within(dialog).getByText('Dense')).toBeInTheDocument()
    expect(within(dialog).getByText('2', { selector: 'dd' })).toBeInTheDocument()
    expect(within(dialog).getByText('5', { selector: 'dd' })).toBeInTheDocument()
    expect(within(dialog).getByText('0.0328')).toBeInTheDocument()
    expect(within(dialog).getByText('Latensi 1200 ms')).toBeInTheDocument()
    expect(within(dialog).getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(within(dialog).getByText('300 ms')).toBeInTheDocument()
    expect(within(dialog).queryByText('Penulisan ulang query')).not.toBeInTheDocument()
  })

  it('shows retrieval and generation breakdown in the conversation drawer', async () => {
    const user = userEvent.setup()
    server.use(
      http.get('*/api/v1/admin/conversations/msg-a', () =>
        HttpResponse.json({
          ...detail,
          message: {
            ...assistantMessage,
            rewritten_query: null,
            latency_ms: { total: 3650, retrieval: 210, generation: 3400 },
          },
        }),
      ),
    )
    renderConversationsPage()

    expect(await screen.findByText('Apa aturan cuti akademik?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Detail pesan msg-a' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Latensi 3650 ms')).toBeInTheDocument()
    expect(within(dialog).getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(within(dialog).getByText('210 ms')).toBeInTheDocument()
    expect(within(dialog).getByText('Penyusunan jawaban')).toBeInTheDocument()
    expect(within(dialog).getByText('3,4 dtk')).toBeInTheDocument()
  })

  it('falls back to dash when drawer latency total is negative or malformed', async () => {
    const user = userEvent.setup()
    server.use(
      http.get('*/api/v1/admin/conversations/msg-a', () =>
        HttpResponse.json({
          ...detail,
          message: {
            ...assistantMessage,
            latency_ms: { total: -5, retrieval: 100 },
          },
        }),
      ),
    )
    renderConversationsPage()

    expect(await screen.findByText('Apa aturan cuti akademik?')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Detail pesan msg-a' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Latensi —')).toBeInTheDocument()
    expect(within(dialog).queryByText(/Latensi -5/)).not.toBeInTheDocument()
    expect(within(dialog).queryByText('Pencarian dokumen')).not.toBeInTheDocument()
  })

  it('sends the rating filter to the server', async () => {
    const user = userEvent.setup()
    renderConversationsPage()
    await screen.findByText('Apa aturan cuti akademik?')

    await user.selectOptions(screen.getByLabelText('Rating'), '1')

    await waitFor(() => expect(lastUrl).toContain('rating=1'))
  })
})
