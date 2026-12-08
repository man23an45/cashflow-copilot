"use client";

// Shared state for every screen (Today, Chat, Records, Settings): the shop book,
// bank statements, the one conversation, the draft, settings and the Today
// overview. Everything stays in this browser (localStorage) exactly as before;
// the API is stateless. Saving an entry happens ONLY through confirm(), which is
// called from the entry slip in Chat after the owner presses Confirm.
import { usePathname, useRouter } from "next/navigation";
import {
  createContext, startTransition, useCallback, useContext, useEffect, useMemo, useRef, useState,
  type ReactNode,
} from "react";

import { plainText } from "@/components/CopyButton";
import type { SlipState } from "@/components/EntrySlip";
import type { Undo } from "@/components/UndoToast";
import {
  ApiError, confirmEntry, health, overview as fetchOverview, parseStatement, sampleBook, sampleStatement,
  sendMessage, type Book, type Overview, type Pending, type Statement, type ToolCall, type Turn,
} from "@/lib/api";
import { t } from "@/lib/strings/en";

export type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[]; mode?: "free" | "ai" | "fallback";
      pending?: Pending | null; pendingState?: SlipState; savedId?: string; slipNote?: string; question?: string }
  | { role: "error"; text: string; retry?: string };

export type Theme = "system" | "light" | "dark";
export type Settings = { theme: Theme; minBalance: number | null };

const STORE_KEY = "cashflow-copilot:v1";
const DRAFT_KEY = "cashflow-copilot:draft";
const BOOK_KEY = "cashflow-copilot:book:v1";
const SETTINGS_KEY = "cashflow-copilot:settings:v1";

function read<T>(key: string, fallback: T, store: "local" | "session" = "local"): T {
  try {
    const raw = (store === "local" ? localStorage : sessionStorage).getItem(key);
    if (raw !== null) return JSON.parse(raw) as T;
  } catch { /* storage unavailable or corrupt */ }
  return fallback;
}
function write(key: string, value: unknown, store: "local" | "session" = "local") {
  try {
    const s = store === "local" ? localStorage : sessionStorage;
    if (value === null) s.removeItem(key); else s.setItem(key, JSON.stringify(value));
  } catch { /* quota or private mode: keep working in memory */ }
}

type Ctx = {
  ready: boolean;
  book: Book | null;
  statements: Statement[];
  messages: Message[];
  input: string;
  setInput: (v: string) => void;
  busy: boolean;
  uploading: boolean;
  notice: string | null;
  provider: string | null;
  hybrid: boolean;
  badge: string | null;
  settings: Settings;
  updateSettings: (s: Partial<Settings>) => void;
  setBusinessName: (name: string) => void;
  overview: Overview | null;
  overviewError: boolean;
  refreshOverview: () => void;
  lowCount: number;
  ask: (q: string) => Promise<void>;
  prefill: (q: string) => void;
  confirm: (index: number, pending: Pending) => Promise<void>;
  cancel: (index: number) => void;
  onFiles: (files: FileList | null) => Promise<void>;
  useSample: () => Promise<void>;
  removeStatements: () => void;
  newConversation: () => void;
  resetBook: () => Promise<void>;
  announce: string;
  setAnnounce: (s: string) => void;
  undo: Undo | null;
  closeUndo: () => void;
  evidence: number | null;           // index of the answer whose figures are shown
  setEvidence: (i: number | null) => void;
  focusComposer: number;             // bumps when a screen hands the composer focus
};

const WorkspaceContext = createContext<Ctx | null>(null);

export function useWorkspace(): Ctx {
  const c = useContext(WorkspaceContext);
  if (!c) throw new Error("useWorkspace must be used inside <WorkspaceProvider>");
  return c;
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [book, setBook] = useState<Book | null>(null);
  const [statements, setStatements] = useState<Statement[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [provider, setProvider] = useState<string | null>(null);
  const [hybrid, setHybrid] = useState(false);
  const [settings, setSettings] = useState<Settings>({ theme: "system", minBalance: null });
  const [overview, setOverview] = useState<Overview | null>(null);
  const [overviewError, setOverviewError] = useState(false);
  const [announce, setAnnounce] = useState("");
  const [undo, setUndo] = useState<Undo | null>(null);
  const [evidence, setEvidence] = useState<number | null>(null);
  const [focusComposer, setFocusComposer] = useState(0);
  const overviewSeq = useRef(0);

  // ---- load once -------------------------------------------------------------
  useEffect(() => {
    const saved = read<{ statements: Statement[]; messages: Message[] }>(STORE_KEY, { statements: [], messages: [] });
    setStatements(saved.statements);
    setMessages(saved.messages);
    setInput(read<string>(DRAFT_KEY, "", "session"));
    setSettings((s) => ({ ...s, ...read<Partial<Settings>>(SETTINGS_KEY, {}) }));
    const b = read<Book | null>(BOOK_KEY, null);
    if (b) {
      setBook(b);
      setReady(true);
    } else {
      sampleBook().then((sb) => { setBook(sb); write(BOOK_KEY, sb); })
        .catch(() => setNotice("Couldn't load the sample shop records."))
        .finally(() => setReady(true));
    }
    health().then((h) => { setProvider(h.provider); setHybrid(!!h.hybrid); })
      .catch(() => setNotice("Can't reach the server right now."));
  }, []);

  useEffect(() => {
    if (ready) write(STORE_KEY, { statements, messages: messages.slice(-40) });
  }, [ready, statements, messages]);
  useEffect(() => { write(DRAFT_KEY, input, "session"); }, [input]);
  useEffect(() => { if (ready) write(SETTINGS_KEY, settings); }, [ready, settings]);

  // theme override: data-theme on <html>; "system" follows the device
  useEffect(() => {
    const el = document.documentElement;
    if (settings.theme === "system") delete el.dataset.theme; else el.dataset.theme = settings.theme;
  }, [settings.theme]);

  // ---- Today overview: re-read from the backend whenever the data changes -----
  const refreshOverview = useCallback(() => {
    if (!ready) return;
    const seq = ++overviewSeq.current;
    setOverviewError(false);
    fetchOverview({ book, statements, min_balance: settings.minBalance })
      .then((o) => { if (seq === overviewSeq.current) setOverview(o); })
      .catch(() => { if (seq === overviewSeq.current) setOverviewError(true); });
  }, [ready, book, statements, settings.minBalance]);
  useEffect(() => {
    const id = setTimeout(refreshOverview, 120);
    return () => clearTimeout(id);
  }, [refreshOverview]);

  // ---- book and statements ------------------------------------------------------
  const saveBook = useCallback((b: Book | null) => { setBook(b); write(BOOK_KEY, b); }, []);

  const onFiles = useCallback(async (files: FileList | null) => {
    if (!files) return;
    setUploading(true);
    setNotice(null);
    for (const file of Array.from(files)) {
      try {
        const st = await parseStatement(file);
        setStatements((l) => [...l.filter((x) => x.name !== st.name), st]);
        setAnnounce(`${st.name}: ${st.imported} transactions added.`);
      } catch (e) {
        setNotice(`${file.name}: ${(e as Error).message}`);
      }
    }
    setUploading(false);
  }, []);

  const useSample = useCallback(async () => {
    setUploading(true);
    setNotice(null);
    try {
      const s = await sampleStatement();
      const st = await parseStatement(new File([s.text], s.name, { type: "text/csv" }));
      setStatements([st]);
      setAnnounce(`Sample statement added: ${st.imported} transactions.`);
    } catch (e) {
      setNotice((e as Error).message);
    }
    setUploading(false);
  }, []);

  const removeStatements = useCallback(() => {
    const before = statements;
    setStatements([]);
    setUndo({ message: t.records.removed, undo: () => setStatements(before) });
  }, [statements]);

  const newConversation = useCallback(() => {
    const before = messages;
    setMessages([]);
    setEvidence(null);
    setUndo({ message: t.chat.newConversation, undo: () => setMessages(before) });
  }, [messages]);

  const resetBook = useCallback(async () => {
    const before = book;
    try {
      const sb = await sampleBook();
      saveBook(sb);
      setUndo({ message: t.settings.resetDone, undo: () => saveBook(before) });
    } catch (e) {
      setNotice(`Couldn't reset the records: ${(e as Error).message}`);
    }
  }, [book, saveBook]);

  const setBusinessName = useCallback((name: string) => {
    if (!book || !name.trim()) return;
    saveBook({ ...book, business: name.trim().slice(0, 80) });
  }, [book, saveBook]);

  const updateSettings = useCallback((s: Partial<Settings>) => setSettings((old) => ({ ...old, ...s })), []);

  // ---- the conversation -----------------------------------------------------------
  const setSlip = useCallback((index: number, state: SlipState, extra: { savedId?: string; slipNote?: string } = {}) => {
    setMessages((ms) => ms.map((m, i) => (i === index && m.role === "assistant" ? { ...m, pendingState: state, ...extra } : m)));
  }, []);

  /** The ONLY save path in the app: the owner pressed Confirm on a slip. */
  const confirm = useCallback(async (index: number, pending: Pending) => {
    if (!book) return;
    setSlip(index, "saving");
    try {
      const res = await confirmEntry(book, pending);
      saveBook(res.book);
      setSlip(index, "saved", { savedId: res.entry?.id });
      setAnnounce(res.message);
    } catch (e) {
      const msg = (e as Error).message;
      if (e instanceof ApiError && e.status === 409 && /already saved|duplicate/i.test(msg)) {
        setSlip(index, "duplicate", { slipNote: msg });
        setAnnounce(msg);
        return;
      }
      setSlip(index, "failed", { slipNote: msg });
      setMessages((m) => [...m, { role: "error", text: `${t.chat.notSaved} ${msg}` }]);
      setAnnounce(`${t.chat.notSaved} ${msg}`);
    }
  }, [book, saveBook, setSlip]);

  const cancel = useCallback((index: number) => {
    setSlip(index, "cancelled");
    setAnnounce(t.chat.cancelled);
  }, [setSlip]);

  const goToChat = useCallback(() => {
    if (pathname !== "/chat") startTransition(() => router.push("/chat"));
  }, [pathname, router]);

  /** Put a question in the composer (not sent) and open Chat. */
  const prefill = useCallback((q: string) => {
    setInput(q);
    setFocusComposer((n) => n + 1);
    goToChat();
  }, [goToChat]);

  const ask = useCallback(async (text: string) => {
    const q = text.trim();
    if (!q || busy) return;
    goToChat();
    const history: Turn[] = messages
      .filter((m): m is Exclude<Message, { role: "error" }> => m.role !== "error")
      .map((m) => ({ role: m.role, content: m.text }))
      .slice(-12);
    setInput((cur) => (cur.trim() === q ? "" : cur));
    setMessages((m) => {
      // retrying: drop the failed attempt (the question and its error) before asking again
      const e = m.findIndex((x) => x.role === "error" && x.retry === q);
      const cleaned = e < 0 ? m : m.filter((_, i) => i !== e && !(i === e - 1 && m[i].role === "user"));
      return [...cleaned, { role: "user", text: q }];
    });
    setBusy(true);
    setAnnounce(t.chat.workingAnnounce);
    try {
      const res = await sendMessage(q, statements, history, book);
      setMessages((m) => [...m, {
        role: "assistant", text: res.reply, toolCalls: res.tool_calls, mode: res.mode, question: q,
        pending: res.pending ?? null, pendingState: res.pending ? "open" : undefined,
      }]);
      const first = plainText(res.reply).split("\n")[0].slice(0, 160);
      setAnnounce(res.pending ? `${t.chat.checkSlip} ${first}` : `${t.chat.answer} ${first}`);
    } catch (e) {
      // the question stays in the conversation with Retry, so nothing typed is lost
      const msg = `${t.chat.couldNotAnswer} ${(e as Error).message}`;
      setMessages((m) => [...m, { role: "error", text: msg, retry: q }]);
      setAnnounce(msg);
    } finally {
      setBusy(false);
    }
  }, [busy, messages, statements, book, goToChat]);

  const badge = provider
    ? (provider === "rules" ? t.mode.free : hybrid ? t.mode.hybrid(provider) : t.mode.ai(provider))
    : null;
  const closeUndo = useCallback(() => setUndo(null), []);

  const value = useMemo<Ctx>(() => ({
    ready, book, statements, messages, input, setInput, busy, uploading, notice, provider, hybrid, badge,
    settings, updateSettings, setBusinessName, overview, overviewError, refreshOverview,
    lowCount: overview?.attention?.low_stock_count ?? 0,
    ask, prefill, confirm, cancel, onFiles, useSample, removeStatements, newConversation, resetBook,
    announce, setAnnounce, undo, closeUndo, evidence, setEvidence, focusComposer,
  }), [ready, book, statements, messages, input, busy, uploading, notice, provider, hybrid, badge, settings,
       updateSettings, setBusinessName, overview, overviewError, refreshOverview, ask, prefill, confirm, cancel,
       onFiles, useSample, removeStatements, newConversation, resetBook, announce, undo, closeUndo, evidence,
       focusComposer]);

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
