import { useCallback, useEffect, useRef, useState } from 'react'
import { api, getStoredToken, setStoredToken } from './api/client.js'
import AuditReportView from './components/AuditReportView.jsx'
import AuthPanel from './components/AuthPanel.jsx'
import GroundedQaPanel from './components/GroundedQaPanel.jsx'
import HistoryList from './components/HistoryList.jsx'
import UploadPanel from './components/UploadPanel.jsx'

const PAGE_SIZE = 10

/**
 * Root workspace component for DocuPulse.
 *
 * WHAT: Manages authentication state, document history pagination/search,
 * active document selection, file uploads, and RAG Q&A exchanges.
 * CONNECTION: Talks to the FastAPI backend via `api` (`./api/client.js`) and
 * passes state/callbacks down to `AuthPanel`, `UploadPanel`, `HistoryList`,
 * `AuditReportView`, and `GroundedQaPanel`.
 */
function App() {
  const [user, setUser] = useState(null)
  const [authChecked, setAuthChecked] = useState(false)
  const [authError, setAuthError] = useState('')
  const [documents, setDocuments] = useState([])
  const [totalDocuments, setTotalDocuments] = useState(0)
  const [skip, setSkip] = useState(0)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedDocument, setSelectedDocument] = useState(null)
  const [selectedDocumentId, setSelectedDocumentId] = useState(null)
  const [qaHistory, setQaHistory] = useState([])
  const [isLoadingHistory, setIsLoadingHistory] = useState(false)
  const [isLoadingDocument, setIsLoadingDocument] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [isAsking, setIsAsking] = useState(false)
  const [deletingDocumentId, setDeletingDocumentId] = useState(null)
  const [error, setError] = useState('')
  const [apiStatus, setApiStatus] = useState('checking')
  const [modelName, setModelName] = useState('')

  // Monotonic counter preventing stale async responses from overwriting a newer
  // document selection if the user clicks two documents in quick succession.
  const selectRequestRef = useRef(0)

  const refreshHistory = useCallback(async (nextSkip, nextQuery) => {
    setIsLoadingHistory(true)
    try {
      const history = await api.listDocuments({ skip: nextSkip, limit: PAGE_SIZE, q: nextQuery })
      setDocuments(history.items)
      setTotalDocuments(history.total)
      setSkip(history.skip)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setIsLoadingHistory(false)
    }
  }, [])

  // On initial mount, check backend health and restore any saved JWT session.
  useEffect(() => {
    api.health()
      .then((health) => {
        setApiStatus(health.status === 'ok' ? 'online' : 'offline')
        setModelName(health.configured_model)
      })
      .catch(() => setApiStatus('offline'))

    if (!getStoredToken()) {
      setAuthChecked(true)
      return
    }

    api.me()
      .then((profile) => setUser(profile))
      .catch(() => setStoredToken(''))
      .finally(() => setAuthChecked(true))
  }, [])

  // Reload document history from page 1 whenever the user logs in or changes search.
  useEffect(() => {
    if (!user) return
    refreshHistory(0, searchQuery)
  }, [user, searchQuery, refreshHistory])

  async function handleAuthenticate(mode, payload) {
    setAuthError('')
    try {
      const res = mode === 'register'
        ? await api.register(payload)
        : await api.login(payload)
      setStoredToken(res.access_token)
      setUser(res.user)
    } catch (err) {
      setAuthError(err.message)
    }
  }

  function handleLogout() {
    setStoredToken('')
    setUser(null)
    setDocuments([])
    setSelectedDocument(null)
    setSelectedDocumentId(null)
    setQaHistory([])
  }

  async function handleUpload(file) {
    setError('')
    setIsUploading(true)
    try {
      const audit = await api.auditDocument(file)
      setSelectedDocument(audit)
      setSelectedDocumentId(audit.document_id)
      setQaHistory([])
      await refreshHistory(0, searchQuery)
      return true
    } catch (requestError) {
      setError(requestError.message)
      return false
    } finally {
      setIsUploading(false)
    }
  }

  async function handleSelectDocument(documentId) {
    const requestId = ++selectRequestRef.current
    setSelectedDocumentId(documentId)
    setSelectedDocument(null)
    setQaHistory([])
    setError('')
    setIsLoadingDocument(true)
    try {
      const [document, qa] = await Promise.all([
        api.getDocument(documentId),
        api.getQaHistory(documentId),
      ])
      if (selectRequestRef.current === requestId) {
        setSelectedDocument(document)
        setQaHistory(qa)
      }
    } catch (requestError) {
      if (selectRequestRef.current === requestId) {
        setError(requestError.message)
      }
    } finally {
      if (selectRequestRef.current === requestId) {
        setIsLoadingDocument(false)
      }
    }
  }

  async function handleDeleteDocument(documentId) {
    setError('')
    setDeletingDocumentId(documentId)
    try {
      await api.deleteDocument(documentId)
      if (selectedDocumentId === documentId) {
        setSelectedDocument(null)
        setSelectedDocumentId(null)
        setQaHistory([])
      }
      // Step back one page if the user just deleted the last item on the current page.
      const nextSkip = documents.length === 1 && skip > 0 ? Math.max(0, skip - PAGE_SIZE) : skip
      await refreshHistory(nextSkip, searchQuery)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setDeletingDocumentId(null)
    }
  }

  async function handleAskQuestion(question) {
    setError('')
    setIsAsking(true)
    try {
      const result = await api.askQuestion(selectedDocumentId, question)
      setQaHistory((prev) => [...prev, result])
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setIsAsking(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between px-5 py-4 sm:px-8">
          <a className="flex items-center gap-3" href="/" aria-label="DocuPulse home">
            <span className="grid size-10 place-items-center rounded-xl bg-indigo-600 text-lg font-bold text-white shadow-sm">
              D
            </span>
            <span>
              <span className="block text-lg font-semibold tracking-tight">DocuPulse</span>
              <span className="block text-xs text-slate-500">Advanced RAG Document Intelligence</span>
            </span>
          </a>
          <div className="flex items-center gap-4 text-sm">
            <div className="flex items-center gap-2">
              <span
                className={`size-2.5 rounded-full ${
                  apiStatus === 'online'
                    ? 'bg-emerald-500'
                    : apiStatus === 'offline'
                      ? 'bg-rose-500'
                      : 'animate-pulse bg-amber-400'
                }`}
              />
              <span className="hidden text-slate-600 sm:inline">
                {apiStatus === 'online'
                  ? `API online${modelName ? ` · ${modelName}` : ''}`
                  : apiStatus === 'offline'
                    ? 'API unavailable'
                    : 'Connecting…'}
              </span>
            </div>
            {user && (
              <div className="flex items-center gap-3 border-l border-slate-200 pl-4">
                <span className="hidden text-xs font-medium text-slate-600 sm:inline">
                  {user.full_name}
                </span>
                <button
                  className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  onClick={handleLogout}
                  type="button"
                >
                  Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {!authChecked ? (
        <div className="p-12 text-center text-sm text-slate-500">Loading workspace…</div>
      ) : !user ? (
        <main className="px-4 pb-12">
          <AuthPanel error={authError} onAuthenticate={handleAuthenticate} />
        </main>
      ) : (
        <main className="mx-auto grid max-w-[1440px] gap-6 px-5 py-7 sm:px-8 lg:grid-cols-[320px_minmax(0,1fr)]">
          <aside className="space-y-5">
            <UploadPanel isUploading={isUploading} onUpload={handleUpload} />
            <HistoryList
              deletingDocumentId={deletingDocumentId}
              documents={documents}
              isLoading={isLoadingHistory}
              limit={PAGE_SIZE}
              onDelete={handleDeleteDocument}
              onPageChange={(nextSkip) => refreshHistory(nextSkip, searchQuery)}
              onRefresh={() => refreshHistory(skip, searchQuery)}
              onSearchChange={setSearchQuery}
              onSelect={handleSelectDocument}
              searchQuery={searchQuery}
              selectedDocumentId={selectedDocumentId}
              skip={skip}
              total={totalDocuments}
            />
          </aside>

          <section className="min-w-0 space-y-5">
            {error && (
              <div
                className="flex items-start justify-between gap-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
                role="alert"
              >
                <span>{error}</span>
                <button
                  className="font-semibold text-rose-700 hover:text-rose-900"
                  onClick={() => setError('')}
                  type="button"
                  aria-label="Dismiss error"
                >
                  ×
                </button>
              </div>
            )}

            {isLoadingDocument ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
                <div className="h-6 w-48 animate-pulse rounded bg-slate-100" />
                <div className="mt-5 h-24 animate-pulse rounded bg-slate-100" />
              </div>
            ) : (
              <AuditReportView
                document={selectedDocument}
                onExport={api.downloadReport}
              />
            )}

            <GroundedQaPanel
              key={selectedDocumentId ?? 'empty'}
              documentId={selectedDocumentId}
              history={qaHistory}
              isAsking={isAsking}
              onAsk={handleAskQuestion}
            />
          </section>
        </main>
      )}
    </div>
  )
}

export default App
