# Frontend integration guide — DevOps-ibs backend

Everything the frontend needs to use the backend: how to call it, every endpoint with its schemas and errors, the job lifecycle, what to show the user, and the edge cases. The backend is final for this MVP (2026-12-02) and was tested end to end (see [postman/POSTMAN_GUIDE.md](postman/POSTMAN_GUIDE.md)).

**What the product does:** a logged-in user uploads an English recording and picks *course* or *discussion*. The backend transcribes it, turns it into a Markdown document and **emails it** to the user's account address. The web app only shows progress; there is no preview or download.

## 1. Where the API is

| Environment | API base URL | Frontend origin(s) allowed |
|---|---|---|
| Production | `https://api.lithoapp.online` | `https://app.lithoapp.online` |
| Local (Docker compose) | `http://localhost:8000` | `http://localhost:5173`, `http://localhost:3000` (+ production) |

Allowed origins are the backend setting `ALLOWED_ORIGINS`; ask the backend owner to add yours. Wildcards are refused.

**Swagger / OpenAPI**

| | |
|---|---|
| Swagger UI (try requests in the browser) | `{baseUrl}/docs` |
| ReDoc (readable reference) | `{baseUrl}/redoc` |
| OpenAPI JSON (live) | `{baseUrl}/openapi.json` |
| OpenAPI JSON (file in the repo) | [openapi.json](openapi.json) — use it to generate a typed client, e.g. `npx openapi-typescript gateway/openapi.json -o src/api/schema.ts` |

Swagger's "Try it out" works for GET routes; POST routes need the `Origin`/`X-CSRF-Token` headers (section 2), so test them from the app or Postman.

## 2. Rules for every request

1. **Cookies.** The session is an `HttpOnly` cookie named `access_token`, set by `POST /auth/login`. JavaScript cannot read it; the browser sends it if you ask for credentials:
   ```ts
   fetch(url, { credentials: "include", ... })            // fetch
   axios.create({ baseURL, withCredentials: true })        // axios
   ```
   To know whether the user is logged in, call `GET /auth/me` (200 = logged in, 401 = not).
2. **Every POST** (login, register, logout, upload) must send:
   - `Origin`: sent automatically by the browser; it must be one of the allowed origins, otherwise **403**.
   - `X-CSRF-Token`: **any non-empty value**, e.g. `"1"`. Only its presence is checked (accepted MVP limitation, see SERVICE_SPEC.md). Without it: **403**.
3. **JSON bodies** (`/auth/register`, `/auth/login`): header `Content-Type: application/json`.
   **Upload** (`/jobs`): `FormData`; do **not** set `Content-Type` yourself (the browser adds the multipart boundary).
4. CORS: methods `GET, POST, OPTIONS`; request headers `Content-Type, X-CSRF-Token`; credentials allowed. Preflights are answered for allowed origins only.
5. Cookie details: `Secure; HttpOnly; SameSite=Lax; Path=/`, host-only (set for the API host), valid **7 days**, revoked on logout. `app.` and `api.lithoapp.online` are the same site, so Lax cookies are sent. Locally, Chrome, Edge and Firefox accept `Secure` cookies on `http://localhost`; Safari may not — use Chrome/Firefox for local development.

## 3. Error format

Two shapes, both with HTTP status codes you can rely on:

```jsonc
// The gateway's own errors (401, 403, 404, 409, 413, upload 422s)
{ "detail": "Only English audio is supported" }

// FastAPI request validation (422: missing field, invalid email, password too short, bad UUID...)
{ "detail": [ { "type": "too_short", "loc": ["body", "password"],
                "msg": "Value should have at least 12 items after validation, not 5",
                "input": "short", "ctx": { "min_length": 12, "actual_length": 5 } } ] }
```

```ts
export class ApiError extends Error {
  constructor(public status: number, message: string, public fields: Record<string, string> = {}) { super(message); }
}

async function toApiError(res: Response): Promise<ApiError> {
  let body: any = null;
  try { body = await res.json(); } catch { /* proxy/HTML error page */ }
  const detail = body?.detail;
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    for (const e of detail) fields[String(e.loc?.[e.loc.length - 1] ?? "form")] = e.msg;
    return new ApiError(res.status, "Please check the highlighted fields.", fields);
  }
  return new ApiError(res.status, typeof detail === "string" ? detail : `Request failed (${res.status})`);
}
```

Statuses you may also get from the infrastructure, not the API: **429** (rate limit at Cloudflare), **502/503/504** (backend restarting). Treat them as "try again in a moment".

## 4. Schemas (TypeScript)

These match [openapi.json](openapi.json).

```ts
export type RenderType = "course" | "discussion";
export type JobStatus = "QUEUED" | "PROCESSING" | "SUCCEEDED" | "FAILED";
export type JobStage = "QUEUED" | "TRANSCRIBING" | "RENDERING" | "COMPLETED";
export type EmailStatus = "PENDING" | "SENDING" | "SENT" | "FAILED";

export interface RegisterRequest { email: string; password: string; full_name?: string | null }  // password 12-128 chars, full_name 1-120
export interface LoginRequest { email: string; password: string }                                // password 1-128 chars
export interface User { id: string; email: string; is_active: boolean }                         // AuthenticatedUserResponse

export interface JobAccepted { job_id: string; status: "QUEUED" }

export interface Job {
  job_id: string;                  // UUID
  render_type: RenderType;
  status: JobStatus;               // SUCCEEDED and FAILED are final
  stage: JobStage;                 // on FAILED: the stage that failed
  error_code: string | null;       // PROCESSING: reason of an automatic retry; FAILED: why it failed
  email_status: EmailStatus;       // independent of processing
  email_error_code: string | null;
  created_at: string;              // ISO 8601 with timezone, e.g. "2026-12-02T01:41:53.512988+00:00"
  updated_at: string;
  completed_at: string | null;     // when processing ended (success or failure)
  email_sent_at: string | null;
}

export interface Health { status: "ready" | "not_ready"; checks: { database: "ready" | "unavailable"; message_broker: "ready" | "unavailable" } }
```

## 5. Endpoints

### `POST /auth/register` — create an account

Body `RegisterRequest`. Email is trimmed and lower-cased by the server. **Registration does not log in**: call `/auth/login` afterwards.

| Status | Body | Meaning |
|---|---|---|
| 201 | `User` | created |
| 409 | `{"detail": "An account with this email already exists"}` | email taken |
| 422 | validation list | invalid email, password < 12 or > 128 chars, full_name empty or > 120 |
| 403 | `{"detail": ...}` | missing `X-CSRF-Token` / bad Origin |

### `POST /auth/login` — log in

Body `LoginRequest`. Sets the `access_token` cookie.

| Status | Body | Meaning |
|---|---|---|
| 200 | `User` | logged in, cookie set |
| 401 | `{"detail": "Invalid email or password"}` | wrong credentials or disabled account (same message on purpose) |
| 422 | validation list | malformed email / empty password |

### `GET /auth/me` — current user

| Status | Body | Meaning |
|---|---|---|
| 200 | `User` | logged in |
| 401 | `{"detail": "Authentication required"}` | no cookie |
| 401 | `{"detail": "Invalid or expired session"}` | expired, revoked (logout) or tampered |

### `POST /auth/logout` — log out

No body. Always **204** (even without a valid session); the cookie is cleared and the session revoked server-side. Old tokens stop working immediately.

### `POST /jobs` — submit a recording

`multipart/form-data`:

| Field | Required | Rule |
|---|---|---|
| `audio` | yes | one file, extension `.mp3`, `.wav`, `.m4a` or `.flac` (case-insensitive), content matching the extension, **at most 24,000,000 bytes** (decimal: 24 MB, not 24 MiB), English speech |
| `render_type` | yes | `course` (study notes: summary, sections, revision questions) or `discussion` (meeting notes: summary, key points, decisions, action items) |
| `language` | no | only `en` accepted; do not show a language picker |

The server checks the file, converts it to m4a (a few seconds for long files), stores it and queues the job **before** answering. The response time grows with the file size; show a spinner after the upload reaches 100 %.

| Status | `detail` | Show the user |
|---|---|---|
| **202** | `{"job_id": "...", "status": "QUEUED"}` | go to the progress view |
| 401 | `Authentication required` / `Invalid or expired session` | send to login |
| 403 | `Untrusted or missing request origin` / `CSRF token header required` | configuration bug (see section 2) |
| 413 | `Audio exceeds the 24,000,000 byte upload limit` | "The file is larger than 24 MB." |
| 413 | `Audio is too long to transcribe in one request` | "This recording is too long. Please upload a shorter one." |
| 422 | `Unsupported audio format: use .mp3, .wav, .m4a or .flac` | as is |
| 422 | `Audio file is empty` | as is |
| 422 | `Audio content does not match its file extension` | "This file is not a valid audio file." |
| 422 | `Audio could not be decoded` | "We could not read this audio file." |
| 422 | `Only English audio is supported` | as is |
| 422 | `Unsupported render type: use course or discussion` | bug: fix the form |
| 422 | validation list (`audio` / `render_type` missing) | bug: fix the form |

Example (with upload progress — `fetch` has no upload progress, so use `XMLHttpRequest`):

```ts
export function submitJob(baseUrl: string, file: File, renderType: RenderType,
                          onProgress?: (percent: number) => void): Promise<JobAccepted> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("audio", file);
    form.append("render_type", renderType);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${baseUrl}/jobs`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("X-CSRF-Token", "1");
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      let body: any = null;
      try { body = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status === 202) return resolve(body);
      const d = body?.detail;
      reject(new ApiError(xhr.status, typeof d === "string" ? d : "Please check the form."));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error: the upload did not complete."));
    xhr.send(form);
  });
}
```

### `GET /jobs/{job_id}` — job progress

Owner only. Response `Job` (section 4). Example:

```json
{
  "job_id": "bbef280f-00c1-489a-8cf8-57532162b72f",
  "render_type": "course",
  "status": "SUCCEEDED",
  "stage": "COMPLETED",
  "error_code": null,
  "email_status": "SENT",
  "email_error_code": null,
  "created_at": "2026-12-02T01:41:53.512988+00:00",
  "updated_at": "2026-12-02T01:42:05.284863+00:00",
  "completed_at": "2026-12-02T01:42:00.823126+00:00",
  "email_sent_at": "2026-12-02T01:42:05.279362+00:00"
}
```

| Status | Meaning |
|---|---|
| 200 | the job |
| 401 | not logged in / session expired |
| 404 `Job not found` | unknown id **or** a job of another account (indistinguishable on purpose) |
| 422 | `job_id` is not a UUID |

### `GET /health/live`, `GET /health/ready`

For monitoring, not for the UI. `ready` is 200 while the database is up, even if the message broker is down (uploads are then queued and processed later).

### Not available (not approved for the MVP)

No job list/history endpoint, no document preview or download, no cancel/retry, no password reset, email verification, account deletion or profile edit. Do not build UI for them.

## 6. Job lifecycle and what to display

```
QUEUED ──▶ TRANSCRIBING ──▶ RENDERING ──▶ COMPLETED            (status QUEUED → PROCESSING → SUCCEEDED)
               │                 │
               └──▶ FAILED ◀─────┘                              (status FAILED, stage = where it failed)

after SUCCEEDED/COMPLETED:  email PENDING ──▶ SENDING ──▶ SENT   (or FAILED after 3 attempts)
```

Typical timing for 1–3 minutes of audio: 10–40 s from upload to email. Long recordings take longer.

| `status` / `stage` / `email_status` | Suggested UI |
|---|---|
| `QUEUED` / `QUEUED` | "Waiting to start…" (if this lasts > 2 min: "Taking longer than usual, it will continue automatically.") |
| `PROCESSING` / `TRANSCRIBING`, `error_code` null | "Transcribing your recording…" (step 1 of 3) |
| `PROCESSING` / `RENDERING`, `error_code` null | "Writing your document…" (step 2 of 3) |
| `PROCESSING` + `error_code` not null | same step + "A temporary problem occurred, retrying automatically." (do **not** show as failed) |
| `SUCCEEDED` / `COMPLETED` / `PENDING` or `SENDING` | "Your document is ready. Sending it to your email…" (step 3 of 3) |
| `SUCCEEDED` / `COMPLETED` / `SENT` | "Sent to {user email}. Check your inbox (and spam folder)." — final |
| `SUCCEEDED` / `COMPLETED` / `FAILED` | "Your document was created but we could not email it. Please try again later or contact support." — final |
| `FAILED` | message from the table below — final; offer "Upload another file" |

`SENT` means the mail server accepted the email, not that it reached the inbox.

**Failure codes** (`status = FAILED`, field `error_code`):

| `error_code` | Show the user |
|---|---|
| `EMPTY_TRANSCRIPT` | "We could not hear any speech in this recording." |
| `AUDIO_REJECTED`, `UNSUPPORTED_AUDIO`, `AUDIO_NOT_FOUND` | "We could not process this audio file. Please try another file." |
| `FILE_TOO_LARGE`, `TRANSCRIPT_TOO_LONG` | "This recording is too long. Please upload a shorter one." |
| anything else (`GROQ_*`, `LLM_*`, `AGENT_FAILED`, `BROKER_ERROR`, `STORAGE_ERROR`, `INTERNAL_ERROR`, `WORKER_FAILED`, `UNSAFE_PATH`, `TRANSCRIPT_NOT_FOUND`, `UNKNOWN_RENDER_TYPE`) | "Something went wrong on our side. Please try again later." |

Never display raw codes or `email_error_code` to the user (log them for debugging). Unknown future codes must fall back to the generic message.

## 7. Polling

```ts
const FINAL = (j: Job) => j.status === "FAILED" || j.email_status === "SENT" || j.email_status === "FAILED";

export async function pollJob(baseUrl: string, jobId: string, onUpdate: (j: Job) => void, signal?: AbortSignal): Promise<Job> {
  let delay = 3000;
  for (;;) {
    const res = await fetch(`${baseUrl}/jobs/${jobId}`, { credentials: "include", signal });
    if (res.ok) {
      const job: Job = await res.json();
      onUpdate(job);
      if (FINAL(job)) return job;
      delay = 3000;
    } else if (res.status === 401 || res.status === 404) {
      throw await toApiError(res);                    // login again / forget this job
    } else {
      delay = Math.min(delay * 2, 30000);              // 429/5xx/network: back off, keep going
    }
    await new Promise((r) => setTimeout(r, delay));
  }
}
```

- Poll every 3 s; back off up to 30 s on errors; stop on a final state or when the user leaves the page.
- Pause while the tab is hidden (`document.visibilityState`) and poll once immediately when it becomes visible.
- Stop polling a job that is still not final after ~15 minutes and tell the user the email will still arrive when processing ends.

## 8. Edge cases checklist

**Session**
- Any request can return **401** (expired after 7 days, logged out in another tab, server-side revocation): clear local user state and send to login, then return to where the user was.
- After `register` the user is **not** logged in: chain a login or show the login form pre-filled.
- Login error is the same for an unknown email and a wrong password: show "Invalid email or password".
- Email is case-insensitive (stored lower-case); `GET /auth/me` returns the normalized form.

**Jobs**
- There is **no list endpoint**: store submitted job ids yourself (e.g. `localStorage` keyed by user id) to show "recent uploads" and resume polling after a page reload. Drop ids that return 404.
- A job id from another account (shared link, other user on the same browser) returns **404**: remove it and say the job is not available.
- Disable the submit button while uploading to avoid duplicate jobs (each POST creates a new job and a new email).
- One upload = one job = one email to the **account** address (not editable per job). Show that address on the upload page: "We will email the result to {email}."
- Processing continues if the user closes the tab; the email still arrives.
- `PROCESSING` with a non-null `error_code` is a retry in progress, not a failure.
- A job can be `SUCCEEDED` with `email_status = FAILED`: processing worked, only the email failed (rare).
- The backend deletes the audio and documents once the email is sent; there is nothing else to fetch.

**Upload validation (do it before uploading, the server checks again)**
- Size: `file.size <= 24_000_000` (bytes). Bigger files are refused with 413 — and the server may close the connection before the upload finishes, which `fetch`/XHR can report as a network error; checking the size first avoids that.
- Extension: `/\.(mp3|wav|m4a|flac)$/i`. Use `accept=".mp3,.wav,.m4a,.flac,audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/x-m4a,audio/flac"` on the file input; do not rely on `file.type` (browsers report m4a/flac inconsistently).
- Only one file per job. No video files.
- Empty files are refused (422).
- English only: say it next to the upload button.

**Network**
- 429 / 5xx / network errors: show "Please try again in a moment"; never resubmit an upload automatically (it would create a second job).
- Long uploads on slow connections: show upload progress (XHR), and keep the screen awake if possible.

## 9. Minimal API client

```ts
const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (method !== "GET") headers.set("X-CSRF-Token", "1");
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`${BASE}${path}`, { ...init, method, headers, credentials: "include" });
  if (!res.ok) throw await toApiError(res);
  return res.status === 204 ? (undefined as T) : res.json();
}

export const register = (b: RegisterRequest) => api<User>("/auth/register", { method: "POST", body: JSON.stringify(b) });
export const login    = (b: LoginRequest)    => api<User>("/auth/login",    { method: "POST", body: JSON.stringify(b) });
export const me       = ()                   => api<User>("/auth/me");
export const logout   = ()                   => api<void>("/auth/logout",   { method: "POST" });
export const getJob   = (id: string)         => api<Job>(`/jobs/${id}`);
// submitJob: section 5 (XHR, for upload progress)
```

## 10. The email the user receives

Subject "Your course notes are ready" or "Your discussion summary is ready", sent from the configured sender name and address. HTML and plain-text versions: greeting with the account's full name (when given at registration), the document attached as **result.md** (Markdown), a button "Back to DevOps-ibs" linking to the frontend, and a thank-you note. No job id or technical detail. Product name and link come from the backend settings `APP_NAME` and `APP_URL`.

## 11. Running the backend locally for frontend work

```powershell
docker compose --profile mail up -d --build
```

- API: http://localhost:8000 (Swagger at `/docs`); your dev server's origin must be in `ALLOWED_ORIGINS` of `gateway/.env`.
- With the Mailpit SMTP settings in `gateway/.env` (see `.env.example`), emails are caught at http://localhost:8025 instead of being sent.
- A test account: register through the app or the Postman collection.
