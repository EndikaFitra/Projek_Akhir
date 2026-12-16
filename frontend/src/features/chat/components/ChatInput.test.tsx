import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ChatInput } from './ChatInput'

function setup(overrides: Partial<Parameters<typeof ChatInput>[0]> = {}) {
  const props = {
    value: '',
    onChange: vi.fn(),
    onSend: vi.fn(),
    onStop: vi.fn(),
    streaming: false,
    ...overrides,
  }
  render(<ChatInput {...props} />)
  return props
}

describe('ChatInput', () => {
  it('sends on Enter and keeps the newline on Shift+Enter', async () => {
    const user = userEvent.setup()
    const props = setup({ value: 'Bagaimana prosedur cuti akademik?' })
    const textarea = screen.getByLabelText('Pertanyaan')

    await user.click(textarea)
    await user.keyboard('{Enter}')
    expect(props.onSend).toHaveBeenCalledTimes(1)

    await user.keyboard('{Shift>}{Enter}{/Shift}')
    expect(props.onSend).toHaveBeenCalledTimes(1)
  })

  it('offers a stop button while an answer is streaming', async () => {
    const user = userEvent.setup()
    const props = setup({ streaming: true, value: 'pertanyaan' })

    await user.click(screen.getByRole('button', { name: 'Hentikan jawaban' }))

    expect(props.onStop).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('button', { name: 'Kirim pertanyaan' })).not.toBeInTheDocument()
  })
})
