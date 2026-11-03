import { Route, Routes } from 'react-router'

import RootLayout from '@/layouts/RootLayout'

function HomePage() {
  return (
    <section className="space-y-4">
      <h1 className="font-heading text-3xl font-semibold tracking-tight">
        Chatbot Peraturan Akademik PENS
      </h1>
      <p className="max-w-2xl text-muted-foreground">
        Tanyakan peraturan akademik perguruan tinggi dan dapatkan jawaban beserta sumbernya.
      </p>
    </section>
  )
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route element={<RootLayout />}>
        <Route index element={<HomePage />} />
      </Route>
    </Routes>
  )
}
