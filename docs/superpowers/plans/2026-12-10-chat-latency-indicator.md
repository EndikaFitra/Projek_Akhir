# Chat Latency Indicator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Menampilkan waktu latensi dan pemrosesan pada setiap pesan asisten di antarmuka chat (timer berjalan saat streaming + badge ringkas total waktu yang dapat diklik untuk membuka rincian tahap RAG) serta rincian tahap di drawer percakapan Admin, sepenuhnya di sisi frontend menggunakan `latency_ms` yang sudah ada.

**Architecture:** Tambahkan modul murni `src/lib/latency.ts` untuk parsing runtime, pemformatan durasi berbahasa Indonesia, dan penyusunan rincian tahap (termasuk estimasi *query rewriting* pada percakapan multi-turn). Di fitur `chat`, tambahkan hook timer `useElapsedMs` dan komponen presentasional `LatencyIndicator.tsx`, lalu hubungkan ke `ChatMessage`, `ChatPage` (SSE `done`, riwayat sesi, dan sinkronisasi `rewritten_query` pasca-stream), dan `MessageBubble`. Di fitur `conversations` (Admin), pakai helper yang sama untuk menampilkan rincian tahap di `ConversationDrawer`.

**Tech Stack:** React 19, TypeScript (strict), TailwindCSS v4, lucide-react, Vitest, Testing Library, MSW.

**Spec:** `docs/superpowers/specs/2026-12-10-chat-latency-indicator-design.md`

## Global Constraints

- Bekerja di branch `feat/chat-latency-indicator` (bercabang dari `feat/TASK-05-semantic`).
- Frontend-only: tidak mengubah file apa pun di `backend/`, skema DB, kontrak SSE/REST API, maupun `docs/openapi.json`.
- TypeScript `strict: true`, tanpa `any` (gunakan `unknown` + narrowing).
- Tidak menambah dependency baru di `frontend/package.json`; gunakan `lucide-react` dan utilitas yang sudah terpasang.
- Semua teks UI berbahasa Indonesia (`docs/CONVENTIONS.md`, `AGENTS.md`).
- Semua angka durasi memakai kelas Tailwind `tabular-nums`.
- Komponen tetap ringkas (≤ ±200 baris per file komponen sesuai `docs/FRONTEND_SPEC.md` § 5).
- Quality gate frontend wajib lulus di akhir: `cd frontend && pnpm lint && pnpm typecheck && pnpm test`.

## Review Focus

1. **Nilai `latency_ms` rusak, negatif, `NaN`, atau bukan angka** (`null`, `{}`, `{ total: "120" }`, `{ total: -5 }`, `{ total: NaN }`): tidak boleh crash atau menampilkan `NaN ms`; `parseLatency` mengembalikan `null` dan field tahap yang tidak valid diabaikan (dipin di Task 1).
2. **Tahap bernilai `0 ms`** (mis. jawaban penolakan tanpa konteks dengan `generation: 0, retrieval: 45, total: 46`): nilai `0` adalah angka valid, bukan *falsy*/hilang, sehingga tetap dihitung sebagai rincian `0 ms` (dipin di Task 1).
3. **Batas pembulatan satuan waktu** (`999.6 ms` dan `59_960 ms`): tidak boleh menghasilkan `1000 ms` atau `60,0 dtk` atau `1 mnt 60,0 dtk`; pembulatan harus menaikkan satuan ke `1,0 dtk` dan `1 mnt 0,0 dtk` (dipin di Task 1).
4. **Kebocoran timer / timer usang saat stop, error, ganti sesi, atau unmount**: `setInterval` harus dibersihkan segera saat `active` menjadi `false` atau komponen unmount, dan timer harus mulai dari `0 ms` pada giliran baru dengan `startedAt` baru (dipin di Task 2).
5. **Data `latency_ms` parsial** (`{ total: 120 }` tanpa rincian tahap seperti pada fixture lama, atau `{ total: 1200, retrieval: 300 }` tanpa `generation`): data `total`-only tampil sebagai label statis (bukan tombol toggle kosong), dan data satu tahap tidak menghasilkan estimasi *query rewriting* palsu (dipin di Task 1, Task 2, Task 3, dan Task 4).

---

### Task 1: Helper Parsing, Pemformatan, dan Rincian Latensi

**Files:**
- Create: `frontend/src/lib/latency.ts`
- Create: `frontend/src/lib/latency.test.ts`

**Interfaces:**
- Consumes: none
- Produces (exported from `@/lib/latency`):
  - `export interface MessageLatency { total: number; retrieval?: number; generation?: number }`
  - `export type LatencyStageKey = 'rewrite' | 'retrieval' | 'generation' | 'total'`
  - `export interface LatencyBreakdownItem { key: LatencyStageKey; label: string; ms: number }`
  - `export function parseLatency(raw: unknown): MessageLatency | null`
  - `export function formatLatency(ms: number): string`
  - `export function buildLatencyBreakdown(latency: MessageLatency, rewrittenQuery?: string | null): LatencyBreakdownItem[]`

- [ ] **Step 1: Write the failing test in `frontend/src/lib/latency.test.ts`**

```ts
import { describe, expect, it } from 'vitest'

import { buildLatencyBreakdown, formatLatency, parseLatency } from '@/lib/latency'

describe('parseLatency', () => {
  it('extracts valid total, retrieval, and generation numbers including zero', () => {
    expect(parseLatency({ retrieval: 210, generation: 3400, total: 3650 })).toEqual({
      retrieval: 210,
      generation: 3400,
      total: 3650,
    })
    expect(parseLatency({ retrieval: 45, generation: 0, total: 46 })).toEqual({
      retrieval: 45,
      generation: 0,
      total: 46,
    })
    expect(parseLatency({ total: 120 })).toEqual({ total: 120 })
  })

  it('returns null for missing or invalid total and ignores invalid stage fields', () => {
    expect(parseLatency(null)).toBeNull()
    expect(parseLatency(undefined)).toBeNull()
    expect(parseLatency({})).toBeNull()
    expect(parseLatency({ total: '120' })).toBeNull()
    expect(parseLatency({ total: -5 })).toBeNull()
    expect(parseLatency({ total: Number.NaN })).toBeNull()
    expect(parseLatency({ total: 1200, retrieval: -1, generation: 'bad' })).toEqual({ total: 1200 })
  })
})

describe('formatLatency', () => {
  it('formats milliseconds, seconds, and minutes in Indonesian locale', () => {
    expect(formatLatency(0)).toBe('0 ms')
    expect(formatLatency(210)).toBe('210 ms')
    expect(formatLatency(1000)).toBe('1,0 dtk')
    expect(formatLatency(3650)).toBe('3,7 dtk')
    expect(formatLatency(64_200)).toBe('1 mnt 4,2 dtk')
  })

  it('promotes units cleanly at rounding boundaries and clamps negative/NaN values', () => {
    expect(formatLatency(999.6)).toBe('1,0 dtk')
    expect(formatLatency(59_960)).toBe('1 mnt 0,0 dtk')
    expect(formatLatency(-10)).toBe('0 ms')
    expect(formatLatency(Number.NaN)).toBe('0 ms')
  })
})

describe('buildLatencyBreakdown', () => {
  it('returns empty array when no stage detail exists', () => {
    expect(buildLatencyBreakdown({ total: 120 })).toEqual([])
  })

  it('builds retrieval, generation, and total rows without rewrite when single-turn', () => {
    expect(
      buildLatencyBreakdown({ retrieval: 210, generation: 3400, total: 3650 }, null),
    ).toEqual([
      { key: 'retrieval', label: 'Pencarian dokumen', ms: 210 },
      { key: 'generation', label: 'Penyusunan jawaban', ms: 3400 },
      { key: 'total', label: 'Total', ms: 3650 },
    ])
  })

  it('includes rewrite estimate only when rewrittenQuery exists, both stages exist, and residual >= 50 ms', () => {
    expect(
      buildLatencyBreakdown(
        { retrieval: 200, generation: 3400, total: 5000 },
        'Bagaimana prosedur cuti akademik?',
      ),
    ).toEqual([
      { key: 'rewrite', label: 'Penulisan ulang query', ms: 1400 },
      { key: 'retrieval', label: 'Pencarian dokumen', ms: 200 },
      { key: 'generation', label: 'Penyusunan jawaban', ms: 3400 },
      { key: 'total', label: 'Total', ms: 5000 },
    ])
    // Residual < 50 ms omitted
    expect(
      buildLatencyBreakdown({ retrieval: 200, generation: 3400, total: 3630 }, 'query'),
    ).toHaveLength(3)
    // Partial stage (missing generation) never invents a rewrite residual
    expect(
      buildLatencyBreakdown({ retrieval: 300, total: 1200 }, 'prosedur cuti akademik'),
    ).toEqual([
      { key: 'retrieval', label: 'Pencarian dokumen', ms: 300 },
      { key: 'total', label: 'Total', ms: 1200 },
    ])
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && pnpm vitest run src/lib/latency.test.ts`
Expected: FAIL because `@/lib/latency` does not exist yet.

- [ ] **Step 3: Implement `frontend/src/lib/latency.ts`**

Implement `parseLatency`, `formatLatency`, and `buildLatencyBreakdown` matching the exact exported signatures in **Interfaces**:
- Helper internal `nonNegativeFinite(value: unknown): number | undefined` checks `typeof value === 'number' && Number.isFinite(value) && value >= 0`.
- `formatLatency(ms: number)`:
  - Clamp `!Number.isFinite(ms) || ms <= 0` → `'0 ms'`.
  - `const roundedMs = Math.round(ms)`. If `roundedMs < 1000`, return `${roundedMs} ms`.
  - Compute total tenths of a second `const totalTenths = Math.round(ms / 100)`.
  - If `totalTenths < 600`, format `totalTenths / 10` with `Intl.NumberFormat('id-ID', { minimumFractionDigits: 1, maximumFractionDigits: 1 })` + `' dtk'`.
  - Otherwise `const minutes = Math.floor(totalTenths / 600)` and `const remTenths = totalTenths % 600`, return `` `${minutes} mnt ${tenthsFormatter.format(remTenths / 10)} dtk` ``.
- `buildLatencyBreakdown(latency, rewrittenQuery)`:
  - Return `[]` if `latency.retrieval === undefined && latency.generation === undefined`.
  - Add `{ key: 'rewrite', label: 'Penulisan ulang query', ms: residual }` first only when `Boolean(rewrittenQuery?.trim())`, both `retrieval` and `generation` are defined, and `residual = latency.total - latency.retrieval - latency.generation >= 50`.
  - Append `retrieval` (`'Pencarian dokumen'`), `generation` (`'Penyusunan jawaban'`), and `total` (`'Total'`).

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && pnpm vitest run src/lib/latency.test.ts`
Expected: PASS (all tests green).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/latency.ts frontend/src/lib/latency.test.ts
git commit -m "feat(frontend): add latency parsing, formatting, and breakdown helpers"
```

---

### Task 2: Hook `useElapsedMs` dan Komponen `LatencyIndicator`

**Files:**
- Create: `frontend/src/features/chat/hooks/useElapsedMs.ts`
- Create: `frontend/src/features/chat/hooks/useElapsedMs.test.ts`
- Create: `frontend/src/features/chat/components/LatencyIndicator.tsx`
- Create: `frontend/src/features/chat/components/LatencyIndicator.test.tsx`

**Interfaces:**
- Consumes (from Task 1 `@/lib/latency`): `MessageLatency`, `formatLatency`, `buildLatencyBreakdown`
- Produces:
  - `@/features/chat/hooks/useElapsedMs`:
    - `export function useElapsedMs(active: boolean, startedAt?: number): number`
  - `@/features/chat/components/LatencyIndicator`:
    - `export function StreamingLatencyIndicator(props: { startedAt?: number; phase: 'processing' | 'generating' }): JSX.Element`
    - `export function LatencyBadge(props: { latency: MessageLatency; rewrittenQuery?: string | null; open: boolean; onToggle: () => void; panelId: string }): JSX.Element`
    - `export function LatencyBreakdownPanel(props: { id: string; latency: MessageLatency; rewrittenQuery?: string | null }): JSX.Element | null`

- [ ] **Step 1: Write failing tests for `useElapsedMs` and `LatencyIndicator`**

Create `frontend/src/features/chat/hooks/useElapsedMs.test.ts`:
```ts
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useElapsedMs } from '@/features/chat/hooks/useElapsedMs'

describe('useElapsedMs', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('ticks every 100ms while active and stops when deactivated', () => {
    const start = performance.now()
    const { result, rerender } = renderHook(
      ({ active, startedAt }) => useElapsedMs(active, startedAt),
      { initialProps: { active: true, startedAt: start } },
    )

    expect(result.current).toBe(0)
    act(() => {
      vi.advanceTimersByTime(350)
    })
    expect(result.current).toBeGreaterThanOrEqual(300)

    const frozen = result.current
    rerender({ active: false, startedAt: start })
    act(() => {
      vi.advanceTimersByTime(500)
    })
    expect(result.current).toBe(frozen)
  })

  it('resets elapsed time when startedAt changes and clears interval on unmount', () => {
    const clearSpy = vi.spyOn(window, 'clearInterval')
    const start1 = performance.now()
    const { result, rerender, unmount } = renderHook(
      ({ active, startedAt }) => useElapsedMs(active, startedAt),
      { initialProps: { active: true, startedAt: start1 } },
    )

    act(() => {
      vi.advanceTimersByTime(1200)
    })
    expect(result.current).toBeGreaterThanOrEqual(1200)

    const start2 = performance.now()
    rerender({ active: true, startedAt: start2 })
    expect(result.current).toBe(0)

    unmount()
    expect(clearSpy).toHaveBeenCalled()
    clearSpy.mockRestore()
  })
})
```

Create `frontend/src/features/chat/components/LatencyIndicator.test.tsx`:
```tsx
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
    const { rerender } = render(
      <StreamingLatencyIndicator startedAt={performance.now()} phase="processing" />,
    )
    expect(screen.getByRole('status')).toHaveTextContent(/Memproses…/)

    rerender(<StreamingLatencyIndicator startedAt={performance.now()} phase="generating" />)
    expect(screen.getByRole('status')).toHaveTextContent(/Menyusun jawaban…/)
  })

  it('toggles breakdown panel when stage latencies exist', async () => {
    const user = userEvent.setup()
    render(
      <BadgeHarness
        latency={{ retrieval: 210, generation: 3400, total: 3650 }}
      />,
    )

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && pnpm vitest run src/features/chat/hooks/useElapsedMs.test.ts src/features/chat/components/LatencyIndicator.test.tsx`
Expected: FAIL because both modules do not exist yet.

- [ ] **Step 3: Implement `useElapsedMs.ts` and `LatencyIndicator.tsx`**

- In `frontend/src/features/chat/hooks/useElapsedMs.ts`:
  - Hold `const [sample, setSample] = useState<{ origin: number | undefined; elapsed: number }>({ origin: startedAt, elapsed: 0 })`.
  - In `useEffect` depending on `[active, startedAt]`: if `!active` return early; otherwise capture `const origin = startedAt ?? performance.now()`, run `window.setInterval` every `100` ms calling `setSample({ origin: startedAt, elapsed: Math.max(0, performance.now() - origin) })`, and return `() => window.clearInterval(id)`.
  - Return `sample.origin === startedAt ? sample.elapsed : 0` (so changing `startedAt` resets to `0` immediately without synchronous `setState` in effects or impure render calls).
- In `frontend/src/features/chat/components/LatencyIndicator.tsx`:
  - Icons from `lucide-react`: `Timer` and `ChevronDown` (both `aria-hidden="true"`).
  - `StreamingLatencyIndicator`:
    - Uses `useElapsedMs(true, startedAt)`.
    - `phase === 'processing'`: renders `role="status"` `aria-label="Asisten memproses jawaban"` with spinning/pulsing subtle indicator + `Timer` + `Memproses…` + `<span className="tabular-nums">{formatLatency(elapsed)}</span>`.
    - `phase === 'generating'`: renders `role="status"` `aria-label="Asisten menyusun jawaban"` with `Timer` + `Menyusun jawaban…` + `<span className="tabular-nums">{formatLatency(elapsed)}</span>` in `text-xs text-muted-foreground`.
  - `LatencyBadge`:
    - Calls `buildLatencyBreakdown(latency, rewrittenQuery)`.
    - Formatted label: `const formatted = formatLatency(latency.total)`.
    - When `breakdown.length === 0`: renders `<span className="inline-flex items-center gap-1 text-xs text-muted-foreground tabular-nums">` with `Timer` + `{formatted}`.
    - When `breakdown.length > 0`: renders `<Button variant="ghost" size="sm" type="button" aria-expanded={open} aria-controls={panelId} aria-label={`Waktu proses ${formatted}`} onClick={onToggle}>` styled compactly (`h-7 gap-1 px-2 text-xs text-muted-foreground tabular-nums`) with `Timer`, `{formatted}`, and `ChevronDown` (rotates 180° when `open`).
  - `LatencyBreakdownPanel`:
    - Calls `buildLatencyBreakdown(latency, rewrittenQuery)`; returns `null` if empty.
    - Renders `<div id={id} className="w-full max-w-xs rounded-lg border bg-muted/40 px-3 py-2 text-xs">` containing a `<dl className="space-y-1">` where each item shows `dt` (`item.label`) on the left and `dd` (`formatLatency(item.ms)`, `tabular-nums`) on the right, with a subtle top border + `font-medium text-foreground` on the `total` row.

- [ ] **Step 4: Run tests and lint to verify they pass**

Run: `cd frontend && pnpm vitest run src/features/chat/hooks/useElapsedMs.test.ts src/features/chat/components/LatencyIndicator.test.tsx && pnpm lint`
Expected: PASS and zero ESLint errors/warnings.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/features/chat/hooks/useElapsedMs.ts frontend/src/features/chat/hooks/useElapsedMs.test.ts frontend/src/features/chat/components/LatencyIndicator.tsx frontend/src/features/chat/components/LatencyIndicator.test.tsx
git commit -m "feat(chat): add elapsed timer hook and latency indicator components"
```

---

### Task 3: Integrasi Indikator Latensi ke Halaman Chat (`types.ts`, `ChatPage.tsx`, `MessageBubble.tsx`)

**Files:**
- Modify: `frontend/src/features/chat/types.ts:23-55`
- Modify: `frontend/src/features/chat/ChatPage.tsx:43-53,96-187`
- Modify: `frontend/src/features/chat/components/MessageBubble.tsx:1-161`
- Modify: `frontend/src/features/chat/components/ChatThread.test.tsx:18-85`
- Modify: `frontend/src/features/chat/ChatPage.test.tsx:23-99`

**Interfaces:**
- Consumes:
  - From Task 1 (`@/lib/latency`): `MessageLatency`, `parseLatency`
  - From Task 2 (`@/features/chat/components/LatencyIndicator`): `StreamingLatencyIndicator`, `LatencyBadge`, `LatencyBreakdownPanel`
- Produces:
  - Updated `ChatMessage` in `frontend/src/features/chat/types.ts`:
    - adds `latency_ms?: MessageLatency | null`
    - adds `rewritten_query?: string | null`
    - adds `started_at?: number`
  - Updated `toChatMessages(messages: ServerMessage[]): ChatMessage[]` populating `latency_ms: parseLatency(message.latency_ms)` and `rewritten_query: message.rewritten_query ?? null`.

- [ ] **Step 1: Write the failing tests in `ChatThread.test.tsx` and `ChatPage.test.tsx`**

Add tests to `frontend/src/features/chat/components/ChatThread.test.tsx`:
```tsx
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
```

Extend `frontend/src/features/chat/ChatPage.test.tsx`:
- In the existing `streams the answer and shows its citation` test (`latency_ms: { total: 120 }`), assert `expect(screen.getByText('120 ms')).toBeInTheDocument()` and `expect(screen.queryByRole('button', { name: /Waktu proses/ })).not.toBeInTheDocument()`.
- Add two tests:
```tsx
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
              controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`))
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && pnpm vitest run src/features/chat/components/ChatThread.test.tsx src/features/chat/ChatPage.test.tsx`
Expected: FAIL because `ChatMessage`, `MessageBubble`, and `ChatPage` do not yet handle `latency_ms` or render `LatencyIndicator`.

- [ ] **Step 3: Implement changes in `types.ts`, `ChatPage.tsx`, and `MessageBubble.tsx`**

- `frontend/src/features/chat/types.ts`:
  - Import `parseLatency, type MessageLatency` from `@/lib/latency`.
  - Add optional fields `latency_ms?: MessageLatency | null`, `rewritten_query?: string | null`, and `started_at?: number` to `ChatMessage` (keeping them optional so any test/caller constructing a minimal `ChatMessage` remains type-compatible, while `toChatMessages` always fills `latency_ms` and `rewritten_query`).
  - In `toChatMessages`, set `latency_ms: parseLatency(message.latency_ms)` and `rewritten_query: message.rewritten_query ?? null`.
- `frontend/src/features/chat/ChatPage.tsx`:
  - Import `parseLatency` from `@/lib/latency`.
  - In `handleSend`, set `started_at: performance.now()`, `latency_ms: null`, `rewritten_query: null` on the streaming assistant placeholder.
  - In `onDone: ({ latencyMs }) => ...`: set `status: 'complete'`, `latency_ms: parseLatency(latencyMs)`, `started_at: undefined`.
  - In `onError`, `result.aborted`, `!settled`, and `catch`: clear `started_at: undefined` and keep `latency_ms: null`.
  - In the `sessionQuery.data` `useEffect`: when `loadedSession.current === sessionId` and `!streaming`, merge server-side `rewritten_query` and `latency_ms` (from `sessionQuery.data.messages`) into matching message IDs in `messages` without adding/removing/replacing rows (so post-stream refetch enriches multi-turn `rewritten_query` while never wiping local state if the query returned stale/empty mock data).
- `frontend/src/features/chat/components/MessageBubble.tsx`:
  - Remove `TypingIndicator`.
  - Import `useId` from `react` and `LatencyBadge`, `LatencyBreakdownPanel`, `StreamingLatencyIndicator` from `@/features/chat/components/LatencyIndicator`.
  - Inside `MessageBubble`, add `const [latencyOpen, setLatencyOpen] = useState(false)` and `const latencyPanelId = useId()`.
  - When `message.content.length === 0 && message.status === 'streaming'`, render `<StreamingLatencyIndicator startedAt={message.started_at} phase="processing" />`.
  - Right after the bubble card (still inside `min-w-0 flex-1 space-y-3`), when `message.status === 'streaming' && message.content.length > 0`, render `<StreamingLatencyIndicator startedAt={message.started_at} phase="generating" />`.
  - Inside `{canReact && (...)}`, keep 👍, 👎, Salin in a `flex flex-wrap items-center gap-1` row, and when `message.latency_ms` is present, render a subtle separator dot (`·`) + `<LatencyBadge ... />` at the end of that row, followed by `{latencyOpen && message.latency_ms && <LatencyBreakdownPanel ... />}` directly underneath the row.
  - Keep `MessageBubble.tsx` ≤ ±190 lines.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && pnpm vitest run src/features/chat/components/ChatThread.test.tsx src/features/chat/ChatPage.test.tsx`
Expected: PASS (all existing + new chat tests green).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/features/chat/types.ts frontend/src/features/chat/ChatPage.tsx frontend/src/features/chat/components/MessageBubble.tsx frontend/src/features/chat/components/ChatThread.test.tsx frontend/src/features/chat/ChatPage.test.tsx
git commit -m "feat(chat): display live processing timer and expandable latency breakdown"
```

---

### Task 4: Rincian Latensi di Drawer Admin (`ConversationDrawer.tsx`) & Verifikasi Akhir

**Files:**
- Modify: `frontend/src/features/conversations/components/ConversationDrawer.tsx:10-105`
- Modify: `frontend/src/features/conversations/ConversationsPage.test.tsx:88-118`

**Interfaces:**
- Consumes:
  - From Task 1 (`@/lib/latency`): `parseLatency`, `buildLatencyBreakdown`, `formatLatency`
- Produces:
  - Compact latency stage breakdown rendered in `ConversationDrawer` whenever stage details (`retrieval` / `generation`) are present, while preserving the existing `Latensi {latency} ms` badge.

- [ ] **Step 1: Write the failing test in `frontend/src/features/conversations/ConversationsPage.test.tsx`**

In the existing `opens the drawer with the question, answer and retrieval scores` test (whose fixture has `latency_ms: { total: 1200, retrieval: 300 }` and `rewritten_query: 'prosedur cuti akademik'`), add assertions:
```tsx
    expect(within(dialog).getByText('Latensi 1200 ms')).toBeInTheDocument()
    expect(within(dialog).getByText('Pencarian dokumen')).toBeInTheDocument()
    expect(within(dialog).getByText('300 ms')).toBeInTheDocument()
    expect(within(dialog).queryByText('Penulisan ulang query')).not.toBeInTheDocument()
```

And add a test for full stage breakdown:
```tsx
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && pnpm vitest run src/features/conversations/ConversationsPage.test.tsx`
Expected: FAIL because `ConversationDrawer` does not render stage breakdown yet.

- [ ] **Step 3: Update `frontend/src/features/conversations/components/ConversationDrawer.tsx`**

- Import `buildLatencyBreakdown`, `formatLatency`, `parseLatency` from `@/lib/latency`.
- Compute `const parsedLatency = detail ? parseLatency(detail.message.latency_ms) : null` and `const latencyBreakdown = parsedLatency ? buildLatencyBreakdown(parsedLatency, detail?.message.rewritten_query).filter((item) => item.key !== 'total') : []`.
- Keep the existing `<Badge variant="outline">{latency === null ? 'Latensi —' : `Latensi ${latency} ms`}</Badge>` unchanged.
- Directly below the badge strip, when `latencyBreakdown.length > 0`, render a compact metadata strip (`<dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">`) displaying each stage's `item.label` and `formatLatency(item.ms)` with `tabular-nums`.

- [ ] **Step 4: Run tests and full frontend quality gate**

Run:
```bash
cd frontend && pnpm lint && pnpm typecheck && pnpm test && pnpm build
```
Expected: All commands exit 0 with zero lint errors, zero TypeScript errors, all Vitest suites passing, and production Vite bundle succeeding.

Also confirm backend is untouched:
```bash
git diff --stat feat/TASK-05-semantic -- backend/
```
Expected: empty output (no backend changes).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/features/conversations/components/ConversationDrawer.tsx frontend/src/features/conversations/ConversationsPage.test.tsx
git commit -m "feat(admin): show latency stage breakdown in conversation drawer"
```
