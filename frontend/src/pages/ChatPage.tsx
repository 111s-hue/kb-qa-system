import {
  DislikeOutlined,
  EditOutlined,
  FileTextOutlined,
  LikeOutlined,
  PlusOutlined,
  ReloadOutlined,
  SendOutlined,
  StopOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  App,
  Button,
  Card,
  Drawer,
  Empty,
  Input,
  List,
  Modal,
  Space,
  Spin,
  Tag,
  Typography,
} from "antd";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, streamQuestion } from "../api";
import type {
  ChunkContext,
  Citation,
  Conversation,
  MessageItem,
  Page,
} from "../types";

type FeedbackRating = "helpful" | "wrong";

interface FeedbackResult {
  status: string;
  rating: FeedbackRating;
  comment: string | null;
}

export default function ChatPage() {
  const { conversationId } = useParams();
  const currentId = conversationId ? Number(conversationId) : undefined;
  const navigate = useNavigate();
  const client = useQueryClient();
  const { message: toast } = App.useApp();

  const [question, setQuestion] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [liveMessages, setLiveMessages] = useState<MessageItem[]>([]);
  const [source, setSource] = useState<Citation>();
  const [sourceContext, setSourceContext] = useState<ChunkContext>();
  const [editingQuestion, setEditingQuestion] = useState<string>();
  const [editedText, setEditedText] = useState("");
  const [feedbackPendingId, setFeedbackPendingId] = useState<number>();
  const [wrongFeedback, setWrongFeedback] = useState<{
    messageId: number;
    comment: string;
  }>();
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const conversations = useQuery({
    queryKey: ["conversations"],
    queryFn: () =>
      api<Page<Conversation>>("/api/conversations?page_size=100"),
  });
  const history = useQuery({
    queryKey: ["messages", currentId],
    enabled: !!currentId,
    queryFn: () =>
      api<Page<MessageItem>>(
        `/api/conversations/${currentId}/messages?page_size=100`,
      ),
  });

  useEffect(() => {
    setLiveMessages(history.data?.items || []);
  }, [history.data]);
  useEffect(() => {
    if (!history.data) setLiveMessages([]);
  }, [currentId, history.data]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [liveMessages]);

  const createConversation = async () => {
    const row = await api<Conversation>("/api/conversations", {
      method: "POST",
      body: JSON.stringify({ title: "新对话" }),
    });
    await client.invalidateQueries({ queryKey: ["conversations"] });
    navigate(`/chat/${row.id}`);
    return row.id;
  };

  const submitQuestion = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || streaming) return;
    let id = currentId;
    if (!id) id = await createConversation();

    setStreaming(true);
    const controller = new AbortController();
    abortRef.current = controller;
    const now = new Date().toISOString();
    setLiveMessages((items) => [
      ...items,
      {
        id: -Date.now(),
        role: "user",
        content: text,
        status: "completed",
        is_rejected: false,
        created_at: now,
      },
      {
        id: 0,
        role: "assistant",
        content: "",
        status: "streaming",
        is_rejected: false,
        citations: [],
        created_at: now,
      },
    ]);

    try {
      await streamQuestion(id, text, controller.signal, ({ event, data }) => {
        if (event === "meta") {
          setLiveMessages((items) =>
            items.map((item, index) =>
              index === items.length - 1
                ? {
                    ...item,
                    id: data.message_id as number,
                    citations: data.citations as Citation[],
                  }
                : item,
            ),
          );
        }
        if (event === "token") {
          setLiveMessages((items) =>
            items.map((item, index) =>
              index === items.length - 1
                ? { ...item, content: item.content + String(data.text || "") }
                : item,
            ),
          );
        }
        if (event === "done") {
          setLiveMessages((items) =>
            items.map((item, index) =>
              index === items.length - 1
                ? {
                    ...item,
                    status: "completed",
                    latency_ms: data.latency_ms as number,
                  }
                : item,
            ),
          );
        }
        if (event === "error") {
          const errorText = String(data.message || "回答生成失败，请稍后重试");
          setLiveMessages((items) =>
            items.map((item, index) =>
              index === items.length - 1
                ? {
                    ...item,
                    content: item.content
                      ? `${item.content}\n\n（回答中断：${errorText}）`
                      : errorText,
                    status: "failed",
                  }
                : item,
            ),
          );
          toast.error(errorText);
        }
      });
    } catch (error) {
      if (!controller.signal.aborted) toast.error((error as Error).message);
    } finally {
      setStreaming(false);
      abortRef.current = null;
      client.invalidateQueries({ queryKey: ["messages", id] });
      client.invalidateQueries({ queryKey: ["conversations"] });
    }
  };

  const sendComposerQuestion = () => {
    const text = question.trim();
    if (!text) return;
    setQuestion("");
    void submitQuestion(text);
  };

  const openEditor = (text: string) => {
    setEditingQuestion(text);
    setEditedText(text);
  };

  const sendEditedQuestion = () => {
    const text = editedText.trim();
    if (!text || streaming) return;
    setEditingQuestion(undefined);
    setEditedText("");
    void submitQuestion(text);
  };

  const showSource = async (
    citation: Citation,
    messageId: number,
    index: number,
  ) => {
    setSource(citation);
    setSourceContext(undefined);
    api<ChunkContext>(`/api/chunks/${citation.chunk_id}`)
      .then(setSourceContext)
      .catch(() => undefined);
    await api(`/api/messages/${messageId}/citation-clicks`, {
      method: "POST",
      body: JSON.stringify({ citation_index: index, chunk_id: citation.chunk_id }),
    }).catch(() => undefined);
  };

  const updateFeedbackState = (
    messageId: number,
    rating: FeedbackRating,
    comment?: string | null,
  ) => {
    const update = (item: MessageItem) =>
      item.id === messageId
        ? {
            ...item,
            feedback_rating: rating,
            feedback_comment: comment || undefined,
          }
        : item;
    setLiveMessages((items) => items.map(update));
    if (currentId) {
      client.setQueryData<Page<MessageItem>>(
        ["messages", currentId],
        (page) =>
          page ? { ...page, items: page.items.map(update) } : page,
      );
    }
  };

  const saveFeedback = async (
    messageId: number,
    rating: FeedbackRating,
    comment?: string,
  ) => {
    if (feedbackPendingId !== undefined) return;
    setFeedbackPendingId(messageId);
    try {
      const result = await api<FeedbackResult>(
        `/api/messages/${messageId}/feedback`,
        {
          method: "PUT",
          body: JSON.stringify({ rating, comment: comment?.trim() || null }),
        },
      );
      updateFeedbackState(messageId, result.rating, result.comment);
      setWrongFeedback(undefined);
      toast.success(
        result.rating === "helpful"
          ? "已标记为有帮助"
          : "已提交问题反馈",
      );
    } catch (error) {
      toast.error(`反馈提交失败：${(error as Error).message}`);
    } finally {
      setFeedbackPendingId(undefined);
    }
  };

  return (
    <div className="chat-layout">
      <Card className="conversation-panel" styles={{ body: { padding: 12 } }}>
        <Button
          block
          type="primary"
          ghost
          icon={<PlusOutlined />}
          onClick={() => void createConversation()}
        >
          新建对话
        </Button>
        <List
          className="conversation-list"
          loading={conversations.isLoading}
          dataSource={conversations.data?.items || []}
          locale={{ emptyText: "暂无对话" }}
          renderItem={(item) => (
            <List.Item
              className={item.id === currentId ? "active-conversation" : ""}
              onClick={() => navigate(`/chat/${item.id}`)}
            >
              <Typography.Text ellipsis>{item.title}</Typography.Text>
            </List.Item>
          )}
        />
      </Card>

      <div className="chat-main">
        <div className="chat-header">
          <div>
            <span className="eyebrow">GROUNDED ANSWERS</span>
            <Typography.Title level={3}>知识问答</Typography.Title>
          </div>
          <Tag color="green">仅依据内部知识库</Tag>
        </div>

        <div className="message-scroll">
          {!currentId && liveMessages.length === 0 ? (
            <div className="chat-empty">
              <div className="empty-orb">K</div>
              <Typography.Title level={2}>今天想了解什么？</Typography.Title>
              <Typography.Text type="secondary">
                答案会附带来源；资料不足时系统会明确拒绝回答。
              </Typography.Text>
            </div>
          ) : history.isLoading ? (
            <Spin />
          ) : liveMessages.length === 0 ? (
            <Empty description="发送第一条问题开始对话" />
          ) : (
            liveMessages.map((item, itemIndex) => (
              <div
                key={`${item.id}-${itemIndex}`}
                className={`message-row ${item.role}`}
              >
                <div className="message-bubble">
                  <Typography.Paragraph>
                    {item.content ||
                      (item.status === "streaming" ? (
                        <Spin size="small" />
                      ) : item.status === "failed" ? (
                        "回答已停止"
                      ) : (
                        ""
                      ))}
                  </Typography.Paragraph>

                  {item.role === "user" && (
                    <Space size={2} className="user-message-actions">
                      <Button
                        type="text"
                        size="small"
                        icon={<ReloadOutlined />}
                        disabled={streaming}
                        onClick={() => void submitQuestion(item.content)}
                      >
                        重试
                      </Button>
                      <Button
                        type="text"
                        size="small"
                        icon={<EditOutlined />}
                        disabled={streaming}
                        onClick={() => openEditor(item.content)}
                      >
                        编辑
                      </Button>
                    </Space>
                  )}

                  {item.role === "assistant" && !!item.citations?.length && (
                    <Space wrap className="citations">
                      {item.citations.map((citation, index) => (
                        <Button
                          key={citation.source_id}
                          size="small"
                          icon={<FileTextOutlined />}
                          onClick={() => showSource(citation, item.id, index)}
                        >
                          {citation.source_id} · {citation.document_title}
                        </Button>
                      ))}
                    </Space>
                  )}

                  {item.role === "assistant" && item.status === "completed" && (
                    <div className="answer-meta">
                      <Space>
                        <Button
                          type={
                            item.feedback_rating === "helpful"
                              ? "primary"
                              : "text"
                          }
                          size="small"
                          icon={<LikeOutlined />}
                          loading={feedbackPendingId === item.id}
                          disabled={
                            feedbackPendingId !== undefined &&
                            feedbackPendingId !== item.id
                          }
                          aria-pressed={item.feedback_rating === "helpful"}
                          onClick={() =>
                            void saveFeedback(item.id, "helpful")
                          }
                        >
                          {item.feedback_rating === "helpful"
                            ? "已选：有帮助"
                            : "有帮助"}
                        </Button>
                        <Button
                          type={
                            item.feedback_rating === "wrong"
                              ? "primary"
                              : "text"
                          }
                          danger={item.feedback_rating === "wrong"}
                          size="small"
                          icon={<DislikeOutlined />}
                          disabled={feedbackPendingId !== undefined}
                          aria-pressed={item.feedback_rating === "wrong"}
                          onClick={() =>
                            setWrongFeedback({
                              messageId: item.id,
                              comment: item.feedback_comment || "",
                            })
                          }
                        >
                          {item.feedback_rating === "wrong"
                            ? "已选：有误"
                            : "有误"}
                        </Button>
                      </Space>
                      {!!item.latency_ms && (
                        <Typography.Text type="secondary">
                          首字 {item.latency_ms}ms
                        </Typography.Text>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={bottomRef} />
        </div>

        <div className="composer">
          <Input.TextArea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            autoSize={{ minRows: 1, maxRows: 5 }}
            placeholder="输入问题，Enter 发送，Shift+Enter 换行"
            onPressEnter={(event) => {
              if (!event.shiftKey) {
                event.preventDefault();
                sendComposerQuestion();
              }
            }}
          />
          {streaming ? (
            <Button
              danger
              icon={<StopOutlined />}
              onClick={() => abortRef.current?.abort()}
            >
              停止
            </Button>
          ) : (
            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={sendComposerQuestion}
            >
              发送
            </Button>
          )}
        </div>
      </div>

      <Drawer
        title={source?.document_title}
        open={!!source}
        onClose={() => setSource(undefined)}
        width={560}
        extra={
          source && (
            <Button
              href={`/api/documents/${source.document_id}/file#page=${source.page_number || 1}`}
              target="_blank"
            >
              打开原文
            </Button>
          )
        }
      >
        <Space wrap>
          {source?.heading_path && <Tag>{source.heading_path}</Tag>}
          {source?.page_number && (
            <Tag color="blue">第 {source.page_number} 页</Tag>
          )}
          {source?.start_line && (
            <Tag color="purple">第 {source.start_line} 行</Tag>
          )}
          <Tag>相关度 {source?.score}</Tag>
        </Space>
        {sourceContext?.previous_content && (
          <>
            <Typography.Text type="secondary">上一片段</Typography.Text>
            <Typography.Paragraph className="source-neighbor">
              {sourceContext.previous_content}
            </Typography.Paragraph>
          </>
        )}
        <Typography.Text strong>命中片段</Typography.Text>
        <Typography.Paragraph className="source-snippet">
          {sourceContext?.content || source?.snippet}
        </Typography.Paragraph>
        {sourceContext?.next_content && (
          <>
            <Typography.Text type="secondary">下一片段</Typography.Text>
            <Typography.Paragraph className="source-neighbor">
              {sourceContext.next_content}
            </Typography.Paragraph>
          </>
        )}
      </Drawer>

      <Modal
        title="编辑问题并重新发送"
        open={editingQuestion !== undefined}
        okText="重新发送"
        cancelText="取消"
        okButtonProps={{ disabled: streaming || !editedText.trim() }}
        onOk={sendEditedQuestion}
        onCancel={() => {
          setEditingQuestion(undefined);
          setEditedText("");
        }}
      >
        <Typography.Paragraph type="secondary">
          原问题会保留，修改后的内容将作为一条新问题发送。
        </Typography.Paragraph>
        <Input.TextArea
          value={editedText}
          onChange={(event) => setEditedText(event.target.value)}
          autoSize={{ minRows: 4, maxRows: 10 }}
          maxLength={4000}
          showCount
          autoFocus
        />
      </Modal>

      <Modal
        className="feedback-modal"
        title="这条回答哪里有问题？"
        open={wrongFeedback !== undefined}
        okText="提交反馈"
        cancelText="取消"
        confirmLoading={feedbackPendingId !== undefined}
        onOk={() =>
          wrongFeedback &&
          void saveFeedback(
            wrongFeedback.messageId,
            "wrong",
            wrongFeedback.comment,
          )
        }
        onCancel={() => setWrongFeedback(undefined)}
      >
        <Typography.Paragraph type="secondary">
          补充原因是可选的，它能帮助管理员更准确地改进知识库和回答质量。
        </Typography.Paragraph>
        <Input.TextArea
          value={wrongFeedback?.comment || ""}
          onChange={(event) =>
            setWrongFeedback((value) =>
              value ? { ...value, comment: event.target.value } : value,
            )
          }
          placeholder="例如：引用与答案不一致、答案遗漏重点、内容不准确……"
          autoSize={{ minRows: 4, maxRows: 8 }}
          maxLength={1000}
          showCount
          autoFocus
        />
      </Modal>
    </div>
  );
}
