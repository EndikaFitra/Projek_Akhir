import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ToastProvider } from '@/components/ToastProvider'
import DocumentsPage from '@/features/documents/DocumentsPage'

const documentBase = {
  id: 'doc-1',
  doc_key: 'peraturan-akademik-pens-2024-1234abcd',
  title: 'Peraturan Akademik PENS 2024',
  category: 'Akademik',
  year: 2024,
  source_type: 'corpus_md',
  source_url: null,
  sha256: 'a'.repeat(64),
  chunking_method: 'hierarchical',
  error_message: null,
  is_active: true,
  chunk_count: 120,
  uploaded_by: null,
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

const job = {
  id: 'job-1',
  document_id: 'doc-1',
  status: 'completed',
  stage: 'ready',
  progress: 100,
  error_message: null,
  started_at: '2026-12-03T10:00:00Z',
  finished_at: '2026-12-03T10:01:00Z',
  created_at: '2026-12-03T10:00:00Z',
}

let currentStatus: 'uploaded' | 'indexing' | 'ready' = 'indexing'
let deleted = false
let deleteCalls = 0

const server = setupServer(
  http.get('*/api/v1/admin/settings', () =>
    HttpResponse.json({
      active_chunking_method: 'hierarchical',
      available_methods: ['hierarchical'],
    }),
  ),
  http.get('*/api/v1/admin/documents', () => {
    if (deleted) {
      return HttpResponse.json({ items: [], total: 0, page: 1, size: 20 })
    }
    return HttpResponse.json({
      items: [{ ...documentBase, status: currentStatus }],
      total: 1,
      page: 1,
      size: 20,
    })
  }),
  http.post('*/api/v1/admin/documents', () => {
    currentStatus = 'uploaded'
    return HttpResponse.json(
      { document: { ...documentBase, status: 'uploaded', chunk_count: 0 }, job_id: 'job-1' },
      { status: 202 },
    )
  }),
  http.get('*/api/v1/admin/jobs/job-1', () => {
    currentStatus = 'ready'
    return HttpResponse.json(job)
  }),
  http.delete('*/api/v1/admin/documents/:documentId', () => {
    deleted = true
    deleteCalls += 1
    return new HttpResponse(null, { status: 204 })
  }),
)

beforeAll(() => server.listen())
afterEach(() => {
  cleanup()
  server.resetHandlers()
  currentStatus = 'indexing'
  deleted = false
  deleteCalls = 0
})
afterAll(() => server.close())

function renderDocumentsPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={['/admin/documents']}>
          <Routes>
            <Route path="/admin/documents" element={<DocumentsPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('DocumentsPage', () => {
  it('uploads a document and shows it as ready without a reload', async () => {
    const user = userEvent.setup()
    renderDocumentsPage()

    expect(await screen.findByText('Peraturan Akademik PENS 2024')).toBeInTheDocument()
    expect(within(screen.getByRole('table')).getByText('Indexing')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Unggah dokumen' }))
    const dialog = await screen.findByRole('dialog')

    await user.upload(
      within(dialog).getByLabelText(/Tarik & lepas/),
      new File(['# Peraturan baru'], 'peraturan-baru.md', { type: 'text/markdown' }),
    )
    await user.click(within(dialog).getByRole('button', { name: 'Unggah & proses' }))

    // Job polling reports success, then the table query is invalidated and shows `ready`.
    expect(await screen.findByText('Ingestion selesai')).toBeInTheDocument()
    expect(await within(screen.getByRole('table')).findByText('Siap')).toBeInTheDocument()
  })

  it('asks for confirmation before deleting a document', async () => {
    currentStatus = 'ready'
    const user = userEvent.setup()
    renderDocumentsPage()

    await user.click(
      await screen.findByRole('button', { name: 'Hapus Peraturan Akademik PENS 2024' }),
    )

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Hapus dokumen?')).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Hapus dokumen' }))

    expect(await screen.findByText('Dokumen dihapus')).toBeInTheDocument()
    expect(
      await screen.findByText('Belum ada dokumen yang cocok dengan filter ini.'),
    ).toBeInTheDocument()
    expect(deleteCalls).toBe(1)
  })
})
