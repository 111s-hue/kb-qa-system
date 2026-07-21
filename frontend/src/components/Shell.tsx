import { CommentOutlined, DatabaseOutlined, LogoutOutlined, MessageOutlined, TeamOutlined } from "@ant-design/icons";
import { Avatar, Button, Layout, Menu, Space, Typography } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

export default function Shell() {
  const { user, refresh } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const items = [
    { key: "/chat", icon: <MessageOutlined />, label: "知识问答" },
    ...(user?.role === "admin" ? [
      { key: "/admin/documents", icon: <DatabaseOutlined />, label: "文档管理" },
      { key: "/admin/feedback", icon: <CommentOutlined />, label: "反馈管理" },
      { key: "/admin/users", icon: <TeamOutlined />, label: "用户管理" },
    ] : []),
  ];
  const selected = items.find((item) => location.pathname.startsWith(item.key))?.key || "/chat";
  const logout = async () => { await api("/api/auth/logout", { method: "POST" }); await refresh(); navigate("/login"); };
  return <Layout className="app-shell">
    <Layout.Sider width={232} theme="light" className="main-sider">
      <div className="brand"><div className="brand-mark">K</div><div><strong>Knowledge Hub</strong><small>企业知识库</small></div></div>
      <Menu mode="inline" selectedKeys={[selected]} items={items} onClick={({ key }) => navigate(key)} />
      <div className="user-card"><Space><Avatar>{user?.username[0].toUpperCase()}</Avatar><div><Typography.Text strong>{user?.username}</Typography.Text><br /><Typography.Text type="secondary">{user?.role === "admin" ? "管理员" : "员工"}</Typography.Text></div></Space><Button type="text" icon={<LogoutOutlined />} onClick={logout} /></div>
    </Layout.Sider>
    <Layout.Content className="page-content"><Outlet /></Layout.Content>
  </Layout>;
}
