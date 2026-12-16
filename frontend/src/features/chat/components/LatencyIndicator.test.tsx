import { useState } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import {
  LatencyBadge,
  LatencyBreakdownPanel,
  StreamingLatencyIndicator,
} from '@/features/chat/components/LatencyIndicator'
import type { MessageLatency } from '@/lib/latency'

function BadgeHarness({
  latency,
  rewrittenQuery = null,
}: {
  latency: MessageLatency
  rewrittenQuery?: string | null
}) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <LatencyBadge
        latency={latency}
        rewrittenQuery={rewrittenQuery}
        open={open}
        onToggle={() => setOpen((prev) => !prev)}
        panelId="latency-panel"
      />
      {open && (
        <LatencyBreakdownPanel
          id="latency-panel"
          latency={latency}
          rewrittenQuery={rewrittenQuery}
        />
      )}
    </div>
  )
}

describe('LatencyIndicator', () => {
  it('renders Indonesian status text for processing and generating phases', () => {
    const { rerender } = render(<StreamingLatencyIndicator elapsedMs={1800} phase="processing" />)
    expect(screen.getByRole('status')).toHaveTextContent('Memproses…')
    expect(screen.getByRole('status')).not.toHaveTextContent(/1,8 dtk/)
    expect(screen.getByText('1,8 dtk')).toBeInTheDocument()

    rerender(<StreamingLatencyIndicator elapsedMs={2400} phase="generating" />)
    expect(screen.getByRole('status')).toHaveTextContent('Menyusun jawaban…')
    expect(screen.getByRole('status')).not.toHaveTextContent(/2,4 dtk/)
    expect(screen.getByText('2,4 dtk')).toBeInTheDocument()
  })

  it('toggles breakdown panel when stage latencies exist', async () => {
    const user = userEvent.setup()
    render(<BadgeHarness latency={{ retrieval: 210, generation: 3400, total: 3650 }} />)

    const trigger = screen.getByRole('button', { name: /Waktu proses 3,7 dtk/ })
    expect(trigger).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText('Pencarian dokumen')).not.toBeInTheDocument()

    await user.click(trigger)
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(screen.getByText('210 ms')).toBeInTheDocument()
    expect(screen.getByText('Penyusunan jawaban')).toBeInTheDocument()
    expect(screen.getByText('3,4 dtk')).toBeInTheDocument()
    expect(screen.getByText('Total')).toBeInTheDocument()
  })

  it('renders a static non-interactive label when only total latency exists', () => {
    render(<BadgeHarness latency={{ total: 120 }} />)

    expect(screen.getByText('120 ms')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })
})
