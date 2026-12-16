import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'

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

  it('shows completed latency badge and expands stage breakdown on click', async () => {
    const user = userEvent.setup()
    render(
      <ChatThread
        messages={[
          {
            ...assistantMessage,
            latency_ms: { retrieval: 210, generation: 3400, total: 3650 },
            rewritten_query: null,
          },
        ]}
        streaming={false}
        feedbackBusyId={null}
        onFeedback={noop}
      />,
    )

    const toggle = screen.getByRole('button', { name: 'Waktu proses 3,7 dtk' })
    await user.click(toggle)

    expect(screen.getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(screen.getByText('210 ms')).toBeInTheDocument()
    expect(screen.getByText('Penyusunan jawaban')).toBeInTheDocument()
    expect(screen.getByText('3,4 dtk')).toBeInTheDocument()
  })

  it('shows processing and generating live indicators while streaming', () => {
    const { rerender } = render(
      <ChatThread
        messages={[
          {
            ...assistantMessage,
            content: '',
            status: 'streaming',
            citations: [],
            started_at: performance.now(),
          },
        ]}
        streaming
        feedbackBusyId={null}
        onFeedback={noop}
      />,
    )
    expect(screen.getByRole('status')).toHaveTextContent(/Memproses…/)

    rerender(
      <ChatThread
        messages={[
          {
            ...assistantMessage,
            content: 'Cuti akademik...',
            status: 'streaming',
            citations: [],
            started_at: performance.now(),
          },
        ]}
        streaming
        feedbackBusyId={null}
        onFeedback={noop}
      />,
    )
    expect(screen.getByRole('status')).toHaveTextContent(/Menyusun jawaban…/)
  })

  it('hides latency indicator on stopped or error assistant messages', () => {
    render(
      <ChatThread
        messages={[
          { ...assistantMessage, id: 'msg-stop', status: 'stopped', latency_ms: null },
          { ...assistantMessage, id: 'msg-err', status: 'error', latency_ms: null },
        ]}
        streaming={false}
        feedbackBusyId={null}
        onFeedback={noop}
      />,
    )
    expect(screen.queryByRole('button', { name: /Waktu proses/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('preserves elapsed timer across processing to generating transition without flashing 0 ms', () => {
    vi.useFakeTimers()
    try {
      const startedAt = performance.now()
      const { rerender } = render(
        <ChatThread
          messages={[
            {
              ...assistantMessage,
              content: '',
              status: 'streaming',
              citations: [],
              started_at: startedAt,
            },
          ]}
          streaming
          feedbackBusyId={null}
          onFeedback={noop}
        />,
      )

      act(() => {
        vi.advanceTimersByTime(1800)
      })
      expect(screen.getByText('1,8 dtk')).toBeInTheDocument()

      rerender(
        <ChatThread
          messages={[
            {
              ...assistantMessage,
              content: 'Cuti akademik diatur...',
              status: 'streaming',
              citations: [],
              started_at: startedAt,
            },
          ]}
          streaming
          feedbackBusyId={null}
          onFeedback={noop}
        />,
      )
      expect(screen.getByRole('status')).toHaveTextContent('Menyusun jawaban…')
      expect(screen.getByText('1,8 dtk')).toBeInTheDocument()
      expect(screen.queryByText('0 ms')).not.toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })
})
