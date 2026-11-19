import { useRef, useState } from 'react'

const ALLOWED_EXTENSIONS = ['.pdf', '.md', '.txt']
const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024

function formatFileSize(bytes) {
  if (!bytes) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function validateFile(candidate) {
  if (!candidate) return ''
  const lower = candidate.name.toLowerCase()
  const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))
  if (!hasValidExt) {
    return `Unsupported file type. Please choose a ${ALLOWED_EXTENSIONS.join(', ')} file.`
  }
  if (candidate.size === 0) {
    return 'The selected file is empty.'
  }
  if (candidate.size > MAX_FILE_SIZE_BYTES) {
    return 'File exceeds the 10 MB upload limit.'
  }
  return ''
}

function UploadPanel({ isUploading, onUpload }) {
  const [file, setFile] = useState(null)
  const [validationError, setValidationError] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const inputRef = useRef(null)

  function handleSelectFile(candidate) {
    if (!candidate) {
      setFile(null)
      setValidationError('')
      return
    }
    const err = validateFile(candidate)
    if (err) {
      setValidationError(err)
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
      return
    }
    setValidationError('')
    setFile(candidate)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!file || isUploading || validationError) return

    const uploaded = await onUpload(file)
    if (uploaded) {
      setFile(null)
      setValidationError('')
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  function handleDrop(event) {
    event.preventDefault()
    setIsDragging(false)
    const droppedFile = event.dataTransfer?.files?.[0]
    handleSelectFile(droppedFile ?? null)
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h1 className="text-base font-semibold">New document audit</h1>
        <p className="mt-1 text-sm leading-5 text-slate-500">
          Upload a document to index RAG chunks, identify risks, and ask cited questions.
        </p>
      </div>

      <form className="space-y-4" onSubmit={handleSubmit}>
        <label
          className={`flex min-h-36 cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-4 py-5 text-center transition ${
            isDragging
              ? 'border-indigo-500 bg-indigo-50'
              : 'border-slate-300 bg-slate-50 hover:border-indigo-400 hover:bg-indigo-50/50'
          }`}
          htmlFor="document-file"
          onDragLeave={() => setIsDragging(false)}
          onDragOver={(event) => {
            event.preventDefault()
            setIsDragging(true)
          }}
          onDrop={handleDrop}
        >
          <span className="mb-3 grid size-10 place-items-center rounded-full bg-white text-indigo-600 shadow-sm">
            <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M5 14v5h14v-5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <span className="max-w-full truncate text-sm font-medium text-slate-800">
            {file ? file.name : 'Choose or drop a file to upload'}
          </span>
          <span className="mt-1 text-xs text-slate-500">
            {file ? formatFileSize(file.size) : 'PDF, Markdown, or plain text (max 10 MB)'}
          </span>
          <input
            ref={inputRef}
            accept=".pdf,.md,.txt,application/pdf,text/markdown,text/plain"
            className="sr-only"
            id="document-file"
            onChange={(event) => handleSelectFile(event.target.files?.[0] ?? null)}
            type="file"
          />
        </label>

        {validationError && (
          <p className="text-xs font-medium text-rose-600" role="alert">
            {validationError}
          </p>
        )}

        <button
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          disabled={!file || isUploading || Boolean(validationError)}
          type="submit"
        >
          {isUploading ? (
            <>
              <span className="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              Indexing & auditing…
            </>
          ) : (
            'Run audit & index'
          )}
        </button>
      </form>
    </section>
  )
}

export default UploadPanel
