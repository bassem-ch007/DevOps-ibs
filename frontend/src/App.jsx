import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import { AppShell, GuestOnly, RequireAuth } from './components/Layout'
import { ToastProvider } from './components/Toasts'
import DashboardPage from './pages/DashboardPage'
import JobPage from './pages/JobPage'
import LandingPage from './pages/LandingPage'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import NotFoundPage from './pages/NotFoundPage'

function AppRoutes() {
  return (
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<GuestOnly><LandingPage /></GuestOnly>} />
          <Route path="/login" element={<GuestOnly><LoginPage /></GuestOnly>} />
          <Route path="/register" element={<GuestOnly><RegisterPage /></GuestOnly>} />
          <Route path="/app" element={<RequireAuth><DashboardPage /></RequireAuth>} />
          <Route path="/jobs/:jobId" element={<RequireAuth><JobPage /></RequireAuth>} />
          <Route path="/home" element={<Navigate to="/app" replace />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}
