const severityStyles = {
  high: 'border-rose-200 bg-rose-50 text-rose-700',
  medium: 'border-amber-200 bg-amber-50 text-amber-800',
  low: 'border-emerald-200 bg-emerald-50 text-emerald-700',
}

function Metric({ label, value }) {
  return (
    <div className="rounded-xl bg-slate-50 px-4 py-3">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-sm font-semibold text-slate-800">{value}</p>
    </div>
  )
}

function AuditReportView({ document, onExport }) {
  if (!document) {
    return (
      <section className="grid min-h-[380px] place-items-center rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
        <div className="max-w-sm">
          <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-indigo-50 text-indigo-600">
            <svg viewBox="0 0 24 24" className="size-7" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
              <path d="M7 3.75h7l4 4V20a.25.25 0 0 1-.25.25h-10.5A.25.25 0 0 1 7 20V4a.25.25 0 0 1 .25-.25ZM14 4v4h4M10 13h5m-5 3h5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <h2 className="mt-5 text-lg font-semibold">Your RAG audit workspace</h2>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            Upload a document to index hybrid RAG chunks, review compliance risks, and ask page-cited questions.
          </p>
        </div>
      </section>
    )
  }

  const { report, usage } = document

  return (
    <article className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <header className="border-b border-slate-100 px-5 py-5 sm:px-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-indigo-600">
              Document audit
            </p>
            <h2 className="mt-1 truncate text-xl font-semibold tracking-tight text-slate-900">
              {document.filename}
            </h2>
            <p className="mt-1 text-sm text-slate-500">{report.document_type}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {onExport && (
              <>
                <button
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  onClick={() => onExport(document.document_id, 'markdown', document.filename)}
                  type="button"
                >
                  Export MD
                </button>
                <button
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  onClick={() => onExport(document.document_id, 'json', document.filename)}
                  type="button"
                >
                  Export JSON
                </button>
              </>
            )}
            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
              Audit complete
            </span>
          </div>
        </div>
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Metric label="Pages" value={document.page_count} />
          <Metric label="RAG chunks" value={document.chunk_count ?? 0} />
          <Metric label="Tokens" value={usage.total_tokens.toLocaleString()} />
          <Metric label="Latency" value={`${usage.latency_ms} ms`} />
          <Metric label="Model" value={usage.model} />
        </div>
      </header>

      <div className="space-y-7 px-5 py-6 sm:px-7">
        <section>
          <h3 className="text-sm font-semibold text-slate-900">Executive summary</h3>
          <p className="mt-2 text-sm leading-6 text-slate-600">{report.executive_summary}</p>
        </section>

        <section>
          <h3 className="text-sm font-semibold text-slate-900">Risk flags</h3>
          {report.risk_flags.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No specific risks were flagged.</p>
          ) : (
            <ul className="mt-3 space-y-3">
              {report.risk_flags.map((risk, index) => (
                <li className="rounded-xl border border-slate-200 p-4" key={`${risk.category}-${index}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${severityStyles[risk.severity] ?? severityStyles.low}`}>
                      {risk.severity}
                    </span>
                    <span className="text-sm font-semibold text-slate-800">{risk.category}</span>
                    {risk.verified === false && (
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">
                        Quote unverified
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-sm leading-5 text-slate-600">{risk.description}</p>
                  {risk.quote && (
                    <blockquote className="mt-3 border-l-2 border-indigo-300 pl-3 text-sm italic text-slate-500">
                      “{risk.quote}”
                    </blockquote>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="grid gap-6 sm:grid-cols-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Key obligations</h3>
            {report.key_obligations.length ? (
              <ul className="mt-3 space-y-2">
                {report.key_obligations.map((obligation, index) => (
                  <li className="flex gap-2 text-sm leading-5 text-slate-600" key={`${obligation}-${index}`}>
                    <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-indigo-500" />
                    {obligation}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-slate-500">No key obligations identified.</p>
            )}
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Missing clauses</h3>
            {report.missing_clauses.length ? (
              <ul className="mt-3 space-y-2">
                {report.missing_clauses.map((clause, index) => (
                  <li className="flex gap-2 text-sm leading-5 text-slate-600" key={`${clause}-${index}`}>
                    <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-amber-500" />
                    {clause}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-slate-500">No missing clauses identified.</p>
            )}
          </div>
        </section>
      </div>
    </article>
  )
}

export default AuditReportView
