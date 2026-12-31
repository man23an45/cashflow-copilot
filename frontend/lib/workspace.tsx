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
  ApiError, booksSetup, chatHistory, clearChat, confirmEntry, health, me as fetchMe, overview as fetchOverview, parseStatement,
  removeShopStatements, sampleBook, sampleStatement, saveStatement, type ImportPreview, sendMessage, setReplyLang, setSigned, NetworkError, currentShop, shopBook,
  type Book, type BookSetup, type Overview, type Pending, type Shop, type Statement, type ToolCall, type Turn,
} from "@/lib/api";
import { accountsEnabled, getSupabase } from "@/lib/supabase";
import { t } from "@/lib/strings/en";
import { chatText } from "@/lib/strings/hi";

export type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[]; mode?: "free" | "ai" | "fallback";
      pending?: Pending | null; pendingState?: SlipState; savedId?: string; slipNote?: string; question?: string;
      outcome?: string }
  | { role: "error"; text: string; retry?: string };

export type Theme = "system" | "light" | "dark";
/** Guest: records on this device (as before). Signed: the shop's book on the server. */
export type Account =
  | { status: "guest" }
  | { status: "loading" }
  | { status: "signed"; userId: string; email: string; name: string | null; shops: Shop[]; shopId: string | null;
      role: Shop["role"] | null; error?: string };
export type Settings = { theme: Theme; minBalance: number | null; voiceLang?: "en-IN" | "hi-IN"; replyLang?: "en" | "hinglish" };

const STORE_KEY = "cashflow-copilot:v1";
const CARRIED_KEY = "cashflow-copilot:statements-offered";
const SAMPLE_STATEMENT = /^sample-statement/i;
const DRAFT_KEY = "cashflow-copilot:draft";
const BOOK_KEY = "cashflow-copilot:book:v1";
// Confirmed slips that couldn't reach the server (no signal). Each is the owner's own Confirm on a
// checked slip; it is sent, in order, when the connection is back. The server's duplicate check
// (same slip id, and the 10-minute fingerprint) makes a second send of the same slip harmless.
const OUTBOX_KEY = "cashflow-copilot:outbox:v1";
type Waiting = { shop: string; pending: Pending; at: string };
const SETTINGS_KEY = "cashflow-copilot:settings:v1";
const SHOP_KEY = "cashflow-copilot:shop";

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
  account: Account;
  canSave: boolean;                  // false for the accountant role
  signOut: () => Promise<void>;
  createShop: (name: string) => Promise<void>;
  switchShop: (id: string) => void;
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
  ask: (q: string, via?: "typed" | "voice" | "suggestion") => Promise<void>;
  /** the composer's text came from the mic: the next ask is counted as spoken (pilot, #44) */
  markVoice: () => void;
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
  stageImport: (preview: ImportPreview) => void;   // hands the import slip to Chat for Confirm
  canChangeBooks: boolean;           // owner (or guest): may change where the shop keeps its books
  setBooks: (setup: BookSetup) => Promise<void>;
  waitingCount: number;              // confirmed entries kept on this phone until the signal is back
  deviceStatements: Statement[];     // real statements uploaded on this device before signing in
  keepDeviceStatements: () => Promise<void>;
  dismissDeviceStatements: () => void;
};

const WorkspaceContext = createContext<Ctx | null>(null);

export function useWorkspace(): Ctx {
  const c = useContext(WorkspaceContext);
  if (!c) throw new Error("useWorkspace must be used inside <WorkspaceProvider>");
  return c;
}

/** "statement.csv" for a second, different file becomes "statement (2).csv"; the same file keeps its name. */
function freeName(name: string, text: string, taken: Map<string, string>): string {
  if (!taken.has(name) || taken.get(name) === text) return name;
  const dot = name.lastIndexOf(".");
  const [stem, ext] = dot > 0 ? [name.slice(0, dot), name.slice(dot)] : [name, ""];
  for (let n = 2; ; n++) {
    const tryName = `${stem} (${n})${ext}`;
    if (!taken.has(tryName) || taken.get(tryName) === text) return tryName;
  }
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
  const [account, setAccount] = useState<Account>({ status: accountsEnabled ? "loading" : "guest" });
  const signedRef = useRef(false);            // true while working on a shop's server book
  const tokenRef = useRef<string | null>(null);

  // ---- guest mode: records on this device (unchanged) --------------------------
  const loadGuest = useCallback(() => {
    signedRef.current = false;
    setSigned(null);
    setAccount({ status: "guest" });
    const saved = read<{ statements: Statement[]; messages: Message[] }>(STORE_KEY, { statements: [], messages: [] });
    setStatements(saved.statements);
    setMessages(saved.messages);
    const b = read<Book | null>(BOOK_KEY, null);
    if (b) {
      setBook(b);
      setReady(true);
    } else {
      sampleBook().then((sb) => { setBook(sb); write(BOOK_KEY, sb); })
        .catch(() => setNotice("Couldn't load the sample shop records."))
        .finally(() => setReady(true));
    }
  }, []);

  // ---- signed in: the shop's book, statements and synced chat come from the server ----
  const openShop = useCallback(async (token: string, info: Awaited<ReturnType<typeof fetchMe>>, wanted?: string | null) => {
    const shops = info.businesses;
    const shopId = shops.find((b) => b.id === (wanted ?? read<string | null>(SHOP_KEY, null)))?.id ?? shops[0]?.id ?? null;
    const base = { status: "signed" as const, userId: info.user.id, email: info.user.email, name: info.user.name, shops };
    signedRef.current = true;
    if (!shopId) {
      setSigned(null);
      setBook(null); setStatements([]); setMessages([]);
      setAccount({ ...base, shopId: null, role: null });
      setReady(true);
      return;
    }
    write(SHOP_KEY, shopId);
    setSigned({ token, businessId: shopId });
    const [b, h] = await Promise.all([shopBook(shopId), chatHistory()]);
    setBook(b.book);
    setStatements(b.statements as Statement[]);
    setMessages(h.messages.map((m): Message => {
      if (m.role !== "assistant") return { role: m.role as "user" | "error", text: String(m.text ?? "") } as Message;
      const pending = (m.pending as Pending | null) ?? null;
      const saved = pending ? b.book.log.find((e) => e.pending_id === pending.id) : undefined;
      return { role: "assistant", text: String(m.text ?? ""), toolCalls: (m.toolCalls as ToolCall[]) ?? [],
               mode: m.mode as "free" | "ai" | "fallback", question: m.question as string | undefined, pending,
               pendingState: pending ? (saved ? "saved" : "open") : undefined, savedId: saved?.id };
    }));
    setAccount({ ...base, shopId, role: b.role });
    setReady(true);
  }, []);

  const enterSigned = useCallback(async (token: string, wanted?: string | null) => {
    tokenRef.current = token;
    setReady(false);
    setAccount({ status: "loading" });
    try {
      await openShop(token, await fetchMe(token), wanted);
    } catch (e) {
      // keep the person signed in but say what failed; nothing from this device is touched
      setAccount({ status: "signed", userId: "", email: "", name: null, shops: [], shopId: null, role: null,
                   error: (e as Error).message });
      setReady(true);
    }
  }, [openShop]);

  // ---- load once -------------------------------------------------------------
  useEffect(() => {
    setInput(read<string>(DRAFT_KEY, "", "session"));
    setSettings((s) => ({ ...s, ...read<Partial<Settings>>(SETTINGS_KEY, {}) }));
    health().then((h) => { setProvider(h.provider); setHybrid(!!h.hybrid); })
      .catch(() => setNotice("Can't reach the server right now."));
    if (!accountsEnabled) { loadGuest(); return; }
    const sb = getSupabase();
    sb.auth.getSession().then(({ data }) => {
      if (data.session) void enterSigned(data.session.access_token); else loadGuest();
    }).catch(() => loadGuest());
    const { data: sub } = sb.auth.onAuthStateChange((event, session) => {
      if (event === "TOKEN_REFRESHED" && session) {
        tokenRef.current = session.access_token;
        const shop = read<string | null>(SHOP_KEY, null);
        if (signedRef.current && shop) setSigned({ token: session.access_token, businessId: shop });
      } else if (event === "SIGNED_OUT") {
        loadGuest();
      }
    });
    return () => sub.subscription.unsubscribe();
  }, [enterSigned, loadGuest]);

  const signOut = useCallback(async () => {
    if (accountsEnabled) await getSupabase().auth.signOut().catch(() => undefined);
    loadGuest();
  }, [loadGuest]);

  const switchShop = useCallback((id: string) => {
    if (tokenRef.current) void enterSigned(tokenRef.current, id);
  }, [enterSigned]);

  const createShop = useCallback(async (name: string) => {
    const sb = getSupabase();
    const { data } = await sb.auth.getUser();
    if (!data.user || !tokenRef.current) throw new Error("Please sign in again.");
    const { data: row, error } = await sb.from("businesses").insert({ owner_id: data.user.id, name: name.trim().slice(0, 120) })
      .select("id").single();
    if (error) throw new Error(error.message);
    await enterSigned(tokenRef.current, row.id as string);
  }, [enterSigned]);

  useEffect(() => {
    if (ready && !signedRef.current) write(STORE_KEY, { statements, messages: messages.slice(-40) });
  }, [ready, statements, messages]);
  useEffect(() => { write(DRAFT_KEY, input, "session"); }, [input]);
  useEffect(() => { if (ready) write(SETTINGS_KEY, settings); }, [ready, settings]);
  useEffect(() => { setReplyLang(settings.replyLang ?? "en"); }, [settings.replyLang]);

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
  const saveBook = useCallback((b: Book | null) => { setBook(b); if (!signedRef.current) write(BOOK_KEY, b); }, []);

  const statementsRef = useRef<Statement[]>([]);
  useEffect(() => { statementsRef.current = statements; }, [statements]);
  const onFiles = useCallback(async (files: FileList | null) => {
    if (!files) return;
    setUploading(true);
    setNotice(null);
    const problems: string[] = [];
    // banks reuse file names: a different file called the same is kept beside the first, never instead of it
    const taken = new Map(statementsRef.current.map((x) => [x.name, x.text]));
    for (const file of Array.from(files)) {
      try {
        const st = await parseStatement(file);
        st.name = freeName(st.name, st.text, taken);
        taken.set(st.name, st.text);
        if (signedRef.current) await saveStatement(st.name, st.text);   // kept with the shop
        setStatements((l) => [...l.filter((x) => x.name !== st.name), st]);
        setAnnounce(`${st.name}: ${st.imported} transactions added.`);
      } catch (e) {
        problems.push(`${file.name}: ${(e as Error).message}`);
      }
    }
    if (problems.length) setNotice(problems.join(" "));
    setUploading(false);
  }, []);

  const useSample = useCallback(async () => {
    setUploading(true);
    setNotice(null);
    try {
      const s = await sampleStatement();
      const st = await parseStatement(new File([s.text], s.name, { type: "text/csv" }));
      if (signedRef.current) await saveStatement(st.name, st.text);
      setStatements([st]);
      setAnnounce(`Sample statement added: ${st.imported} transactions.`);
    } catch (e) {
      setNotice((e as Error).message);
    }
    setUploading(false);
  }, []);

  // Signed in, removals wait until the undo window closes before reaching the server.
  const pendingClear = useRef<ReturnType<typeof setTimeout> | null>(null);
  const later = (fn: () => void) => {
    if (pendingClear.current) clearTimeout(pendingClear.current);
    pendingClear.current = setTimeout(() => { pendingClear.current = null; fn(); }, 10_500);
    return () => { if (pendingClear.current) clearTimeout(pendingClear.current); pendingClear.current = null; };
  };

  const removeStatements = useCallback(() => {
    const before = statements;
    setStatements([]);
    const cancel = signedRef.current ? later(() => { void removeShopStatements().catch(() => setNotice(t.records.error)); }) : () => {};
    setUndo({ message: t.records.removed, undo: () => { cancel(); setStatements(before); } });
  }, [statements]);

  const newConversation = useCallback(() => {
    const before = messages;
    setMessages([]);
    setEvidence(null);
    const cancel = signedRef.current ? later(() => { void clearChat().catch(() => undefined); }) : () => {};
    setUndo({ message: t.chat.newConversation, undo: () => { cancel(); setMessages(before); } });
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
    if (signedRef.current && account.status === "signed" && account.shopId) {
      // the shop profile (not a ledger entry); only the owner may change it (database policy)
      void getSupabase().from("businesses").update({ name: name.trim().slice(0, 120) }).eq("id", account.shopId)
        .then(({ error }) => { if (error) setNotice(error.message); else saveBook({ ...book, business: name.trim() }); });
      return;
    }
    saveBook({ ...book, business: name.trim().slice(0, 80) });
  }, [book, saveBook, account]);

  const updateSettings = useCallback((s: Partial<Settings>) => setSettings((old) => ({ ...old, ...s })), []);

  // ---- the conversation -----------------------------------------------------------
  const setSlip = useCallback((index: number, state: SlipState, extra: { savedId?: string; slipNote?: string } = {}) => {
    setMessages((ms) => ms.map((m, i) => (i === index && m.role === "assistant" ? { ...m, pendingState: state, ...extra } : m)));
  }, []);
  /** the same, found by the slip's own id (its place in the chat can change while it waits) */
  const setSlipById = useCallback((pendingId: string, state: SlipState, extra: { savedId?: string; slipNote?: string } = {}) => {
    setMessages((ms) => ms.map((m) => (m.role === "assistant" && m.pending?.id === pendingId
      ? { ...m, pendingState: state, ...extra } : m)));
  }, []);

  // ---- confirmed slips waiting for signal ----------------------------------------------
  const bookRef = useRef<Book | null>(null);
  useEffect(() => { bookRef.current = book; }, [book]);
  const flushing = useRef(false);
  // Saves go one after another, each on the book the one before it left behind: two Confirms
  // pressed together must both end up in the book.
  const lastSave = useRef<Promise<unknown>>(Promise.resolve());
  const inTurn = useCallback(<T,>(save: () => Promise<T>): Promise<T> => {
    const mine = lastSave.current.then(save, save);
    lastSave.current = mine.catch(() => undefined);
    return mine;
  }, []);
  const [waitingCount, setWaitingCount] = useState(0);
  const outbox = () => read<Waiting[]>(OUTBOX_KEY, []);
  const keepOutbox = (w: Waiting[]) => { write(OUTBOX_KEY, w); setWaitingCount(w.filter((x) => x.shop === currentShop()).length); };

  const flushOutbox = useCallback(async () => {
    if (flushing.current) return;
    const shop = currentShop();
    if (!outbox().some((x) => x.shop === shop)) return;
    flushing.current = true;
    try {
      for (;;) {
        const next = outbox().find((x) => x.shop === shop);
        if (!next || !bookRef.current) break;
        try {
          const res = await inTurn(async () => {
            const r = await confirmEntry(bookRef.current!, next.pending);
            bookRef.current = r.book;
            saveBook(r.book);
            return r;
          });
          setSlipById(next.pending.id, "saved", { savedId: res.entry?.id });
          setAnnounce(res.message);
        } catch (e) {
          if (e instanceof NetworkError) break;                       // still no signal: try again later
          const msg = (e as Error).message;
          const dup = e instanceof ApiError && e.status === 409 && /already saved|duplicate|pehle hi save|jaisi lagti hai/i.test(msg);
          setSlipById(next.pending.id, dup ? "duplicate" : "failed", { slipNote: msg });
          setAnnounce(msg);
        }
        keepOutbox(outbox().filter((x) => x.pending.id !== next.pending.id));
      }
    } finally { flushing.current = false; }
    refreshOverviewRef.current();
  }, [saveBook, setSlipById, inTurn]);

  const refreshOverviewRef = useRef<() => void>(() => undefined);
  useEffect(() => { refreshOverviewRef.current = refreshOverview; }, [refreshOverview]);
  useEffect(() => {
    if (!ready) return;
    setWaitingCount(outbox().filter((x) => x.shop === currentShop()).length);
    void flushOutbox();
    const online = () => void flushOutbox();
    window.addEventListener("online", online);
    const id = setInterval(() => { if (navigator.onLine) void flushOutbox(); }, 20000);
    return () => { window.removeEventListener("online", online); clearInterval(id); };
  }, [ready, flushOutbox, account]);

  /** The ONLY save path in the app: the owner pressed Confirm on a slip. */
  const confirm = useCallback(async (index: number, pending: Pending) => {
    if (!book) return;
    setSlip(index, "saving");
    try {
      const res = await inTurn(async () => {
        const r = await confirmEntry(bookRef.current ?? book, pending);
        bookRef.current = r.book;
        saveBook(r.book);
        return r;
      });
      setSlip(index, "saved", { savedId: res.entry?.id });
      setAnnounce(res.message);
    } catch (e) {
      const msg = (e as Error).message;
      if (e instanceof NetworkError) {
        // no signal: keep the owner's Confirm on this phone and send it when the connection is back
        keepOutbox([...outbox().filter((x) => x.pending.id !== pending.id),
                    { shop: currentShop(), pending, at: new Date().toISOString() }]);
        setSlip(index, "waiting");
        setAnnounce(chatText(settings.replyLang).slip.waitingNote);
        return;
      }
      if (e instanceof ApiError && e.status === 409 && /already saved|duplicate|pehle hi save|jaisi lagti hai/i.test(msg)) {
        setSlip(index, "duplicate", { slipNote: msg });
        setAnnounce(msg);
        return;
      }
      setSlip(index, "failed", { slipNote: msg });
      const ct = chatText(settings.replyLang).chat;
      setMessages((m) => [...m, { role: "error", text: `${ct.notSaved} ${msg}` }]);
      setAnnounce(`${ct.notSaved} ${msg}`);
    }
  }, [book, saveBook, setSlip, settings.replyLang, inTurn]);

  const cancel = useCallback((index: number) => {
    setSlip(index, "cancelled");
    setAnnounce(chatText(settings.replyLang).chat.cancelled);
  }, [setSlip, settings.replyLang]);

  const goToChat = useCallback(() => {
    if (pathname !== "/") startTransition(() => router.push("/"));
  }, [pathname, router]);

  /** Put a question in the composer (not sent) and open Chat. */
  const prefill = useCallback((q: string) => {
    setInput(q);
    setFocusComposer((n) => n + 1);
    goToChat();
  }, [goToChat]);

  const viaRef = useRef<"typed" | "voice">("typed");
  const markVoice = useCallback(() => { viaRef.current = "voice"; }, []);
  const ask = useCallback(async (text: string, via?: "typed" | "voice" | "suggestion") => {
    const q = text.trim();
    if (!q || busy) return;
    const how = via ?? viaRef.current;
    viaRef.current = "typed";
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
    const ct = chatText(settings.replyLang).chat;
    setAnnounce(ct.workingAnnounce);
    try {
      const res = await sendMessage(q, statements, history, book, how);
      setMessages((m) => [...m, {
        role: "assistant", text: res.reply, toolCalls: res.tool_calls, mode: res.mode, question: q, outcome: res.outcome,
        pending: res.pending ?? null, pendingState: res.pending ? "open" : undefined,
      }]);
      const first = plainText(res.reply).split("\n")[0].slice(0, 160);
      setAnnounce(res.pending ? `${ct.checkSlip} ${first}` : `${ct.answer} ${first}`);
    } catch (e) {
      // the question stays in the conversation with Retry, so nothing typed is lost
      const msg = `${ct.couldNotAnswer} ${(e as Error).message}`;
      setMessages((m) => [...m, { role: "error", text: msg, retry: q }]);
      setAnnounce(msg);
    } finally {
      setBusy(false);
    }
  }, [busy, messages, statements, book, goToChat, settings.replyLang]);

  const badge = provider
    ? (provider === "rules" ? t.mode.free : hybrid ? t.mode.hybrid(provider) : t.mode.ai(provider))
    : null;
  const closeUndo = useCallback(() => setUndo(null), []);

  const canSave = account.status !== "signed" || account.role === "owner" || account.role === "staff";
  // Bank statements a person uploaded here as a guest are real data; offer to keep
  // them with their shop once, after signing in. (The guest book itself is the
  // made-up sample shop, so it is never copied into a real account.)
  const [offerTick, setOfferTick] = useState(0);
  const deviceStatements = useMemo<Statement[]>(() => {
    const shop = account.status === "signed" ? account.shopId : null;
    if (!shop) return [];
    if (read<string[]>(CARRIED_KEY, []).includes(shop)) return [];
    const local = read<{ statements: Statement[] }>(STORE_KEY, { statements: [] }).statements ?? [];
    return local.filter((st) => !SAMPLE_STATEMENT.test(st.name) && !statements.some((x) => x.name === st.name));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [account, statements, offerTick]);
  const markOffered = useCallback(() => {
    const shop = account.status === "signed" ? account.shopId : null;
    if (!shop) return;
    write(CARRIED_KEY, [...read<string[]>(CARRIED_KEY, []), shop]);
    setOfferTick((n) => n + 1);
  }, [account]);
  const keepDeviceStatements = useCallback(async () => {
    const list = deviceStatements;
    try {
      for (const st of list) await saveStatement(st.name, st.text);
      setStatements((l) => [...l, ...list.filter((st) => !l.some((x) => x.name === st.name))]);
      setAnnounce(t.setup.keptStatements(list.length));
      markOffered();
    } catch {
      setNotice(t.setup.keepFailed);
    }
  }, [deviceStatements, markOffered]);

  // Where the shop keeps its books: a setting (owner, or guest), saved on the server for accounts.
  const canChangeBooks = account.status !== "signed" || account.role === "owner";
  const setBooks = useCallback(async (setup: BookSetup) => {
    const res = await booksSetup(book, setup);
    saveBook(res.book);
    refreshOverview();
  }, [book, saveBook, refreshOverview]);

  // Spreadsheet import: the slip is shown in Chat, the one place entries are confirmed.
  const stageImport = useCallback((p: ImportPreview) => {
    if (!p.pending) return;
    setMessages((m) => [...m, { role: "assistant", text: p.reply, toolCalls: [], mode: "free", pending: p.pending,
                                pendingState: "open" } as Message]);
    router.push("/");
  }, [router]);

  const value = useMemo<Ctx>(() => ({
    account, canSave, signOut, createShop, switchShop, markVoice,
    ready, book, statements, messages, input, setInput, busy, uploading, notice, provider, hybrid, badge,
    settings, updateSettings, setBusinessName, overview, overviewError, refreshOverview,
    lowCount: overview?.attention?.low_stock_count ?? 0,
    ask, prefill, confirm, cancel, onFiles, useSample, removeStatements, newConversation, resetBook,
    announce, setAnnounce, undo, closeUndo, evidence, setEvidence, focusComposer,
    deviceStatements, keepDeviceStatements, dismissDeviceStatements: markOffered, stageImport,
    canChangeBooks, setBooks, waitingCount,
  }), [canChangeBooks, setBooks, waitingCount, stageImport, deviceStatements, keepDeviceStatements, markOffered, ready, book, statements, messages, input, busy, uploading, notice, provider, hybrid, badge, settings,
       updateSettings, setBusinessName, overview, overviewError, refreshOverview, ask, prefill, confirm, cancel,
       onFiles, useSample, removeStatements, newConversation, resetBook, announce, undo, closeUndo, evidence,
       focusComposer, account, canSave, signOut, createShop, switchShop, markVoice]);

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
