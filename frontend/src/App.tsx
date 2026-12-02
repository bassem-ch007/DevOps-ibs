import { useRef, useState } from 'react'
import './App.css'

type View = 'login' | 'register' | 'workspace'
type RenderType = 'course' | 'discussion'

const MAX_FILE_SIZE = 24_000_000
const ACCEPTED_EXTENSIONS = ['mp3', 'wav', 'm4a', 'flac']

function Workspace({ onLogout }: { onLogout: () => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [renderType, setRenderType] = useState<RenderType>('course')
  const [dragActive, setDragActive] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [error, setError] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)

  function selectFile(candidate?: File) {
    if (!candidate) return

    const extension = candidate.name.split('.').pop()?.toLowerCase()

    if (!extension || !ACCEPTED_EXTENSIONS.includes(extension)) {
      setError('Unsupported format. Choose an MP3, WAV, M4A, or FLAC file.')
      setFile(null)
      setSubmitted(false)
      return
    }

    if (candidate.size > MAX_FILE_SIZE) {
      setError('This file exceeds the 24 MB upload limit.')
      setFile(null)
      setSubmitted(false)
      return
    }

    setError('')
    setFile(candidate)
    setSubmitted(false)
  }

  function formatSize(bytes: number) {
    return bytes < 1_000_000
      ? `${(bytes / 1_000).toFixed(0)} KB`
      : `${(bytes / 1_000_000).toFixed(2)} MB`
  }

  return (
    <main className="workspace-page">
      <aside className="workspace-sidebar">
        <a className="brand workspace-brand" href="#" onClick={(event) => event.preventDefault()}>
          <span className="brand-mark">D</span>
          <span>DEVOPS<span className="brand-light">.IBS</span></span>
        </a>

        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Workspace navigation">
          <a className="sidebar-link active" href="#upload">
            <span className="nav-icon">⌂</span>
            Overview
          </a>
          <a className="sidebar-link" href="#activity">
            <span className="nav-icon">◷</span>
            Recent activity
          </a>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-help">
            <span className="help-icon">✳</span>
            <strong>Need a hand?</strong>
            <p>Your documents are delivered directly to your account email.</p>
          </div>
          <div className="sidebar-profile">
            <div className="avatar">U</div>
            <div className="profile-details">
              <strong>Your workspace</strong>
              <span>Signed-in preview</span>
            </div>
            <button className="logout-button" onClick={onLogout} title="Sign out">
              <span aria-hidden="true">↪</span>
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </aside>

      <section className="workspace-main">
        <header className="workspace-topbar">
          <div className="breadcrumb">Workspace <span>/</span> Overview</div>
          <div className="topbar-user">
            <span className="online-indicator" />
            LOCAL PREVIEW
            <div className="avatar small-avatar">U</div>
            <button className="mobile-logout-button" onClick={onLogout}>
              Sign out
            </button>
          </div>
        </header>

        <div className="workspace-content">
          <section className="welcome-section">
            <div>
              <div className="workspace-eyebrow">YOUR PERSONAL AUDIO WORKSPACE</div>
              <h1>Good to have you <span className="gradient-text">back.</span></h1>
              <p>Turn your audio into something you can work with.</p>
            </div>
            <div className="welcome-decoration" aria-hidden="true">
              <span>◌</span><span>◌</span><span>◌</span>
            </div>
          </section>

          <section className="upload-card" id="upload">
            <div className="section-heading">
              <div>
                <div className="section-kicker">NEW DOCUMENT</div>
                <h2>Start with your audio</h2>
                <p>Upload a recording and choose how you'd like it structured.</p>
              </div>
              <span className="step-indicator">STEP 01 <span>—</span> 02</span>
            </div>

            <div
              className={`dropzone ${dragActive ? 'dropzone-active' : ''} ${file ? 'dropzone-filled' : ''}`}
              role="button"
              tabIndex={0}
              aria-label={file ? `Selected file: ${file.name}. Click to choose another file.` : 'Choose an audio file or drop one here'}
              onClick={(event) => {
                if (event.target !== fileInputRef.current) {
                  fileInputRef.current?.click()
                }
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  fileInputRef.current?.click()
                }
              }}
              onDragOver={(event) => {
                event.preventDefault()
                setDragActive(true)
              }}
              onDragLeave={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                  setDragActive(false)
                }
              }}
              onDrop={(event) => {
                event.preventDefault()
                setDragActive(false)
                selectFile(event.dataTransfer.files[0])
              }}
            >
              <input
                ref={fileInputRef}
                id="audio-file"
                className="file-input"
                type="file"
                accept=".mp3,.wav,.m4a,.flac,audio/mpeg,audio/wav,audio/mp4,audio/flac"
                onChange={(event) => {
                  const selectedFile = event.target.files?.[0]
                  event.target.value = ''
                  selectFile(selectedFile)
                }}
              />
              {file ? (
                <>
                  <div className="file-symbol">♫</div>
                  <div className="dropzone-title">{file.name}</div>
                  <div className="dropzone-subtitle">{formatSize(file.size)} · Ready to prepare</div>
                  <span className="browse-link">Choose another file</span>
                  <button
                    type="button"
                    className="remove-file-button"
                    onClick={(event) => {
                      event.stopPropagation()
                      setFile(null)
                      setError('')
                      setSubmitted(false)
                    }}
                  >
                    Remove file
                  </button>
                </>
              ) : (
                <>
                  <div className="upload-symbol">
                    <span>↑</span>
                  </div>
                  <div className="dropzone-title">Drop your audio file here</div>
                  <div className="dropzone-subtitle">or <span className="browse-link">browse files</span> from your device</div>
                  <div className="file-requirements">
                    <span>MP3</span><span>WAV</span><span>M4A</span><span>FLAC</span>
                    <i />
                    MAX 24 MB
                  </div>
                </>
              )}
            </div>

            {error && <div className="upload-error" role="alert">! {error}</div>}

            <div className="render-choice">
              <div className="choice-heading">
                <div>
                  <h3>What are you working with?</h3>
                  <p>Choose the format that best describes your recording.</p>
                </div>
                <span className="optional-tag">REQUIRED</span>
              </div>

              <div className="render-options">
                <button
                  type="button"
                  className={`render-option ${renderType === 'course' ? 'selected' : ''}`}
                  onClick={() => setRenderType('course')}
                  aria-pressed={renderType === 'course'}
                >
                  <span className="option-icon">▤</span>
                  <span className="option-copy">
                    <strong>Course</strong>
                    <small>Lectures, lessons and educational content</small>
                  </span>
                  <span className="option-radio" />
                </button>
                <button
                  type="button"
                  className={`render-option ${renderType === 'discussion' ? 'selected' : ''}`}
                  onClick={() => setRenderType('discussion')}
                  aria-pressed={renderType === 'discussion'}
                >
                  <span className="option-icon">◉</span>
                  <span className="option-copy">
                    <strong>Discussion</strong>
                    <small>Meetings, conversations and group discussions</small>
                  </span>
                  <span className="option-radio" />
                </button>
              </div>
            </div>

            <div className="upload-actions">
              <div className="privacy-hint"><span>◇</span> Your document will be sent to your account email.</div>
              <button
                className="submit-button prepare-button"
                type="button"
                disabled={!file}
                onClick={() => setSubmitted(true)}
              >
                <span>{submitted ? 'Preview submitted' : 'Prepare document'}</span>
                <span className="button-arrow">↗</span>
              </button>
            </div>

            {submitted && (
              <div className="mock-confirmation" role="status">
                <span className="confirmation-icon">✓</span>
                <div>
                  <strong>Preview submission created</strong>
                  <p>This is a visual demo. No file has been uploaded and no job was created.</p>
                </div>
              </div>
            )}
          </section>

          <section className="activity-section" id="activity">
            <div className="activity-heading">
              <div>
                <div className="section-kicker">YOUR WORKSPACE</div>
                <h2>Recent activity</h2>
              </div>
              <span className="demo-label">SAMPLE DATA</span>
            </div>

            <div className="activity-card">
              <div className="activity-file-icon">▤</div>
              <div className="activity-info">
                <strong>Introduction to distributed systems</strong>
                <span>Course · Sample submission</span>
              </div>
              <div className="activity-status">
                <span className="status-pill status-complete"><i /> Completed</span>
                <span className="activity-email">Email delivery · Sent</span>
              </div>
              <span className="activity-date">Yesterday</span>
            </div>
            <p className="activity-footnote">Example activity shown for preview purposes.</p>
          </section>

          <footer className="workspace-footer">
            <span>© 2026 DEVOPS.IBS</span>
            <span>LESS NOISE. MORE CLARITY.</span>
          </footer>
        </div>
      </section>
    </main>
  )
}

function App() {
  const [view, setView] = useState<View>('login')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)

  if (view === 'workspace') {
    return <Workspace onLogout={() => setView('login')} />
  }

  return (
    <main className="auth-page">
      <div className="ambient ambient-one" />
      <div className="ambient ambient-two" />

      <header className="topbar">
        <a className="brand" href="/" aria-label="DevOps IBS home">
          <span className="brand-mark">D</span>
          <span>DEVOPS<span className="brand-light">.IBS</span></span>
        </a>
        <span className="topbar-note">AUDIO INTELLIGENCE WORKSPACE</span>
      </header>

      <section className="auth-layout">
        <div className="intro-panel">
          <div className="eyebrow">
            <span className="status-dot" />
            YOUR IDEAS, STRUCTURED
          </div>

          <h1>
            From audio
            <br />
            to <span className="gradient-text">understanding.</span>
          </h1>

          <p className="intro-copy">
            Turn lectures and discussions into clear, structured documents.
            Your thinking deserves a workspace that keeps up.
          </p>

          <div className="feature-list">
            <div className="feature">
              <span className="feature-icon">01</span>
              <div>
                <strong>Upload with ease</strong>
                <span>Bring your audio files into one focused workspace.</span>
              </div>
            </div>
            <div className="feature">
              <span className="feature-icon">02</span>
              <div>
                <strong>Let intelligence work</strong>
                <span>Audio is transformed into structured content.</span>
              </div>
            </div>
            <div className="feature">
              <span className="feature-icon">03</span>
              <div>
                <strong>Receive your document</strong>
                <span>Your finished result arrives directly by email.</span>
              </div>
            </div>
          </div>

          <div className="intro-footer">
            <span className="footer-line" />
            <span>LESS NOISE. MORE CLARITY.</span>
          </div>
        </div>

        <div className="form-panel">
          <div className="form-heading">
            <div className="form-kicker">{view === 'login' ? 'WELCOME BACK' : 'GET STARTED'}</div>
            <h2>{view === 'login' ? 'Sign in to your account' : 'Create your account'}</h2>
            <p>
              {view === 'login'
                ? 'Enter your credentials to continue.'
                : 'Set up your account to get started.'}
            </p>
          </div>

          <form
            className="auth-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (view === 'login') setView('workspace')
              else setView('login')
            }}
          >
            {view === 'register' && (
              <label className="field">
                <span>Full name <span className="optional">(optional)</span></span>
                <input type="text" name="full_name" placeholder="Your name" autoComplete="name" />
              </label>
            )}

            <label className="field">
              <span>Email address</span>
              <input type="email" name="email" placeholder="you@example.com" autoComplete="email" required />
            </label>

            <label className="field">
              <span>Password</span>
              <div className="password-wrap">
                <input
                  type={showPassword ? 'text' : 'password'}
                  name="password"
                  placeholder={view === 'register' ? 'At least 12 characters' : 'Enter your password'}
                  autoComplete={view === 'login' ? 'current-password' : 'new-password'}
                  minLength={view === 'register' ? 12 : undefined}
                  maxLength={128}
                  required
                />
                <button
                  className="password-toggle"
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? 'HIDE' : 'SHOW'}
                </button>
              </div>
            </label>

            {view === 'register' && (
              <label className="field">
                <span>Confirm password</span>
                <div className="password-wrap">
                  <input
                    type={showConfirmPassword ? 'text' : 'password'}
                    name="confirm_password"
                    placeholder="Enter your password again"
                    autoComplete="new-password"
                    minLength={12}
                    maxLength={128}
                    required
                  />
                  <button
                    className="password-toggle"
                    type="button"
                    onClick={() => setShowConfirmPassword((visible) => !visible)}
                    aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                  >
                    {showConfirmPassword ? 'HIDE' : 'SHOW'}
                  </button>
                </div>
              </label>
            )}

            <button className="submit-button" type="submit">
              <span>{view === 'login' ? 'Sign in' : 'Create account'}</span>
              <span className="button-arrow">↗</span>
            </button>
          </form>

          <div className="form-switch">
            {view === 'login' ? (
              <>
                New to the workspace?
                <button type="button" onClick={() => setView('register')}>Create an account</button>
              </>
            ) : (
              <>
                Already have an account?
                <button type="button" onClick={() => setView('login')}>Sign in</button>
              </>
            )}
          </div>

          <div className="security-note">
            <span className="security-icon">◇</span>
            <span>Secure session · Private workspace</span>
          </div>
        </div>
      </section>

      <footer className="page-footer">
        <span>© 2026 DEVOPS.IBS</span>
        <span>BUILT FOR FOCUS</span>
      </footer>
    </main>
  )
}

export default App
