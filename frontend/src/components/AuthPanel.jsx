import { useState } from 'react'

function AuthPanel({ onAuthenticate, error }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    if (isSubmitting) return
    setIsSubmitting(true)
    try {
      await onAuthenticate(mode, {
        email: email.trim(),
        password,
        ...(mode === 'register' ? { full_name: fullName.trim() } : {}),
      })
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="mx-auto mt-12 max-w-md rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
      <div className="mb-6 text-center">
        <span className="mx-auto grid size-12 place-items-center rounded-xl bg-indigo-600 text-lg font-bold text-white shadow-sm">
          D
        </span>
        <h1 className="mt-4 text-xl font-semibold text-slate-900">
          {mode === 'login' ? 'Sign in to DocuPulse' : 'Create your DocuPulse account'}
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Tenant-isolated AI document auditing & hybrid RAG Q&A
        </p>
      </div>

      {error && (
        <div
          className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
          role="alert"
        >
          {error}
        </div>
      )}

      <form className="space-y-4" onSubmit={handleSubmit}>
        {mode === 'register' && (
          <div>
            <label className="block text-xs font-medium text-slate-700" htmlFor="auth-name">
              Full name
            </label>
            <input
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
              id="auth-name"
              minLength={2}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Alex Rivera"
              required
              value={fullName}
            />
          </div>
        )}

        <div>
          <label className="block text-xs font-medium text-slate-700" htmlFor="auth-email">
            Work email
          </label>
          <input
            className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
            id="auth-email"
            onChange={(e) => setEmail(e.target.value)}
            placeholder="alex@company.com"
            required
            type="email"
            value={email}
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-700" htmlFor="auth-password">
            Password
          </label>
          <input
            className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
            id="auth-password"
            minLength={8}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimum 8 characters"
            required
            type="password"
            value={password}
          />
        </div>

        <button
          className="w-full rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting
            ? 'Please wait…'
            : mode === 'login'
              ? 'Sign in'
              : 'Create account'}
        </button>
      </form>

      <div className="mt-5 text-center text-sm text-slate-500">
        {mode === 'login' ? (
          <>
            Need an account?{' '}
            <button
              className="font-semibold text-indigo-600 hover:text-indigo-700"
              onClick={() => setMode('register')}
              type="button"
            >
              Register
            </button>
          </>
        ) : (
          <>
            Already have an account?{' '}
            <button
              className="font-semibold text-indigo-600 hover:text-indigo-700"
              onClick={() => setMode('login')}
              type="button"
            >
              Sign in
            </button>
          </>
        )}
      </div>
    </div>
  )
}

export default AuthPanel
