import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ChatThread } from './ChatThread'
import type { ChatMessage, Citation } from '@/features/chat/types'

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

const assistantMessage: ChatMessage = {
  id: 'msg-1',
  role: 'assistant',
  content: 'Cuti akademik diatur pada Pasal 25 [1].',
  status: 'complete',
  citations: [citation],
  feedback: null,
  created_at: '2026-12-03T10:00:00Z',
}

const noop = () => {}

describe('ChatThread citations', () => {
  it('renders a citation badge and opens the source dialog on click', async () => {
    const user = userEvent.setup()
    render(
      <ChatThread
        messages={[assistantMessage]}
        streaming={false}
        feedbackBusyId={null}
        onFeedback={noop}
      />,
    )

    const badge = screen.getByRole('button', { name: 'Lihat sumber 1' })
    expect(badge).toHaveTextContent('1')

    await user.click(badge)

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Peraturan Akademik PENS 2024')).toBeInTheDocument()
    expect(within(dialog).getByText('BAB V › Pasal 25 › (2)')).toBeInTheDocument()
    expect(
      within(dialog).getByText(/Cuti akademik diajukan kepada kepala departemen/),
    ).toBeInTheDocument()
  })

  it('opens the dialog from the sources panel', async () => {
    const user = userEvent.setup()
    render(
      <ChatThread
        messages={[assistantMessage]}
        streaming={false}
        feedbackBusyId={null}
        onFeedback={noop}
      />,
    )

    await user.click(screen.getByRole('button', { name: /Peraturan Akademik PENS 2024/ }))
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
  })

  it('submits a thumbs-up rating for a completed answer', async () => {
    const user = userEvent.setup()
    const onFeedback = vi.fn()
    render(
      <ChatThread
        messages={[assistantMessage]}
        streaming={false}
        feedbackBusyId={null}
        onFeedback={onFeedback}
      />,
    )

    await user.click(screen.getByRole('button', { name: 'Jawaban membantu' }))
    expect(onFeedback).toHaveBeenCalledWith('msg-1', 1)
  })
})
