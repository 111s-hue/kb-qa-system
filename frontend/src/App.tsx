import { Navigate, Route, Routes } from "react-router-dom";
import { Spin } from "antd";
import { useAuth } from "./auth";
import Shell from "./components/Shell";
import ChatPage from "./pages/ChatPage";
import DocumentsPage from "./pages/DocumentsPage";
import FeedbackPage from "./pages/FeedbackPage";
import LoginPage from "./pages/LoginPage";
import UsersPage from "./pages/UsersPage";

function Protected() {
  const { user, loading } = useAuth();
  if (loading) return <div className="center-page"><Spin size="large" /></div>;
  return user ? <Shell /> : <Navigate to="/login" replace />;
}

export default function RootApp() {
  return <Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route element={<Protected />}>
      <Route path="/chat/:conversationId?" element={<ChatPage />} />
      <Route path="/admin/documents" element={<DocumentsPage />} />
      <Route path="/admin/feedback" element={<FeedbackPage />} />
      <Route path="/admin/users" element={<UsersPage />} />
      <Route path="/" element={<Navigate to="/chat" replace />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>;
}
