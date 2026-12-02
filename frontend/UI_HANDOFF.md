
# DevOps-ibs Frontend UI Handoff

**Status:** UI implementation complete — backend integration pending
**Branch:** `feature/frontend`
**Application directory:** `frontend/`
**Language:** English only

This document records the current frontend UI implementation and provides a handoff point for future backup and backend integration work.

It complements the existing frontend documentation:

- `README.md` — frontend developer entry point
- `SERVICE_SPEC.md` — user-facing application and backend service contract
- `INTEGRATION.md` — backend integration reference
- `CORRECTIONS.md` — implementation corrections and scope decisions
- `src/README.md` — source scaffold documentation

Do not treat this document as a replacement for those files.

---

## 1. Current Implementation Status

The frontend has a working visual interface and local interactions. It is currently a standalone UI preview.

Implemented screens and components:

- Login screen
- Registration screen
- Main workspace
- Sidebar navigation and user profile area
- Desktop logout control
- Mobile logout control
- Audio upload area
- Drag-and-drop file selection
- Course / Discussion selection
- File validation and removal
- Local preview submission feedback
- Sample recent-activity entry
- Responsive desktop and mobile layouts

The UI has been reviewed in the browser. Login, registration, workspace, upload interactions, and logout controls have been visually reviewed and accepted.

**Important:** This is not yet a backend-connected application. Authentication, file uploads, job creation, processing, and email delivery are not performed by the current UI.

---

## 2. Technology Stack

The frontend was scaffolded with Vite and React TypeScript.

Current project dependencies include:

- React 19
- React DOM 19
- TypeScript 6
- Vite 8
- ESLint 10
- `@vitejs/plugin-react`

Package management uses **pnpm**.

No additional component library or UI framework was introduced.

---

## 3. Frontend Structure

Relevant files:

```text
frontend/
├── public/
│   ├── favicon.svg
│   └── icons.svg
├── src/
│   ├── assets/
│   ├── App.tsx
│   ├── App.css
│   ├── index.css
│   └── main.tsx
├── .gitignore
├── eslint.config.js
├── index.html
├── package.json
├── pnpm-lock.yaml
├── tsconfig.json
├── tsconfig.app.json
├── tsconfig.node.json
├── vite.config.ts
├── README.md
├── SERVICE_SPEC.md
├── INTEGRATION.md
├── CORRECTIONS.md
└── UI_HANDOFF.md
```

### Main Implementation Files

| File | Responsibility |
|---|---|
| `src/App.tsx` | Main application views, UI state, local interactions, and workspace components |
| `src/App.css` | Authentication and workspace styling, responsive behavior, and component styles |
| `src/index.css` | Global styles and base application styling |
| `src/main.tsx` | React application entry point |
| `package.json` | Dependencies and development scripts |
| `vite.config.ts` | Vite configuration |

The main application currently manages local navigation between `login`, `register`, and `workspace` views.

---

## 4. Implemented UI Behavior

### 4.1 Login

- Email and password fields
- Password visibility control
- Form submission handled locally
- Successful local submission navigates to the workspace preview

No credentials are sent to a server and no real session is created.

### 4.2 Registration

- Registration form UI
- Password visibility control
- Local form submission returns the user to the login view

No account is created by the current implementation.

### 4.3 Workspace

The workspace includes:

- Sidebar branding and navigation
- Overview and recent-activity navigation elements
- User profile placeholder
- Sign-out action
- Welcome section
- Audio upload card
- Output type selector
- Sample recent-activity entry
- Local-preview indicator

The recent-activity entry is sample data, not a record retrieved from the backend.

### 4.4 Logout

Logout controls are available in two layouts:

- Desktop: visible in the sidebar profile area
- Mobile: visible in the top bar

Both controls currently return the UI to the login screen. They do not invalidate a backend session yet.

### 4.5 Audio Upload

The upload area supports:

- File picker interaction
- Drag-and-drop
- File selection feedback
- Selected filename and file size
- Choosing another file
- Removing the selected file
- Course / Discussion output selection
- Local preview submission feedback

Client-side validation:

| Rule | Current UI requirement |
|---|---|
| Accepted formats | `.mp3`, `.wav`, `.m4a`, `.flac` |
| Maximum size | 24,000,000 bytes |
| Output types | `course`, `discussion` |

Invalid files display an error and are not retained as the selected file.

The current submission feedback is local only. It does not upload the audio or create a processing job.

---

## 5. Local Development and Validation

From the repository root:

```bash
# Start the frontend development server
pnpm --dir frontend dev

# Run the production build
pnpm --dir frontend build

# Run lint checks
pnpm --dir frontend lint

# Preview the production build
pnpm --dir frontend preview
```

The development server has previously been available at:

`http://localhost:5173/`

The latest reported production build completed successfully:

```text
tsc -b && vite build
✓ built successfully
```

The latest reported ESLint run also completed successfully:

```text
eslint .
```

Run the build and lint commands again after future modifications.

---

## 6. Backend Integration Still Pending

The next phase is to connect the existing UI to the Gateway API, following `SERVICE_SPEC.md` and `INTEGRATION.md`.

### Authentication

- Check the current session on application startup using `GET /auth/me`.
- Register using `POST /auth/register`.
- Login using `POST /auth/login`.
- Logout using `POST /auth/logout`.
- Handle expired or invalid sessions.
- Use the documented cookie-based session mechanism.

Do not store authentication tokens in `localStorage`, `sessionStorage`, or JavaScript-managed state. The backend session cookie is intended to be HttpOnly.

### Audio Jobs

- Submit audio using `POST /jobs`.
- Send the selected file as multipart form data.
- Send the selected `render_type` (`course` or `discussion`).
- Receive the created `job_id`.
- Poll `GET /jobs/{job_id}` while processing is active.
- Display the returned job and email-delivery statuses.
- Handle API errors safely.

The agreed product flow delivers the final `result.md` attachment by email. Do not add an unsupported Markdown preview or download flow.

### API and Security Considerations

Follow the existing integration documentation for:

- API base URL
- Cookie credentials
- CORS behavior
- Required request headers
- Session handling
- Error responses
- Upload limits and accepted formats

Do not invent a new authentication mechanism or bypass the documented Gateway contract.

---

## 7. UI Preview Versus Production Behavior

The following distinction must be maintained during future development:

| Feature | Current state | Required integration |
|---|---|---|
| Login | Local navigation | Gateway authentication |
| Registration | Local navigation | Gateway account creation |
| Session recovery | Not implemented | `GET /auth/me` |
| Logout | Returns to login locally | Gateway session invalidation |
| File selection | Implemented locally | Keep existing behavior |
| File validation | Implemented locally | Keep aligned with service contract |
| Audio upload | Not connected | `POST /jobs` |
| Job creation | Mock feedback only | Gateway job response |
| Job status | Sample UI only | Poll job endpoint |
| Email delivery status | Sample UI only | Display API status |
| Recent activity | Sample data | Do not assume a job-history API exists |

Do not present mock data or local navigation as real backend functionality.

---

## 8. Scope Decisions to Preserve

- The MVP supports English only.
- The only output types are Course and Discussion.
- Accepted audio formats are MP3, WAV, M4A, and FLAC.
- The frontend maximum upload size is exactly 24,000,000 bytes.
- The final result is delivered by email as a `result.md` attachment.
- Do not add unsupported features such as language selection, arbitrary recipient selection, password reset, job cancellation, or a job-history API.
- Preserve the existing visual design unless a change is explicitly requested.

---

## 9. Recommended Next Steps

When backend integration resumes:

1. Review the latest `origin/main` repository documentation and backend implementation.
2. Re-read `SERVICE_SPEC.md`, `INTEGRATION.md`, and `CORRECTIONS.md`.
3. Inspect the current frontend implementation before changing it.
4. Implement API integration incrementally, beginning with session recovery and authentication.
5. Connect upload and job-status polling.
6. Test error handling and responsive behavior against the actual backend.
7. Run the production build and lint checks.
8. Review the final changes before committing or pushing.

Do not assume the backend implementation is unchanged. Verify its current API behavior before integration.

---

## 10. Handoff Summary

The frontend UI phase is complete for the current preview scope.

The application has the main authentication screens, workspace, upload interactions, responsive layouts, and desktop/mobile logout controls. The production build and lint checks have passed.

The next major phase is **backend integration**, not a redesign of the approved UI.

This document is intended to make that transition and future project backup easier.
