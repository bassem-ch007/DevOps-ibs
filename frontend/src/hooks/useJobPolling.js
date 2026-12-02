import { useEffect, useRef, useState } from 'react'
import { jobsApi } from '../api/client'
import { isFinal } from '../lib/jobs'

const INTERVAL_MS = 3000
const MAX_BACKOFF_MS = 30000
const GIVE_UP_AFTER_MS = 15 * 60 * 1000

/**
 * Polls GET /jobs/{id} until the job is final (FRONTEND_REQ.md section 7).
 * Pauses while the tab is hidden; backs off on network/5xx errors; stops after 15 minutes.
 * Returns { job, error, stalled }. error is an ApiError for 401/404 (final for this view).
 */
export function useJobPolling(jobId) {
  const [job, setJob] = useState(null)
  const [error, setError] = useState(null)
  const [stalled, setStalled] = useState(false)
  const timer = useRef(null)

  useEffect(() => {
    if (!jobId) return undefined
    let cancelled = false
    let delay = INTERVAL_MS
    const startedAt = Date.now()
    const controller = new AbortController()

    const schedule = (ms) => {
      clearTimeout(timer.current)
      timer.current = setTimeout(tick, ms)
    }

    async function tick() {
      if (cancelled) return
      if (document.visibilityState === 'hidden') return // resumed by the visibility listener
      try {
        const next = await jobsApi.get(jobId, controller.signal)
        if (cancelled) return
        setJob(next)
        setError(null)
        delay = INTERVAL_MS
        if (isFinal(next)) return
      } catch (err) {
        if (cancelled || err.name === 'AbortError') return
        if (err.status === 401 || err.status === 404 || err.status === 422) {
          setError(err)
          return
        }
        delay = Math.min(delay * 2, MAX_BACKOFF_MS)
      }
      if (Date.now() - startedAt > GIVE_UP_AFTER_MS) {
        setStalled(true)
        return
      }
      schedule(delay)
    }

    const onVisibility = () => {
      if (document.visibilityState === 'visible') schedule(0)
    }
    document.addEventListener('visibilitychange', onVisibility)
    tick()
    return () => {
      cancelled = true
      controller.abort()
      clearTimeout(timer.current)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [jobId])

  return { job, error, stalled }
}
