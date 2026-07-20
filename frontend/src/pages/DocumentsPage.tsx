import { DeleteOutlined, InboxOutlined, ReloadOutlined, UploadOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Card, Form, Input, Modal, Popconfirm, Select, Space, Table, Tag, Typography, Upload } from "antd";
import type { UploadFile } from "antd";
import dayjs from "dayjs";
import { useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type { DocumentItem, Page } from "../types";

const statusMap = { pending: ["等待处理", "default"], parsing: ["解析中", "processing"], published: ["已发布", "success"], failed: ["失败", "error"] } as const;

export default function DocumentsPage() {
  const { user } = useAuth(); const { message } = App.useApp(); const client = useQueryClient();
  const [page, setPage] = useState(1); const [status, setStatus] = useState<string>(); const [keyword, setKeyword] = useState("");
  const [open, setOpen] = useState(false); const [editDoc, setEditDoc] = useState<DocumentItem>(); const [files, setFiles] = useState<UploadFile[]>([]); const [form] = Form.useForm(); const [editForm] = Form.useForm();
  const query = useQuery({
    queryKey: ["documents", page, status, keyword],
    queryFn: () => api<Page<DocumentItem>>(`/api/documents?page=${page}&page_size=20${status ? `&status=${status}` : ""}${keyword ? `&keyword=${encodeURIComponent(keyword)}` : ""}`),
    refetchInterval: (q) => q.state.data?.items.some((item) => ["pending", "parsing"].includes(item.status)) ? 3000 : false,
  });
  const upload = useMutation({
    mutationFn: async (values: { title: string; category?: string; tags?: string }) => {
      if (!files[0]?.originFileObj) throw new Error("请选择文件");
      const body = new FormData(); body.append("file", files[0].originFileObj); body.append("title", values.title);
      if (values.category) body.append("category", values.category); if (values.tags) body.append("tags", values.tags);
      return api<DocumentItem>("/api/documents", { method: "POST", body });
    },
    onSuccess: () => { message.success("已提交解析任务"); setOpen(false); setFiles([]); form.resetFields(); client.invalidateQueries({ queryKey: ["documents"] }); },
    onError: (e: Error) => message.error(e.message),
  });
  const remove = async (id: number) => { await api(`/api/documents/${id}`, { method: "DELETE" }); message.success("文档已删除"); client.invalidateQueries({ queryKey: ["documents"] }); };
  const saveMetadata = async (values: { title: string; category?: string; tags?: string }) => { await api(`/api/documents/${editDoc!.id}`, { method: "PATCH", body: JSON.stringify({ title: values.title, category: values.category || null, tags: values.tags?.split(",").map((tag) => tag.trim()).filter(Boolean) || [] }) }); message.success("文档信息已更新"); setEditDoc(undefined); client.invalidateQueries({ queryKey: ["documents"] }); };
  const replace = async (id: number, file: File) => { const body = new FormData(); body.append("file", file); await api(`/api/documents/${id}/file`, { method: "PUT", body }); message.success("已提交重新解析"); client.invalidateQueries({ queryKey: ["documents"] }); return false; };
  if (user?.role !== "admin") return <Navigate to="/chat" replace />;
  return <div>
    <div className="page-header"><div><span className="eyebrow">KNOWLEDGE BASE</span><Typography.Title level={2}>文档管理</Typography.Title><Typography.Text type="secondary">上传、维护和追踪知识入库状态</Typography.Text></div><Button type="primary" icon={<UploadOutlined />} onClick={() => setOpen(true)}>上传文档</Button></div>
    <Card className="surface-card">
      <Space className="toolbar" wrap><Input.Search placeholder="搜索标题或文件名" allowClear onSearch={setKeyword} style={{ width: 280 }} /><Select allowClear placeholder="全部状态" value={status} onChange={setStatus} style={{ width: 150 }} options={Object.entries(statusMap).map(([value, [label]]) => ({ value, label }))} /><Button icon={<ReloadOutlined />} onClick={() => query.refetch()}>刷新</Button></Space>
      {query.error && <Alert type="error" message={(query.error as Error).message} showIcon />}
      <Table rowKey="id" loading={query.isLoading} dataSource={query.data?.items} pagination={{ current: page, total: query.data?.total, pageSize: 20, onChange: setPage }} columns={[
        { title: "文档", dataIndex: "title", render: (title, row) => <div><Typography.Text strong>{title}</Typography.Text><br /><Typography.Text type="secondary">{row.filename}</Typography.Text></div> },
        { title: "分类 / 标签", render: (_, row) => <Space wrap>{row.category && <Tag>{row.category}</Tag>}{row.tags.map((tag: string) => <Tag key={tag} color="blue">{tag}</Tag>)}</Space> },
        { title: "状态", dataIndex: "status", render: (value) => <Tag color={statusMap[value as keyof typeof statusMap][1]}>{statusMap[value as keyof typeof statusMap][0]}</Tag> },
        { title: "片段", dataIndex: "chunk_count", width: 90 },
        { title: "上传时间", dataIndex: "created_at", render: (value) => dayjs(value).format("YYYY-MM-DD HH:mm") },
        { title: "操作", width: 240, render: (_, row) => <Space><Button type="link" href={`/api/documents/${row.id}/file`} target="_blank">下载</Button><Button type="link" onClick={() => { setEditDoc(row); editForm.setFieldsValue({ title: row.title, category: row.category, tags: row.tags.join(", ") }); }}>编辑</Button><Upload showUploadList={false} beforeUpload={(file) => replace(row.id, file)} disabled={["pending", "parsing"].includes(row.status)}><Button type="link">替换</Button></Upload><Popconfirm title="确认删除文档及全部向量？" onConfirm={() => remove(row.id)} disabled={["pending", "parsing"].includes(row.status)}><Button type="text" danger icon={<DeleteOutlined />} disabled={["pending", "parsing"].includes(row.status)} /></Popconfirm></Space> },
      ]} expandable={{ expandedRowRender: (row) => row.error_message ? <Alert type="error" message={row.error_message} /> : <Typography.Text type="secondary">文件大小 {(row.file_size / 1024).toFixed(1)} KiB · 修订 {row.revision}</Typography.Text> }} />
    </Card>
    <Modal title="上传知识文档" open={open} onCancel={() => setOpen(false)} onOk={() => form.submit()} confirmLoading={upload.isPending} okText="开始解析">
      <Form form={form} layout="vertical" onFinish={(values) => upload.mutate(values)}>
        <Form.Item name="file" rules={[{ required: true }]}><Upload.Dragger accept=".md,.pdf,.docx" maxCount={1} fileList={files} beforeUpload={() => false} onChange={({ fileList }) => setFiles(fileList)}><p className="ant-upload-drag-icon"><InboxOutlined /></p><p>拖入或点击选择 Markdown、PDF、Word</p></Upload.Dragger></Form.Item>
        <Form.Item name="title" label="标题" rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="category" label="分类"><Input placeholder="例如：部署手册" /></Form.Item>
        <Form.Item name="tags" label="标签"><Input placeholder="逗号分隔，例如：CI/CD, 后端" /></Form.Item>
      </Form>
    </Modal>
    <Modal title="编辑文档信息" open={!!editDoc} onCancel={() => setEditDoc(undefined)} onOk={() => editForm.submit()}><Form form={editForm} layout="vertical" onFinish={saveMetadata}><Form.Item name="title" label="标题" rules={[{ required: true }]}><Input /></Form.Item><Form.Item name="category" label="分类"><Input /></Form.Item><Form.Item name="tags" label="标签"><Input placeholder="逗号分隔" /></Form.Item></Form></Modal>
  </div>;
}
