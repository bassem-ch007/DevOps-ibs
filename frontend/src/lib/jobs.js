/** Job rules and user-facing wording (gateway/FRONTEND_REQ.md, sections 5-8). */

// Backend limit: 24,000,000 decimal bytes (SERVICE_SPEC.md). Checked before uploading.
export const MAX_UPLOAD_BYTES = 24_000_000
export const ALLOWED_EXTENSIONS = ['.mp3', '.wav', '.m4a', '.flac']
export const ACCEPT_ATTRIBUTE =
  '.mp3,.wav,.m4a,.flac,audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/x-m4a,audio/flac,audio/x-flac'

export const RENDER_TYPES = [
  {
    value: 'course',
    title: 'Course notes',
    description: 'Lectures and lessons: a summary, organised sections and revision questions with answers.',
  },
  {
    value: 'discussion',
    title: 'Discussion summary',
    description: 'Meetings and conversations: key points, decisions and action items.',
  },
]

export function renderTypeTitle(value) {
  return RENDER_TYPES.find((type) => type.value === value)?.title ?? value
}

export function formatBytes(bytes) {
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes >= 1_000) return `${Math.round(bytes / 1_000)} KB`
  return `${bytes} B`
}

/** Returns an error message, or null when the file can be uploaded. */
export function validateAudioFile(file) {
  if (!file) return 'Choose an audio file.'
  const name = file.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext))) {
    return 'Unsupported format. Use an .mp3, .wav, .m4a or .flac file.'
  }
  if (file.size === 0) return 'This file is empty.'
  if (file.size > MAX_UPLOAD_BYTES) {
    return `This file is ${file.size.toLocaleString('en-US')} bytes; the maximum is 24,000,000 bytes (24 MB).`
  }
  return null
}

// ---------------------------------------------------------------- states

export function isFinal(job) {
  return job.status === 'FAILED' || job.email_status === 'SENT' || job.email_status === 'FAILED'
}

/** Steps of the progress tracker, in order. */
export const STEPS = [
  { key: 'queued', label: 'Queued' },
  { key: 'transcribing', label: 'Transcribing' },
  { key: 'rendering', label: 'Writing document' },
  { key: 'email', label: 'Emailing' },
]

/**
 * Turns a job into what the UI shows:
 *   tone: 'active' | 'success' | 'warning' | 'error'
 *   step: index in STEPS of the current step (STEPS.length when everything is done)
 */
export function describeJob(job, userEmail) {
  const failedStep = job.stage === 'RENDERING' ? 2 : job.stage === 'TRANSCRIBING' ? 1 : 0
  if (job.status === 'FAILED') {
    return {
      tone: 'error',
      step: failedStep,
      badge: 'Failed',
      title: 'We could not process this recording',
      message: failureMessage(job.error_code),
    }
  }
  if (job.status === 'SUCCEEDED') {
    if (job.email_status === 'SENT') {
      return {
        tone: 'success',
        step: STEPS.length,
        badge: 'Sent',
        title: 'Your document is in your inbox',
        message: `We sent it to ${userEmail ?? 'your email address'}. Check your spam folder if you do not see it.`,
      }
    }
    if (job.email_status === 'FAILED') {
      return {
        tone: 'warning',
        step: 3,
        badge: 'Email failed',
        title: 'Your document is ready, but the email failed',
        message: 'We could not deliver the email. Please try again later or contact support.',
      }
    }
    return {
      tone: 'active',
      step: 3,
      badge: 'Sending',
      title: 'Your document is ready',
      message: `Sending it to ${userEmail ?? 'your email address'}...`,
    }
  }
  const retrying = job.status === 'PROCESSING' && Boolean(job.error_code)
  const retryNote = retrying ? ' A temporary problem occurred; we are retrying automatically.' : ''
  if (job.stage === 'RENDERING') {
    return { tone: retrying ? 'warning' : 'active', step: 2, badge: 'Writing', title: 'Writing your document', message: `Turning the transcript into structured notes.${retryNote}` }
  }
  if (job.stage === 'TRANSCRIBING') {
    return { tone: retrying ? 'warning' : 'active', step: 1, badge: 'Transcribing', title: 'Transcribing your recording', message: `Converting speech to text.${retryNote}` }
  }
  return { tone: 'active', step: 0, badge: 'Queued', title: 'Waiting to start', message: 'Your recording is queued and will start in a moment.' }
}

export function failureMessage(code) {
  switch (code) {
    case 'EMPTY_TRANSCRIPT':
      return 'We could not hear any speech in this recording.'
    case 'AUDIO_REJECTED':
    case 'UNSUPPORTED_AUDIO':
    case 'AUDIO_NOT_FOUND':
      return 'We could not process this audio file. Please try another file.'
    case 'FILE_TOO_LARGE':
    case 'TRANSCRIPT_TOO_LONG':
      return 'This recording is too long. Please upload a shorter one.'
    default:
      return 'Something went wrong on our side. Please try again later.'
  }
}

/** Upload errors from POST /jobs (ApiError) to friendly text. */
export function uploadErrorMessage(error) {
  const detail = error?.message ?? ''
  if (error?.status === 413) {
    return detail.includes('too long')
      ? 'This recording is too long. Please upload a shorter one.'
      : 'This file is larger than 24 MB.'
  }
  if (detail.includes('does not match')) return 'This file is not a valid audio file.'
  if (detail.includes('could not be decoded')) return 'We could not read this audio file.'
  return detail || 'The upload failed. Please try again.'
}

// ---------------------------------------------------------- recent jobs

// The API has no list endpoint, so the browser remembers the user's job ids.
const key = (userId) => `devops-ibs:jobs:${userId}`
const MAX_RECENT = 20

export function loadRecentJobs(userId) {
  try {
    const items = JSON.parse(localStorage.getItem(key(userId)) || '[]')
    return Array.isArray(items) ? items : []
  } catch {
    return []
  }
}

export function rememberJob(userId, job) {
  const items = [job, ...loadRecentJobs(userId).filter((item) => item.id !== job.id)].slice(0, MAX_RECENT)
  localStorage.setItem(key(userId), JSON.stringify(items))
}

export function forgetJob(userId, jobId) {
  localStorage.setItem(key(userId), JSON.stringify(loadRecentJobs(userId).filter((item) => item.id !== jobId)))
}

export function timeAgo(iso) {
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  return new Date(iso).toLocaleDateString()
}
