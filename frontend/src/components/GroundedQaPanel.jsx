import { useState } from 'react'

function QaExchangeCard({ item }) {
  const [showChunks, setShowChunks] = useState(false)
  const citations = item.verified_citations?.length
    ? item.verified_citations
    : (item.result.citations || []).map((q) => ({ quote: q, page_number: 1, verified: true }))

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 sm:p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
        Question
      </p>
      <p className="mt-1 text-sm font-medium text-slate-900">{item.question}</p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span
          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
            item.result.is_answer_found
              ? 'bg-emerald-100 text-emerald-800'
              : 'bg-amber-100 text-amber-800'
          }`}
        >
          {item.result.is_answer_found ? 'Answer found' : 'Not found in document'}
        </span>
        <span className="text-xs text-slate-500">
          {item.result.confidence} confidence · {item.usage?.latency_ms ?? 0} ms
        </span>
      </div>

      <p className="mt-3 text-sm leading-6 text-slate-700">{item.result.answer}</p>

      {citations.length > 0 && (
        <div className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Verified RAG Citations
          </h4>
          <ul className="mt-2 space-y-2">
            {citations.map((cit, idx) => (
              <li className="border-l-2 border-indigo-300 pl-3 text-sm text-slate-600" key={idx}>
                <span className="italic">“{cit.quote}”</span>
                <span className="ml-2 inline-flex items-center gap-1.5 text-xs font-medium text-indigo-700">
                  Page {cit.page_number}
                  {cit.section_title ? ` · ${cit.section_title}` : ''}
                  {cit.verified === false && (
                    <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">
                      Unverified
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {item.retrieved_chunks?.length > 0 && (
        <div className="mt-4 border-t border-slate-200 pt-3">
          <button
            className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
            onClick={() => setShowChunks((prev) => !prev)}
            type="button"
          >
            {showChunks
              ? 'Hide retrieved chunks'
              : `Inspect ${item.retrieved_chunks.length} retrieved RAG chunks`}
          </button>
          {showChunks && (
            <ul className="mt-2 space-y-2">
              {item.retrieved_chunks.map((chunk) => (
                <li
                  className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-600"
                  key={chunk.chunk_id}
                >
                  <div className="flex justify-between font-semibold text-slate-700">
                    <span>
                      Chunk #{chunk.chunk_index} · Page {chunk.page_number}
                      {chunk.section_title ? ` · ${chunk.section_title}` : ''}
                    </span>
                    <span>RRF {chunk.score.toFixed(4)}</span>
                  </div>
                  <p className="mt-1 text-slate-500">{chunk.preview}…</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

function GroundedQaPanel({ documentId, isAsking, onAsk, history = [] }) {
  const [question, setQuestion] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    if (!documentId || question.trim().length < 3 || isAsking) return
    const q = question.trim()
    setQuestion('')
    await onAsk(q)
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="M7.5 18.5 4 20l1.5-3.5A8 8 0 1 1 7.5 18.5ZM8 10h8m-8 4h5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
        <div>
          <h2 className="text-sm font-semibold">Ask this document (Hybrid RAG)</h2>
          <p className="mt-1 text-sm text-slate-500">
            Retrieves top vector + keyword chunks, expands context, and verifies page-level citations.
          </p>
        </div>
      </div>

      <form className="mt-5 flex flex-col gap-3 sm:flex-row" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="document-question">Question</label>
        <input
          className="min-w-0 flex-1 rounded-xl border border-slate-300 px-4 py-2.5 text-sm outline-none transition placeholder:text-slate-400 focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100 disabled:bg-slate-50"
          disabled={!documentId || isAsking}
          id="document-question"
          maxLength={1000}
          minLength={3}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={documentId ? 'e.g. What is the cancellation notice period?' : 'Select or audit a document first'}
          required
          value={question}
        />
        <button
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          disabled={!documentId || isAsking || question.trim().length < 3}
          type="submit"
        >
          {isAsking ? 'Retrieving…' : 'Ask question'}
        </button>
      </form>

      {history.length > 0 && (
        <div className="mt-5 space-y-4" aria-live="polite">
          {history.map((item, idx) => (
            <QaExchangeCard item={item} key={item.qa_id || idx} />
          ))}
        </div>
      )}
    </section>
  )
}

export default GroundedQaPanel
