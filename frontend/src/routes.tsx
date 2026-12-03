import { Route, Routes } from 'react-router'

import NotFoundPage from '@/components/NotFoundPage'
import { PlaceholderPage } from '@/components/PlaceholderPage'
import LoginPage from '@/features/auth/LoginPage'
import HomeRedirect from '@/features/auth/HomeRedirect'
import { RequireAuth } from '@/features/auth/RequireAuth'
import ChatPage from '@/features/chat/ChatPage'
import AdminDashboardPage from '@/features/dashboard/AdminDashboardPage'
import AdminLayout from '@/layouts/AdminLayout'
import ChatLayout from '@/layouts/ChatLayout'

const adminRoles = ['admin'] as const

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<HomeRedirect />} />

      <Route element={<RequireAuth />}>
        <Route path="/chat" element={<ChatLayout />}>
          <Route index element={<ChatPage />} />
          <Route path=":sessionId" element={<ChatPage />} />
        </Route>
      </Route>

      <Route element={<RequireAuth roles={[...adminRoles]} />}>
        <Route path="/admin" element={<AdminLayout />}>
          <Route index element={<AdminDashboardPage />} />
          <Route
            path="documents"
            element={
              <PlaceholderPage
                title="Dokumen"
                description="Kelola dokumen sumber dan pantau proses ingestion."
              />
            }
          />
          <Route
            path="documents/:documentId"
            element={
              <PlaceholderPage
                title="Detail Dokumen"
                description="Metadata, riwayat job, dan pratinjau chunk."
              />
            }
          />
          <Route
            path="users"
            element={
              <PlaceholderPage
                title="Pengguna"
                description="Kelola akun, peran, dan reset password."
              />
            }
          />
          <Route
            path="conversations"
            element={
              <PlaceholderPage
                title="Log Percakapan"
                description="Telusuri pertanyaan, jawaban, rating, dan konteks retrieval."
              />
            }
          />
          <Route
            path="evaluation"
            element={
              <PlaceholderPage
                title="Evaluasi"
                description="Bandingkan metode chunking dan jalankan evaluasi online."
              />
            }
          />
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
