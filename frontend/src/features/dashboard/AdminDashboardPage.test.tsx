import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

import AdminDashboardPage from '@/features/dashboard/AdminDashboardPage'

const stats = {
  documents: 12,
  chunks: 345,
  users: 7,
  questions_today: 5,
  avg_latency_ms: 820.4,
  positive_feedback_ratio: 0.751,
  questions_per_day: [
    { date: '2026-11-27', count: 1 },
    { date: '2026-11-28', count: 0 },
    { date: '2026-11-29', count: 3 },
    { date: '2026-11-30', count: 2 },
    { date: '2026-12-01', count: 4 },
    { date: '2026-12-02', count: 2 },
    { date: '2026-12-03', count: 5 },
  ],
}

const server = setupServer(
  http.get('*/api/v1/admin/stats', () => HttpResponse.json(stats)),
  http.get('*/api/v1/admin/settings', () =>
    HttpResponse.json({
      active_chunking_method: 'hierarchical',
      available_methods: ['hierarchical'],
    }),
  ),
)

beforeAll(() => server.listen())
afterEach(() => {
  cleanup()
  server.resetHandlers()
})
afterAll(() => server.close())

function renderDashboard() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <AdminDashboardPage />
    </QueryClientProvider>,
  )
}

describe('AdminDashboardPage', () => {
  it('renders stat cards, chart data and the active method', async () => {
    renderDashboard()

    expect(await screen.findByText('12')).toBeInTheDocument()
    expect(screen.getByText('345')).toBeInTheDocument()
    expect(screen.getByText('7')).toBeInTheDocument()
    expect(screen.getByText('5')).toBeInTheDocument()
    expect(screen.getByText('820 ms')).toBeInTheDocument()
    expect(screen.getByText('75%')).toBeInTheDocument()
    expect(screen.getByText('Metode aktif: Hierarchical')).toBeInTheDocument()

    expect(screen.getByTestId('questions-chart')).toBeInTheDocument()
    const chartData = screen.getByTestId('questions-data')
    expect(within(chartData).getByText(/3 pertanyaan/)).toBeInTheDocument()
    expect(within(chartData).getAllByRole('listitem')).toHaveLength(7)
  })
})
