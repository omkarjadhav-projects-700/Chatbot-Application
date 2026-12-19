import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";

describe("sign-in screen", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("offers GitHub sign-in when the visitor has no session", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error: { message: "Sign-in required" } }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    render(<App />);
    expect(await screen.findByRole("link", { name: /continue with github/i })).toHaveAttribute(
      "href",
      "/api/v1/auth/github/login",
    );
  });

  it("creates a conversation, sends a question, and displays its checked source", async () => {
    const conversation = {
      id: "f7df55be-54f1-4a62-a188-bf67ecf975de",
      title: "New conversation",
      created_at: "2026-12-10T10:00:00Z",
      updated_at: "2026-12-10T10:00:00Z",
    };
    const userMessage = {
      id: "826d6d49-3495-43b3-a45e-044f3033d32a",
      role: "user",
      content: "What changed in the latest report?",
      sources: [],
      created_at: "2026-12-10T10:00:01Z",
    };
    const assistantMessage = {
      id: "504824e6-40d4-4b0d-99df-0f47ec68fc3e",
      role: "assistant",
      content: "The report lists three sources.",
      sources: [
        {
          title: "Official report",
          url: "https://example.com/report",
          snippet: "A source checked by the research assistant.",
          published_date: "2026-12-09",
        },
      ],
      created_at: "2026-12-10T10:00:02Z",
    };
    let messages: typeof userMessage[] | typeof assistantMessage[] = [];
    let releaseMessage: (() => void) | undefined;
    const respond = (data: unknown, status = 200) =>
      new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
      });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const path = new URL(String(input), window.location.origin).pathname;
        const method = (init?.method ?? "GET").toUpperCase();
        if (path === "/api/v1/auth/me") {
          return respond({ id: "123", username: "researcher", display_name: null, avatar_url: null });
        }
        if (path === "/api/v1/auth/csrf") return respond({ csrf_token: "csrf-token" });
        if (path === "/api/v1/conversations" && method === "GET") {
          return respond({ items: [], limit: 100, offset: 0, total: 0 });
        }
        if (path === "/api/v1/conversations" && method === "POST") return respond(conversation, 201);
        if (path.endsWith("/messages") && method === "GET") {
          return respond({ conversation_id: conversation.id, items: messages, limit: 100, offset: 0, total: messages.length });
        }
        if (path.endsWith("/messages") && method === "POST") {
          messages = [userMessage, assistantMessage];
          await new Promise<void>((resolve) => {
            releaseMessage = resolve;
          });
          return respond(
            { user_message: userMessage, assistant_message: assistantMessage, search_warning: null },
            201,
          );
        }
        throw new Error(`Unexpected request: ${method} ${path}`);
      }),
    );

    render(<App />);
    const input = await screen.findByRole("textbox", { name: /ask a question/i });
    fireEvent.change(input, { target: { value: userMessage.content } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /new conversation/i })[0]).toBeDisabled();
    });
    releaseMessage?.();

    await waitFor(() => {
      expect(screen.getAllByText(assistantMessage.content)).toHaveLength(1);
    });
    expect(screen.getByRole("link", { name: /official report/i })).toHaveAttribute(
      "href",
      "https://example.com/report",
    );
    expect(screen.getAllByText(userMessage.content)).toHaveLength(1);
  });
});
