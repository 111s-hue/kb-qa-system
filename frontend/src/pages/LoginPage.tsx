import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { Navigate, useNavigate } from "react-router-dom";
import { useState } from "react";
import { ApiError, api } from "../api";
import { useAuth } from "../auth";
import type { User } from "../types";

export default function LoginPage() {
  const { user, refresh } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  if (user) return <Navigate to="/chat" replace />;
  const submit = async (values: { username: string; password: string }) => {
    setLoading(true); setError("");
    try {
      await api<User>("/api/auth/login", { method: "POST", body: JSON.stringify(values) });
      await refresh(); navigate("/chat");
    } catch (e) { setError(e instanceof ApiError ? e.message : "登录失败"); }
    finally { setLoading(false); }
  };
  return <div className="login-page">
    <div className="login-copy"><span className="eyebrow">INTERNAL KNOWLEDGE</span><Typography.Title>让团队经验，<br />随问随得。</Typography.Title><Typography.Paragraph>基于企业内部资料生成可追溯、有引用、会拒绝猜测的答案。</Typography.Paragraph></div>
    <Card className="login-card">
      <div className="brand login-brand"><div className="brand-mark">K</div><div><strong>Knowledge Hub</strong><small>安全登录</small></div></div>
      <Typography.Title level={3}>欢迎回来</Typography.Title>
      <Typography.Paragraph type="secondary">使用管理员分配的企业账号登录</Typography.Paragraph>
      {error && <Alert type="error" message={error} showIcon />}
      <Form layout="vertical" onFinish={submit} requiredMark={false} size="large">
        <Form.Item name="username" label="用户名" rules={[{ required: true }]}><Input prefix={<UserOutlined />} autoComplete="username" /></Form.Item>
        <Form.Item name="password" label="密码" rules={[{ required: true, min: 8 }]}><Input.Password prefix={<LockOutlined />} autoComplete="current-password" /></Form.Item>
        <Button type="primary" htmlType="submit" block loading={loading}>登录知识库</Button>
      </Form>
    </Card>
  </div>;
}
