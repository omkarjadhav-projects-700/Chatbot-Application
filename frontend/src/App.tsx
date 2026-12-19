import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type { Conversation, Message, ModelProvider, ProviderOption, User } from "./types";

const PROVIDER_STORAGE_KEY = "benzene.model-provider";

function savedProvider(): ModelProvider {
  return window.localStorage.getItem(PROVIDER_STORAGE_KEY) === "groq" ? "groq" : "openrouter";
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(
    new Date(value),
  );
}

function sourceDomain(value: string): string {
  try {
    return new URL(value).hostname.replace(/^www\./, "");
  } catch {
    return value;
  }
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [conversationSearch, setConversationSearch] = useState("");
  const [provider, setProvider] = useState<ModelProvider>(savedProvider);
  const [providerOptions, setProviderOptions] = useState<ProviderOption[]>([]);

  const activeConversation = useMemo(
    () => conversations.find((item) => item.id === activeId) ?? null,
    [activeId, conversations],
  );
  const filteredConversations = useMemo(() => {
    const query = conversationSearch.trim().toLocaleLowerCase();
    return query
      ? conversations.filter((item) => item.title.toLocaleLowerCase().includes(query))
      : conversations;
  }, [conversationSearch, conversations]);

  const refreshConversations = useCallback(async () => {
    const page = await api.conversations();
    setConversations(page.items);
    return page.items;
  }, []);

  useEffect(() => {
    let mounted = true;
    api
      .currentUser()
      .then(async (current) => {
        if (!mounted) return;
        setUser(current);
        try {
          const options = await api.providers();
          if (!mounted) return;
          setProviderOptions(options);
          const selected = options.find(
            (option) => option.id === savedProvider() && option.available,
          );
          const preferred =
            selected?.id ?? options.find((option) => option.available)?.id ?? "openrouter";
          setProvider(preferred);
          window.localStorage.setItem(PROVIDER_STORAGE_KEY, preferred);
        } catch {
          if (mounted) setProviderOptions([]);
        }
        const items = await refreshConversations();
        if (mounted && items.length > 0) setActiveId(items[0].id);
      })
      .catch(() => {
        if (mounted) setUser(null);
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [refreshConversations]);

  useEffect(() => {
    if (!activeId) {
      setMessages([]);
      return;
    }
    let mounted = true;
    api
      .messages(activeId)
      .then((page) => mounted && setMessages(page.items))
      .catch((reason: Error) => mounted && setError(reason.message));
    return () => {
      mounted = false;
    };
  }, [activeId]);

  async function startConversation() {
    setError(null);
    setConversationSearch("");
    try {
      const conversation = await api.createConversation();
      setConversations((current) => [conversation, ...current]);
      setActiveId(conversation.id);
      setMessages([]);
      setMobileSidebarOpen(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create a conversation.");
    }
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || sending) return;
    setError(null);
    setSending(true);
    const temporaryId = `pending-${Date.now()}`;
    const pending: Message = {
      id: temporaryId,
      role: "user",
      content,
      sources: [],
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, pending]);
    setDraft("");
    let conversationId = activeId;
    try {
      if (!conversationId) {
        const created = await api.createConversation();
        conversationId = created.id;
        setConversations((current) => [created, ...current]);
      }
      const response = await api.sendMessage(conversationId, content, provider);
      setMessages((current) => [
        ...current.filter((message) => message.id !== temporaryId),
        response.user_message,
        response.assistant_message,
      ]);
      if (!activeId && conversationId) setActiveId(conversationId);
      try {
        await refreshConversations();
      } catch {
        setError("Your message was saved, but the conversation list could not refresh.");
      }
    } catch (reason) {
      setMessages((current) => current.filter((message) => message.id !== temporaryId));
      setDraft(content);
      if (!activeId && conversationId) setActiveId(conversationId);
      setError(reason instanceof Error ? reason.message : "The response could not be completed.");
    } finally {
      setSending(false);
    }
  }

  function changeProvider(nextProvider: ModelProvider) {
    setProvider(nextProvider);
    window.localStorage.setItem(PROVIDER_STORAGE_KEY, nextProvider);
  }

  async function removeConversation(id: string) {
    if (!window.confirm("Delete this conversation and its messages?")) return;
    setError(null);
    try {
      await api.deleteConversation(id);
      const remaining = conversations.filter((item) => item.id !== id);
      setConversations(remaining);
      if (activeId === id) {
        setActiveId(remaining[0]?.id ?? null);
        setMessages([]);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete that conversation.");
    }
  }

  async function signOut() {
    try {
      await api.logout();
    } finally {
      setUser(null);
      setConversations([]);
      setMessages([]);
      setActiveId(null);
    }
  }

  if (loading) {
    return <main className="loading-screen" aria-live="polite">Opening your research desk…</main>;
  }

  if (!user) {
    return (
      <main className="login-screen">
        <a href="/" className="login-brand" aria-label="Benzene home">
          <BenzeneMark className="benzene-mark" />
          <span>Benzene</span>
        </a>
        <section className="login-panel" aria-labelledby="login-title">
          <p className="eyebrow">A quieter place to think</p>
          <h1 id="login-title">Sign in to Benzene</h1>
          <p className="login-copy">
            Continue with GitHub to explore questions, keep your conversations, and revisit the sources behind each answer.
          </p>
          <a className="github-button" href="/api/v1/auth/github/login">
            <GithubMark />
            Continue with GitHub
          </a>
          <div className="login-divider"><span />Private to your account<span /></div>
          <p className="login-note">New to Benzene? Your account is created securely through GitHub.</p>
        </section>
        <p className="login-footer">Thoughtful answers begin with good questions.</p>
      </main>
    );
  }

  return (
    <main className="app-shell">
      {mobileSidebarOpen && (
        <button
          className="sidebar-backdrop"
          type="button"
          aria-label="Close conversation list"
          onClick={() => setMobileSidebarOpen(false)}
        />
      )}
      <aside className={`sidebar ${mobileSidebarOpen ? "sidebar-open" : ""}`}>
        <div className="sidebar-top">
          <a href="/" className="wordmark" aria-label="Benzene home">
            <BenzeneMark className="benzene-mark" />
            <span className="wordmark-copy">Benzene<span>Research chat</span></span>
          </a>
          <button
            className="icon-button mobile-close"
            type="button"
            aria-label="Close conversation list"
            onClick={() => setMobileSidebarOpen(false)}
          >×</button>
          <button className="new-chat-button" type="button" onClick={startConversation} disabled={sending}>
            <span aria-hidden="true">＋</span> New conversation
          </button>
        </div>

        <div className="conversation-heading">
          <span>Conversations</span>
          <span className="conversation-count">{conversations.length}</span>
        </div>
        {conversations.length > 0 && (
          <label className="conversation-search">
            <SearchMark />
            <input
              type="search"
              aria-label="Search conversations"
              placeholder="Find a conversation"
              value={conversationSearch}
              onChange={(event) => setConversationSearch(event.target.value)}
            />
          </label>
        )}
        <nav className="conversation-list" aria-label="Your conversations">
          {conversations.length === 0 ? (
            <div className="empty-sidebar">
              <span className="empty-sidebar-mark" aria-hidden="true">↳</span>
              <p>Your research threads will collect here.</p>
            </div>
          ) : filteredConversations.length === 0 ? (
            <p className="empty-sidebar">No conversations match “{conversationSearch}”.</p>
          ) : filteredConversations.map((conversation) => (
            <div
              className={`conversation-row ${activeId === conversation.id ? "selected" : ""}`}
              key={conversation.id}
            >
              <button
                className="conversation-select"
                type="button"
                disabled={sending}
                onClick={() => {
                  setActiveId(conversation.id);
                  setMobileSidebarOpen(false);
                }}
                aria-current={activeId === conversation.id ? "page" : undefined}
              >
                <span className="conversation-marker" aria-hidden="true" />
                <span className="conversation-title">{conversation.title}</span>
                <span className="conversation-date">{formatDate(conversation.updated_at)}</span>
              </button>
              <button
                className="conversation-delete"
                type="button"
                disabled={sending}
                aria-label={`Delete ${conversation.title}`}
                onClick={() => removeConversation(conversation.id)}
              >×</button>
            </div>
          ))}
        </nav>

        <div className="account-card">
          {user.avatar_url ? (
            <img className="avatar" src={user.avatar_url} alt="" />
          ) : <span className="avatar avatar-fallback">{user.username.slice(0, 1).toUpperCase()}</span>}
          <div className="account-copy">
            <span className="account-name">{user.display_name || user.username}</span>
            <span className="account-handle">@{user.username}</span>
          </div>
          <button className="signout-button" type="button" onClick={signOut} disabled={sending}>Sign out</button>
        </div>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            type="button"
            aria-label="Open conversation list"
            onClick={() => setMobileSidebarOpen(true)}
          >☰</button>
          <div className="topbar-context">
            <BenzeneMark className="benzene-mark topbar-mark" />
            <span>Benzene</span>
            <span className="topbar-divider" aria-hidden="true">/</span>
            <span className="topbar-section">Research</span>
          </div>
          <div className="topbar-actions">
            <label className="provider-control">
              <span>Provider</span>
              <select
                aria-label="Model provider"
                value={provider}
                onChange={(event) => changeProvider(event.target.value as ModelProvider)}
                disabled={sending || providerOptions.length === 0}
              >
                {providerOptions.map((option) => (
                  <option key={option.id} value={option.id} disabled={!option.available}>
                    {option.available ? option.name : `${option.name} · needs setup`}
                  </option>
                ))}
              </select>
            </label>
            <div className="topbar-mode"><LockMark /> Private workspace</div>
          </div>
        </header>

        <div className="chat-column">
          <div className="conversation-meta">
            <div>
              <p className="eyebrow">Conversation</p>
              <h1>{activeConversation?.title ?? "A new line of inquiry"}</h1>
            </div>
            <span className="privacy-label"><LockMark /> Private to you</span>
          </div>

          <div className="messages" aria-live="polite" aria-label="Conversation messages">
            {messages.length === 0 && !sending ? (
              <div className="welcome-note">
                <div className="welcome-glyph" aria-hidden="true"><BenzeneMark className="benzene-mark welcome-mark" /></div>
                <p className="welcome-kicker">Your research space</p>
                <h2>What would you like to explore?</h2>
                <p>Ask a question, follow a claim, or make sense of a changing story.</p>
                <div className="prompt-suggestions" aria-label="Suggested questions">
                  <button className="prompt-card" type="button" onClick={() => setDraft("Explain a complex idea in simple terms")}>
                    <span className="prompt-card-icon" aria-hidden="true">Aa</span>
                    <span className="prompt-card-copy"><strong>Make an idea clear</strong><small>Break down a complex topic</small></span>
                    <span className="prompt-card-arrow" aria-hidden="true">↗</span>
                  </button>
                  <button className="prompt-card" type="button" onClick={() => setDraft("What are the latest developments in science?")}>
                    <span className="prompt-card-icon" aria-hidden="true">⌕</span>
                    <span className="prompt-card-copy"><strong>Explore what’s new</strong><small>Find recent developments</small></span>
                    <span className="prompt-card-arrow" aria-hidden="true">↗</span>
                  </button>
                  <button className="prompt-card" type="button" onClick={() => setDraft("Compare the strongest arguments on both sides of a debate")}>
                    <span className="prompt-card-icon" aria-hidden="true">⇄</span>
                    <span className="prompt-card-copy"><strong>See both sides</strong><small>Compare arguments and evidence</small></span>
                    <span className="prompt-card-arrow" aria-hidden="true">↗</span>
                  </button>
                </div>
              </div>
            ) : messages.map((message) => (
              <article className={`message message-${message.role}`} key={message.id}>
                <div className="message-avatar" aria-hidden="true">
                  {message.role === "user" ? user.username.slice(0, 1).toUpperCase() : <BenzeneMark className="benzene-mark assistant-mark" />}
                </div>
                <div className="message-body">
                  <div className="message-label">{message.role === "user" ? "You" : "Benzene"}</div>
                  <p className="message-content">{message.content}</p>
                  {message.sources.length > 0 && (
                    <div className="source-list" aria-label="Answer sources">
                      <div className="source-heading">Sources checked</div>
                      {message.sources.map((source, index) => (
                        <a
                          className="source-card"
                          href={source.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          key={`${source.url}-${index}`}
                        >
                          <span className="source-number">{index + 1}</span>
                          <span className="source-copy">
                            <strong>{source.title}</strong>
                            <small>{sourceDomain(source.url)}</small>
                          </span>
                          <span className="source-open" aria-hidden="true">↗</span>
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              </article>
            ))}
            {sending && (
              <div className="thinking-line" role="status" aria-live="polite">
                <span className="thinking-spinner" aria-hidden="true" />
                <span>
                  <strong>Working through your question</strong>
                  <small>Checking safety and preparing an evidence-based response</small>
                </span>
              </div>
            )}
            {error && <div className="error-banner" role="alert">{error}</div>}
          </div>

          <form className="composer" onSubmit={submitMessage}>
            <label className="sr-only" htmlFor="message-input">Ask a question</label>
            <textarea
              id="message-input"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Ask a question, or follow a thread…"
              rows={2}
              maxLength={12000}
              disabled={sending}
            />
            <div className="composer-bottom">
              <span className="composer-hint"><span className="hint-spark" aria-hidden="true">✳</span> Factual questions are checked against live sources.</span>
              <button type="submit" className="send-button" disabled={!draft.trim() || sending}>
                {sending ? "Working" : "Ask"}<span aria-hidden="true">↗</span>
              </button>
            </div>
          </form>
          <p className="fine-print">Answers can be incomplete. Follow the source links for important decisions.</p>
        </div>
      </section>
    </main>
  );
}

function GithubMark() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 .9a11.1 11.1 0 0 0-3.51 21.63c.55.1.76-.24.76-.53v-2.07c-3.1.67-3.76-1.32-3.76-1.32-.5-1.29-1.24-1.63-1.24-1.63-1.01-.69.08-.68.08-.68 1.12.08 1.71 1.15 1.71 1.15.99 1.7 2.6 1.21 3.23.93.1-.72.39-1.21.71-1.49-2.48-.28-5.09-1.24-5.09-5.52 0-1.22.43-2.22 1.15-3-.12-.28-.5-1.42.11-2.96 0 0 .94-.3 3.06 1.14a10.66 10.66 0 0 1 5.57 0c2.13-1.44 3.06-1.14 3.06-1.14.61 1.54.23 2.68.11 2.96.72.78 1.15 1.78 1.15 3 0 4.29-2.62 5.24-5.11 5.52.4.35.76 1.03.76 2.08V22c0 .29.2.63.77.52A11.1 11.1 0 0 0 12 .9Z" /></svg>;
}

function LockMark() {
  return <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 7V4.75a3.5 3.5 0 0 1 7 0V7M3.5 7h9v7h-9z" /></svg>;
}

function SearchMark() {
  return <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.8" cy="8.8" r="5.4" /><path d="m13 13 4 4" /></svg>;
}

function BenzeneMark({ className = "" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <path d="M24 3.75 41.5 13.88v20.24L24 44.25 6.5 34.12V13.88L24 3.75Z" />
      <path d="m27.4 9.45 10.3 5.95M37.7 32.6l-10.3 5.95M10.3 17.55v12.9" />
    </svg>
  );
}
