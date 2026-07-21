import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  EyeOutlined,
  MessageOutlined,
} from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import {
  Alert,
  Button,
  Card,
  Col,
  Drawer,
  Input,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { TableProps } from "antd";
import dayjs from "dayjs";
import { useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type {
  FeedbackAdminItem,
  FeedbackSummary,
  Page,
} from "../types";

const ratingLabels = {
  helpful: { color: "success", label: "有帮助" },
  wrong: { color: "error", label: "有误" },
} as const;

export default function FeedbackPage() {
  const { user } = useAuth();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [rating, setRating] = useState<string>();
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [selected, setSelected] = useState<FeedbackAdminItem>();

  const summary = useQuery({
    queryKey: ["feedback-summary"],
    queryFn: () => api<FeedbackSummary>("/api/feedback/summary"),
    enabled: user?.role === "admin",
  });
  const feedback = useQuery({
    queryKey: ["feedback", page, pageSize, rating, keyword],
    enabled: user?.role === "admin",
    queryFn: () => {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      });
      if (rating) params.set("rating", rating);
      if (keyword) params.set("keyword", keyword);
      return api<Page<FeedbackAdminItem>>(`/api/feedback?${params}`);
    },
  });

  if (user?.role !== "admin") return <Navigate to="/chat" replace />;

  const columns: TableProps<FeedbackAdminItem>["columns"] = [
    {
      title: "评价",
      dataIndex: "rating",
      width: 110,
      render: (value: FeedbackAdminItem["rating"]) => {
        const meta = ratingLabels[value];
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    {
      title: "用户",
      dataIndex: "username",
      width: 130,
      render: (value: string) => <Typography.Text strong>{value}</Typography.Text>,
    },
    {
      title: "问题",
      dataIndex: "question",
      render: (value: string) => (
        <Typography.Paragraph ellipsis={{ rows: 2 }} className="feedback-cell-text">
          {value || "—"}
        </Typography.Paragraph>
      ),
    },
    {
      title: "补充原因",
      dataIndex: "comment",
      render: (value?: string | null) => (
        <Typography.Paragraph
          ellipsis={{ rows: 2 }}
          className="feedback-cell-text"
          type={value ? undefined : "secondary"}
        >
          {value || "未补充"}
        </Typography.Paragraph>
      ),
    },
    {
      title: "更新时间",
      dataIndex: "updated_at",
      width: 160,
      render: (value: string) => dayjs(value).format("YYYY-MM-DD HH:mm"),
    },
    {
      title: "操作",
      width: 100,
      render: (_value, row) => (
        <Button type="link" icon={<EyeOutlined />} onClick={() => setSelected(row)}>
          详情
        </Button>
      ),
    },
  ];

  return (
    <div data-testid="feedback-management-page">
      <div className="page-header">
        <div>
          <span className="eyebrow">QUALITY SIGNALS</span>
          <Typography.Title level={2}>反馈管理</Typography.Title>
          <Typography.Text type="secondary">
            查看员工对回答的评价与补充说明，定位知识缺口和错误答案
          </Typography.Text>
        </div>
      </div>

      <Row gutter={16} className="feedback-summary-row">
        <Col span={6}>
          <Card className="surface-card" loading={summary.isLoading}>
            <Statistic title="反馈总数" value={summary.data?.total || 0} prefix={<MessageOutlined />} />
          </Card>
        </Col>
        <Col span={6}>
          <Card className="surface-card" loading={summary.isLoading}>
            <Statistic
              title="有帮助"
              value={summary.data?.helpful || 0}
              prefix={<CheckCircleOutlined />}
              valueStyle={{ color: "#16803c" }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card className="surface-card" loading={summary.isLoading}>
            <Statistic
              title="有误"
              value={summary.data?.wrong || 0}
              prefix={<CloseCircleOutlined />}
              valueStyle={{ color: "#cf1322" }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card className="surface-card" loading={summary.isLoading}>
            <Statistic
              title="有帮助占比"
              value={summary.data?.helpful_rate || 0}
              precision={1}
              suffix="%"
            />
          </Card>
        </Col>
      </Row>

      <Card className="surface-card">
        <div className="feedback-toolbar">
          <Space wrap>
            <Select
              aria-label="评价筛选"
              allowClear
              placeholder="全部评价"
              value={rating}
              style={{ width: 140 }}
              options={[
                { value: "helpful", label: "有帮助" },
                { value: "wrong", label: "有误" },
              ]}
              onChange={(value) => {
                setRating(value);
                setPage(1);
              }}
            />
            <Input.Search
              allowClear
              value={keywordInput}
              placeholder="搜索用户、问题、回答或原因"
              style={{ width: 340 }}
              onChange={(event) => setKeywordInput(event.target.value)}
              onSearch={(value) => {
                setKeyword(value.trim());
                setPage(1);
              }}
            />
          </Space>
          <Typography.Text type="secondary">
            共 {feedback.data?.total || 0} 条
          </Typography.Text>
        </div>

        {feedback.isError && (
          <Alert
            type="error"
            showIcon
            message="反馈数据加载失败"
            description={(feedback.error as Error).message}
            className="feedback-load-error"
          />
        )}
        <Table<FeedbackAdminItem>
          rowKey="id"
          loading={feedback.isLoading}
          dataSource={feedback.data?.items || []}
          columns={columns}
          pagination={{
            current: page,
            pageSize,
            total: feedback.data?.total || 0,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条反馈`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize === pageSize ? nextPage : 1);
              setPageSize(nextPageSize);
            },
          }}
        />
      </Card>

      <Drawer
        title="反馈详情"
        open={!!selected}
        width={620}
        onClose={() => setSelected(undefined)}
      >
        {selected && (
          <Space direction="vertical" size="large" className="feedback-detail">
            <Space wrap>
              <Tag color={ratingLabels[selected.rating].color}>
                {ratingLabels[selected.rating].label}
              </Tag>
              <Typography.Text strong>{selected.username}</Typography.Text>
              <Typography.Text type="secondary">
                {dayjs(selected.updated_at).format("YYYY-MM-DD HH:mm:ss")}
              </Typography.Text>
            </Space>
            <div>
              <Typography.Text type="secondary">会话</Typography.Text>
              <Typography.Paragraph>{selected.conversation_title}</Typography.Paragraph>
            </div>
            <div>
              <Typography.Text type="secondary">用户问题</Typography.Text>
              <Typography.Paragraph className="feedback-detail-block">
                {selected.question || "—"}
              </Typography.Paragraph>
            </div>
            <div>
              <Typography.Text type="secondary">系统回答</Typography.Text>
              <Typography.Paragraph className="feedback-detail-block">
                {selected.answer}
              </Typography.Paragraph>
            </div>
            <div>
              <Typography.Text type="secondary">补充原因</Typography.Text>
              <Typography.Paragraph className="feedback-detail-block feedback-comment-block">
                {selected.comment || "用户未补充原因"}
              </Typography.Paragraph>
            </div>
          </Space>
        )}
      </Drawer>
    </div>
  );
}
