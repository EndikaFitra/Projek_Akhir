import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

import { ToastProvider } from '@/components/ToastProvider'
import EvaluationPage from '@/features/evaluation/EvaluationPage'
import type { EvaluationRunOut } from '@/features/evaluation/types'

const summary = {
  recursive: {
    context_precision: 0.71,
    context_recall: 0.68,
    faithfulness: 0.82,
    answer_relevancy: 0.8,
    answer_correctness: 0.66,
    answer_similarity: 0.72,
  },
  hierarchical: {
    context_precision: 0.81,
    context_recall: 0.79,
    faithfulness: 0.88,
    answer_relevancy: 0.87,
    answer_correctness: 0.75,
    answer_similarity: 0.78,
  },
  semantic: {
    context_precision: 0.77,
    context_recall: 0.74,
    faithfulness: 0.85,
    answer_relevancy: 0.84,
    answer_correctness: 0.7,
    answer_similarity: 0.75,
  },
}

const offlineRun = {
  id: 'run-offline',
  run_type: 'offline',
  run_key: '2026-12-01_final',
  methods: ['recursive', 'hierarchical', 'semantic'],
  config: { judge_model: 'gpt-4o' },
  summary,
  status: 'completed',
  started_at: '2026-12-01T08:00:00Z',
  finished_at: '2026-12-01T09:00:00Z',
  created_at: '2026-12-01T09:00:00Z',
}

const onlineRun = {
  id: 'run-online',
  run_type: 'online',
  run_key: 'online-20261202T080000-abcdef',
  methods: ['hierarchical'],
  config: { sample_size: 10, judge_model: 'gpt-4o' },
  summary: { hierarchical: { faithfulness: 0.91, answer_relevancy: 0.88 } },
  status: 'completed',
  started_at: '2026-12-02T08:00:00Z',
  finished_at: '2026-12-02T08:05:00Z',
  created_at: '2026-12-02T08:00:00Z',
}

const pendingRun = {
  id: 'run-pending',
  run_type: 'online',
  run_key: 'online-20261203T090000-fedcba',
  methods: ['hierarchical'],
  config: { sample_size: 10, judge_model: 'gpt-4o' },
  summary: null,
  status: 'pending',
  started_at: '2026-12-03T09:00:00Z',
  finished_at: null,
  created_at: '2026-12-03T09:00:00Z',
}

let runs: EvaluationRunOut[] = [onlineRun, offlineRun]
let patchCalls = 0
let patchBody: Record<string, unknown> | null = null
let onlineCalls = 0
let onlineBody: Record<string, unknown> | null = null
let importCalls = 0
let importBody: Record<string, unknown> | null = null

const server = setupServer(
  http.get('*/api/v1/admin/evaluations', ({ request }) => {
    const url = new URL(request.url)
    const runType = url.searchParams.get('run_type')
    const items = runType ? runs.filter((run) => run.run_type === runType) : runs
    return HttpResponse.json({ items, total: items.length, page: 1, size: 20 })
  }),
  http.get('*/api/v1/admin/evaluations/:runId', ({ params }) => {
    if (params.runId === pendingRun.id) {
      return HttpResponse.json({ ...pendingRun, results: [] })
    }
    if (params.runId === onlineRun.id) {
      return HttpResponse.json({ ...onlineRun, results: [] })
    }
    return HttpResponse.json({
      ...offlineRun,
      results: Object.entries(summary).map(([method, metrics], index) => ({
        id: `result-${index}`,
        method,
        question_id: null,
        message_id: null,
        metrics,
      })),
    })
  }),
  http.get('*/api/v1/admin/settings', () =>
    HttpResponse.json({
      active_chunking_method: 'hierarchical',
      available_methods: ['hierarchical', 'semantic'],
    }),
  ),
  http.patch('*/api/v1/admin/settings', async ({ request }) => {
    patchCalls += 1
    patchBody = (await request.json()) as Record<string, unknown>
    return HttpResponse.json({
      active_chunking_method: patchBody.active_chunking_method,
      available_methods: ['hierarchical', 'semantic'],
    })
  }),
  http.post('*/api/v1/admin/evaluations/online', async ({ request }) => {
    onlineCalls += 1
    onlineBody = (await request.json()) as Record<string, unknown>
    runs = [pendingRun, ...runs]
    return HttpResponse.json({ run: pendingRun }, { status: 202 })
  }),
  http.post('*/api/v1/admin/evaluations/import', async ({ request }) => {
    importCalls += 1
    importBody = (await request.json()) as Record<string, unknown>
    const imported = { ...offlineRun, id: 'run-imported', run_key: 'run-imported' }
    runs = [imported, ...runs]
    return HttpResponse.json({ ...imported, results: [] }, { status: 201 })
  }),
)

beforeAll(() => server.listen())
beforeEach(() => {
  runs = [onlineRun, offlineRun]
  patchCalls = 0
  patchBody = null
  onlineCalls = 0
  onlineBody = null
  importCalls = 0
  importBody = null
})
afterEach(() => {
  cleanup()
  server.resetHandlers()
})
afterAll(() => server.close())

function renderEvaluationPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <EvaluationPage />
        </ToastProvider>
      </QueryClientProvider>,
    ),
  }
}

describe('EvaluationPage', () => {
  it('renders the 3×6 matrix and highlights the best value per column', async () => {
    const { container } = renderEvaluationPage()

    expect(await screen.findByText('Hasil run terpilih')).toBeInTheDocument()
    expect(await screen.findByText(/2026-12-01_final ·/)).toBeInTheDocument()

    const matrix = screen.getByTestId('evaluation-matrix')
    expect(within(matrix).getByText('Context Precision')).toBeInTheDocument()
    expect(within(matrix).getByText('Semantic Similarity')).toBeInTheDocument()
    expect(within(matrix).getByText('Recursive')).toBeInTheDocument()
    expect(within(matrix).getByText('Hierarchical')).toBeInTheDocument()
    expect(within(matrix).getByText('Semantic')).toBeInTheDocument()

    const bestCells = [...container.querySelectorAll('[data-best="true"]')]
    expect(bestCells).toHaveLength(7)
    expect(bestCells.map((cell) => cell.textContent?.replace(' (terbaik)', ''))).toEqual([
      '0.810',
      '0.790',
      '0.880',
      '0.870',
      '0.750',
      '0.780',
      '0.813',
    ])

    expect(screen.getByTestId('evaluation-bar-chart')).toBeInTheDocument()
    expect(screen.getByTestId('evaluation-radar-chart')).toBeInTheDocument()
    expect(
      within(screen.getByTestId('evaluation-chart-data')).getAllByRole('listitem'),
    ).toHaveLength(3)
    expect(screen.getByText(/Judge model: gpt-4o/)).toBeInTheDocument()
  })

  it('starts an online evaluation with the requested sample size', async () => {
    const user = userEvent.setup()
    renderEvaluationPage()

    await screen.findByText('Hasil run terpilih')
    await user.click(screen.getByRole('button', { name: 'Jalankan evaluasi online' }))
    const dialog = await screen.findByRole('dialog')

    const input = within(dialog).getByLabelText('Jumlah jawaban')
    await user.clear(input)
    await user.type(input, '10')
    await user.click(within(dialog).getByRole('button', { name: 'Jalankan evaluasi' }))

    expect(await screen.findByText('Evaluasi online dijalankan')).toBeInTheDocument()
    expect(onlineCalls).toBe(1)
    expect(onlineBody).toEqual({ sample_size: 10 })
    expect(await screen.findByText(/Evaluasi sedang berjalan/)).toBeInTheDocument()
  })

  it('validates the import run key before calling the API', async () => {
    const user = userEvent.setup()
    renderEvaluationPage()

    await screen.findByText('Hasil run terpilih')
    await user.click(screen.getByRole('button', { name: 'Impor run offline' }))
    const dialog = await screen.findByRole('dialog')

    const input = within(dialog).getByLabelText('Nama folder run')
    await user.type(input, '../evil')
    await user.click(within(dialog).getByRole('button', { name: 'Impor run' }))

    expect(
      await within(dialog).findByText('Hanya huruf, angka, titik, garis bawah, dan tanda hubung'),
    ).toBeInTheDocument()
    expect(importCalls).toBe(0)

    await user.clear(input)
    await user.type(input, '2026-12-03_final')
    await user.click(within(dialog).getByRole('button', { name: 'Impor run' }))

    expect(await screen.findByText('Run eksperimen diimpor')).toBeInTheDocument()
    expect(importCalls).toBe(1)
    expect(importBody).toEqual({ run_key: '2026-12-03_final' })
  })

  it('changes the active chunking method after confirmation', async () => {
    const user = userEvent.setup()
    renderEvaluationPage()

    const select = await screen.findByLabelText('Metode chunking aktif')
    expect(select).toHaveValue('hierarchical')

    await user.selectOptions(select, 'semantic')
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Ganti metode chunking aktif?')).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Ganti metode' }))

    await waitFor(() => expect(patchCalls).toBe(1))
    expect(patchBody).toEqual({ active_chunking_method: 'semantic' })
    expect(await screen.findByText('Metode chunking diperbarui')).toBeInTheDocument()
  })

  it('disables chunking methods that are not indexed', async () => {
    renderEvaluationPage()

    const select = await screen.findByLabelText('Metode chunking aktif')
    expect(screen.getByRole('option', { name: 'Recursive (belum diindeks)' })).toBeDisabled()
    expect(screen.getByRole('option', { name: 'Hierarchical' })).toBeEnabled()
    expect(screen.getByRole('option', { name: 'Semantic' })).toBeEnabled()
    expect(select).toHaveValue('hierarchical')
  })

  it('filters the run history by type', async () => {
    const user = userEvent.setup()
    renderEvaluationPage()

    await screen.findByText('Hasil run terpilih')
    await user.selectOptions(screen.getByLabelText('Filter tipe run'), 'offline')

    await waitFor(() =>
      expect(screen.queryByText(/online-20261202T080000-abcdef/)).not.toBeInTheDocument(),
    )
    expect(screen.getAllByText(/2026-12-01_final/).length).toBeGreaterThan(0)
  })
})
