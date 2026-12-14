import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { UndoProvider } from "./context/UndoContext";
import { AdminPage } from "./pages/AdminPage";
import { CertificateVerifyPage } from "./pages/CertificateVerifyPage";
import { CollegesPage } from "./pages/CollegesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EnquiriesPage } from "./pages/EnquiriesPage";
import { EventsPage } from "./pages/EventsPage";
import { LoginPage } from "./pages/LoginPage";
import { MousPage } from "./pages/MousPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { StudentsPage } from "./pages/StudentsPage";

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-stone-500">Loading...</div>;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <AuthProvider>
      <UndoProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/verify-certificate" element={<CertificateVerifyPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />
              <Route path="colleges" element={<CollegesPage />} />
              <Route path="mous" element={<MousPage />} />
              <Route path="enquiries" element={<EnquiriesPage />} />
              <Route path="events" element={<EventsPage />} />
              <Route path="students" element={<StudentsPage />} />
              <Route path="notifications" element={<NotificationsPage />} />
              <Route path="admin" element={<AdminPage />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </UndoProvider>
    </AuthProvider>
  );
}

export default App;
