import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, streamQuestion } from "./api";

describe("API client", () => {
  beforeEach(() => {
    Object.defineProperty(globalThis, "document", {
      configurable: true,
      value: { cookie: "kbqa_csrf=token%20value" },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends credentials and the double-submit CSRF token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(api("/api/example", { method: "POST", body: "{}" })).resolves.toEqual({ ok: true });
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).get("X-CSRF-Token")).toBe("token value");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("maps the common error envelope to ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ message: "没有权限" }), {
          status: 403,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(api("/api/admin")).rejects.toEqual(new ApiError(403, "没有权限"));
  });

  it("parses POST SSE frames split across network chunks", async () => {
    const encoder = new TextEncoder();
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode('event: meta\ndata: {"message_id": 7}\n'));
        controller.enqueue(encoder.encode('\nevent: token\ndata: {"text": "你"}\n\n'));
        controller.enqueue(encoder.encode('event: done\ndata: {"latency_ms": 42}\n\n'));
        controller.close();
      },
    });
    const fetchMock = vi.fn().mockResolvedValue(new Response(body, { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const events: Array<{ event: string; data: Record<string, unknown> }> = [];

    await streamQuestion(3, "问题", new AbortController().signal, (event) => events.push(event));

    expect(events).toEqual([
      { event: "meta", data: { message_id: 7 } },
      { event: "token", data: { text: "你" } },
      { event: "done", data: { latency_ms: 42 } },
    ]);
    const [path, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/api/conversations/3/messages");
    expect(new Headers(init.headers).get("X-CSRF-Token")).toBe("token value");
  });
});
