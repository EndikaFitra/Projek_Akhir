import { createContext, useContext, useMemo } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

import type { Citation } from '@/features/chat/types'
import { documentTitle } from '@/features/chat/format'

interface MarkdownAnswerProps {
  content: string
  citations: Citation[]
  onCitationClick: (citation: Citation) => void
}

interface CitationContextValue {
  byNumber: Map<number, Citation>
  onCitationClick: (citation: Citation) => void
}

const CitationContext = createContext<CitationContextValue>({
  byNumber: new Map(),
  onCitationClick: () => undefined,
})

const CITATION_MARKER = /\[(\d+)\](?!\()/g

function MarkdownLink({ href, children }: React.ComponentProps<'a'>) {
  const { byNumber, onCitationClick } = useContext(CitationContext)
  if (href?.startsWith('#citation-')) {
    const n = Number(href.slice('#citation-'.length))
    const citation = byNumber.get(n)
    return (
      <button
        type="button"
        onClick={() => citation && onCitationClick(citation)}
        aria-label={`Lihat sumber ${n}`}
        title={citation ? documentTitle(citation) : `Sumber ${n}`}
        className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-primary/10 px-1 align-baseline text-[0.7rem] font-semibold text-primary transition-colors hover:bg-primary/20 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        {n}
      </button>
    )
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="font-medium text-primary underline underline-offset-2 hover:text-primary/80"
    >
      {children}
    </a>
  )
}

const MARKDOWN_COMPONENTS: Components = {
  a: MarkdownLink,
  p({ children }) {
    return <p className="leading-relaxed">{children}</p>
  },
  h1({ children }) {
    return <h1 className="font-heading text-lg font-semibold">{children}</h1>
  },
  h2({ children }) {
    return <h2 className="font-heading text-base font-semibold">{children}</h2>
  },
  h3({ children }) {
    return <h3 className="font-heading text-sm font-semibold">{children}</h3>
  },
  ul({ children }) {
    return <ul className="list-disc space-y-1 pl-5">{children}</ul>
  },
  ol({ children }) {
    return <ol className="list-decimal space-y-1 pl-5">{children}</ol>
  },
  li({ children }) {
    return <li className="leading-relaxed">{children}</li>
  },
  strong({ children }) {
    return <strong className="font-semibold">{children}</strong>
  },
  blockquote({ children }) {
    return (
      <blockquote className="border-l-2 border-border pl-3 text-muted-foreground italic">
        {children}
      </blockquote>
    )
  },
  code({ children }) {
    return <code className="font-mono text-[0.85em]">{children}</code>
  },
  pre({ children }) {
    return (
      <pre className="overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs">{children}</pre>
    )
  },
  table({ children }) {
    return (
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">{children}</table>
      </div>
    )
  },
  th({ children }) {
    return <th className="border-b px-2 py-1 text-left font-semibold">{children}</th>
  },
  td({ children }) {
    return <td className="border-b px-2 py-1 align-top">{children}</td>
  },
  hr() {
    return <hr className="border-border" />
  },
}

/** Markdown answer with `[n]` markers turned into clickable citation badges. */
export function MarkdownAnswer({ content, citations, onCitationClick }: MarkdownAnswerProps) {
  const ctx = useMemo(
    () => ({
      byNumber: new Map(citations.map((citation) => [citation.n, citation])),
      onCitationClick,
    }),
    [citations, onCitationClick],
  )
  const prepared = content.replace(
    CITATION_MARKER,
    (_match: string, n: string) => `[[${n}]](#citation-${n})`,
  )

  return (
    <CitationContext.Provider value={ctx}>
      <div className="space-y-3 text-sm text-foreground [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
          {prepared}
        </ReactMarkdown>
      </div>
    </CitationContext.Provider>
  )
}
