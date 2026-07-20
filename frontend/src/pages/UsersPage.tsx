import { PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Button, Card, Form, Input, Modal, Popconfirm, Select, Space, Switch, Table, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type { Page, User } from "../types";

export default function UsersPage() {
  const { user } = useAuth(); const { message } = App.useApp(); const client = useQueryClient(); const [open, setOpen] = useState(false); const [resetUser, setResetUser] = useState<User>(); const [form] = Form.useForm(); const [resetForm] = Form.useForm();
  const query = useQuery({ queryKey: ["users"], queryFn: () => api<Page<User>>("/api/users?page_size=100") });
  const create = useMutation({ mutationFn: (values: object) => api<User>("/api/users", { method: "POST", body: JSON.stringify(values) }), onSuccess: () => { message.success("用户已创建"); setOpen(false); form.resetFields(); client.invalidateQueries({ queryKey: ["users"] }); }, onError: (e: Error) => message.error(e.message) });
  const patch = async (id: number, body: object) => { await api(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }); client.invalidateQueries({ queryKey: ["users"] }); };
  if (user?.role !== "admin") return <Navigate to="/chat" replace />;
  return <div><div className="page-header"><div><span className="eyebrow">ACCESS CONTROL</span><Typography.Title level={2}>用户管理</Typography.Title><Typography.Text type="secondary">创建账号、分配角色与停用访问</Typography.Text></div><Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>创建用户</Button></div>
    <Card className="surface-card"><Table rowKey="id" loading={query.isLoading} dataSource={query.data?.items} pagination={false} columns={[
      { title: "用户", dataIndex: "username", render: (value) => <Typography.Text strong>{value}</Typography.Text> },
      { title: "角色", dataIndex: "role", render: (value, row) => <Select value={value} disabled={row.id === user.id} onChange={(role) => patch(row.id, { role })} options={[{ value: "admin", label: "管理员" }, { value: "member", label: "普通员工" }]} /> },
      { title: "状态", dataIndex: "is_active", render: (value, row) => <Space><Switch checked={value} disabled={row.id === user.id} onChange={(is_active) => patch(row.id, { is_active })} /><Tag color={value ? "success" : "default"}>{value ? "启用" : "停用"}</Tag></Space> },
      { title: "创建时间", dataIndex: "created_at", render: (value) => dayjs(value).format("YYYY-MM-DD HH:mm") },
      { title: "密码", render: (_, row) => <Button type="link" onClick={() => setResetUser(row)}>重置</Button> },
    ]} /></Card>
    <Modal title="创建用户" open={open} onCancel={() => setOpen(false)} onOk={() => form.submit()} confirmLoading={create.isPending}><Form form={form} layout="vertical" onFinish={(values) => create.mutate(values)} initialValues={{ role: "member" }}><Form.Item name="username" label="用户名" rules={[{ required: true, min: 3 }]}><Input /></Form.Item><Form.Item name="password" label="初始密码" rules={[{ required: true, min: 10 }]}><Input.Password /></Form.Item><Form.Item name="role" label="角色"><Select options={[{ value: "member", label: "普通员工" }, { value: "admin", label: "管理员" }]} /></Form.Item></Form></Modal>
    <Modal title={`重置 ${resetUser?.username || ""} 的密码`} open={!!resetUser} onCancel={() => { setResetUser(undefined); resetForm.resetFields(); }} onOk={() => resetForm.submit()}><Form form={resetForm} layout="vertical" onFinish={async ({ new_password }) => { await api(`/api/users/${resetUser!.id}/password`, { method: "PUT", body: JSON.stringify({ new_password }) }); message.success("密码已重置"); setResetUser(undefined); resetForm.resetFields(); }}><Form.Item name="new_password" label="新密码" rules={[{ required: true, min: 10 }]}><Input.Password autoComplete="new-password" /></Form.Item><Typography.Text type="secondary">请通过安全渠道把新密码交给用户，并提醒其登录后修改。</Typography.Text></Form></Modal>
  </div>;
}
