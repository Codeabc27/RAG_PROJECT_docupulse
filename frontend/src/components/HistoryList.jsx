import { useState } from 'react'

function formatDate(value) {
  if (!value) return 'Recently added'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? 'Recently added'
    : new Intl.DateTimeFormat(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      }).format(date)
}

function HistoryList({
  documents,
  total = 0,
  skip = 0,
  limit = 10,
  searchQuery = '',
  isLoading,
  selectedDocumentId,
  deletingDocumentId,
  onSearchChange,
  onRefresh,
  onSelect,
  onDelete,
  onPageChange,
}) {
  const [confirmTarget, setConfirmTarget] = useState(null)
  const hasPrev = skip > 0
  const hasNext = skip + documents.length < total

  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-100 px-5 py-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold">Recent audits</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {total} {total === 1 ? 'document' : 'documents'}
            </p>
          </div>
          <button
            aria-label="Refresh audit history"
            className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            onClick={onRefresh}
            type="button"
          >
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <path d="M20 7v5h-5M4 17v-5h5m10-1a7 7 0 0 0-12-4L4 12m16 0-3 5a7 7 0 0 1-12-4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>

        {onSearchChange && (
          <input
            aria-label="Search audited documents"
            className="mt-3 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs outline-none placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Filter by filename or type…"
            type="search"
            value={searchQuery}
          />
        )}
      </div>

      {isLoading ? (
        <div className="space-y-3 p-4" aria-label="Loading audit history">
          {[0, 1, 2].map((item) => (
            <div className="h-16 animate-pulse rounded-xl bg-slate-100" key={item} />
          ))}
        </div>
      ) : documents.length === 0 ? (
        <div className="px-5 py-9 text-center">
          <p className="text-sm font-medium text-slate-700">No audits found</p>
          <p className="mt-1 text-xs text-slate-500">
            {searchQuery ? 'Try clearing your search filter.' : 'Your uploaded documents will appear here.'}
          </p>
        </div>
      ) : (
        <>
          <ul className="max-h-[440px] space-y-1 overflow-y-auto p-2">
            {documents.map((document) => {
              const selected = document.document_id === selectedDocumentId
              const isDeleting = deletingDocumentId === document.document_id
              return (
                <li
                  className={`flex items-start gap-1 rounded-xl transition ${
                    selected
                      ? 'bg-indigo-50 ring-1 ring-inset ring-indigo-100'
                      : 'hover:bg-slate-50'
                  }`}
                  key={document.document_id}
                >
                  <button
                    aria-pressed={selected}
                    className="min-w-0 flex-1 px-3 py-3 text-left"
                    onClick={() => onSelect(document.document_id)}
                    type="button"
                  >
                    <span className="flex items-center gap-3">
                      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-600">
                        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                          <path d="M7 3.75h7l4 4V20a.25.25 0 0 1-.25.25h-10.5A.25.25 0 0 1 7 20V4a.25.25 0 0 1 .25-.25ZM14 4v4h4M10 13h5m-5 3h5" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-slate-800">
                          {document.filename}
                        </span>
                        <span className="mt-0.5 block text-xs text-slate-500">
                          {document.document_type} · {formatDate(document.created_at)}
                        </span>
                      </span>
                      {selected && <span className="size-2 shrink-0 rounded-full bg-indigo-600" />}
                    </span>
                    <span className="mt-2 flex gap-3 pl-12 text-[11px] text-slate-500">
                      <span>{document.page_count} {document.page_count === 1 ? 'page' : 'pages'}</span>
                      <span>{document.chunk_count} chunks</span>
                    </span>
                  </button>
                  {onDelete && (
                    <button
                      aria-label={`Delete ${document.filename}`}
                      className="mr-2 mt-3 grid size-7 shrink-0 place-items-center rounded-lg text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                      disabled={isDeleting}
                      onClick={() => setConfirmTarget(document)}
                      title="Delete audit"
                      type="button"
                    >
                      <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                        <path d="M4 7h16m-10 4v6m4-6v6M9 7V4h6v3m-8 0 1 13h8l1-13" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </button>
                  )}
                </li>
              )
            })}
          </ul>
          {total > limit && onPageChange && (
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
              <span>
                {skip + 1}–{skip + documents.length} of {total}
              </span>
              <div className="flex gap-1.5">
                <button
                  className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  disabled={!hasPrev}
                  onClick={() => onPageChange(Math.max(0, skip - limit))}
                  type="button"
                >
                  Prev
                </button>
                <button
                  className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  disabled={!hasNext}
                  onClick={() => onPageChange(skip + limit)}
                  type="button"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {confirmTarget && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-slate-900/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-delete-title"
        >
          <div className="w-full max-w-sm rounded-2xl bg-white p-5 shadow-xl">
            <h3 className="text-base font-semibold text-slate-900" id="confirm-delete-title">
              Delete document?
            </h3>
            <p className="mt-2 text-sm text-slate-600">
              Permanently remove <strong>{confirmTarget.filename}</strong>, its indexed chunks, and Q&A history. This cannot be undone.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                className="rounded-xl border border-slate-200 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                onClick={() => setConfirmTarget(null)}
                type="button"
              >
                Cancel
              </button>
              <button
                className="rounded-xl bg-rose-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-rose-700"
                onClick={() => {
                  const id = confirmTarget.document_id
                  setConfirmTarget(null)
                  onDelete(id)
                }}
                type="button"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

export default HistoryList
