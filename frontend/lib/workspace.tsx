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
  ApiError, BrokenReply, TooSlow, isBook, isSlip, booksSetup, chatHistory, clearChat, confirmEntry, health, me as fetchMe, overview as fetchOverview, parseStatement,
  removeShopStatements, removeOnLeaving, keepSlip, cancelSlip, sampleBook, sampleStatement, saveStatement, type ImportPreview, sendMessage, setReplyLang, setSigned, signedHere, onSessionExpired, NetworkError, currentShop, shopBook,
  type Book, type BookSetup, type Overview, type Pending, type Shop, type Statement, type Tap, type ToolCall, type Turn,
} from "@/lib/api";
import { accountsEnabled, getSupabase } from "@/lib/supabase";
import { t } from "@/lib/strings/en";
import { chatText } from "@/lib/strings/hi";

export type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[]; mode?: "free" | "ai" | "fallback";
      pending?: Pending | null; pendingState?: SlipState; savedId?: string; slipNote?: string; againOf?: string; question?: string;
      changed?: boolean;                                    // set aside by the owner's own correction: the next one builds on it
      outcome?: string; lost?: boolean;
      taps?: Tap[];                                         // likely next words, as buttons
      then?: Tap[] }                                        // the other items of the same message, still to be written
  | { role: "error"; text: string; retry?: string; then?: Tap[] };

const goodTaps = (x: unknown): Tap[] | undefined => {
  const ok = Array.isArray(x) ? x.filter((t): t is Tap => typeof t?.label === "string" && typeof t?.say === "string") : [];
  return ok.length ? ok : undefined;
};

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
type Waiting = { shop: string; pending: Pending; at: string; again?: string };
const SETTINGS_KEY = "cashflow-copilot:settings:v1";
const SHOP_KEY = "cashflow-copilot:shop";

// slips the owner cancelled in a signed-in shop: the server keeps the chat, this phone remembers the Cancel
const CANCELLED_KEY = "cashflow-copilot:cancelled:v1";

function read<T>(key: string, fallback: T, store: "local" | "session" = "local"): T {
  try {
    const raw = (store === "local" ? localStorage : sessionStorage).getItem(key);
    if (raw !== null) return JSON.parse(raw) as T;
  } catch { /* storage unavailable or corrupt */ }
  return fallback;
}
/** "full" means the phone's storage for this app is used up; "blocked" means the browser keeps nothing (private mode). */
function write(key: string, value: unknown, store: "local" | "session" = "local"): "ok" | "full" | "blocked" {
  try {
    const s = store === "local" ? localStorage : sessionStorage;
    if (value === undefined) return "ok";                // nothing to keep: what is there stays
    if (value === null) s.removeItem(key); else s.setItem(key, JSON.stringify(value));
    return "ok";
  } catch (e) {
    return e instanceof DOMException && /quota/i.test(e.name) ? "full" : "blocked";
  }
}
const list = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
/** This device's book, or null when there is none or it can't be read (a copy of that is kept, never thrown away). */
function readBook(): Book | null {
  let raw: string | null = null;
  try { raw = localStorage.getItem(BOOK_KEY); } catch { return null; }
  if (raw === null) return null;
  try {
    const b: unknown = JSON.parse(raw);
    if (isBook(b)) return b;
  } catch { /* fall through: keep a copy */ }
  try { localStorage.setItem(`${BOOK_KEY}:unreadable`, raw); } catch { /* full */ }
  return null;
}
function readChat(): { statements: Statement[]; messages: Message[] } {
  const v = read<{ statements?: unknown; messages?: unknown } | null>(STORE_KEY, null);
  return { statements: list<Statement>(v?.statements).filter((x) => x && typeof x.text === "string"),
           messages: list<Message>(v?.messages).filter((m) => m && typeof m.text === "string" && ["user", "assistant", "error"].includes(m.role))
             .map((m): Message => (m.role !== "assistant" ? m : { ...m, toolCalls: goodCalls(m.toolCalls), pending: isSlip(m.pending) ? m.pending : null })) };
}
/** Only look-ups this app can show; anything odd in storage is left out rather than breaking the screen. */
const goodCalls = (v: unknown) => list<ToolCall>(v).filter((c) => c && typeof c.name === "string" && !!c.output && typeof c.output === "object");
/** The last 40 messages, and any older slip still waiting for Confirm. */
const recent = (messages: Message[]) => messages.filter((m, i) => i >= messages.length - 40
  || (m.role === "assistant" && !!m.pending && ["open", "saving", "waiting", "duplicate"].includes(m.pendingState ?? "")));
// A removal whose Undo is still open is noted on this device, so closing the app can't bring back what was removed.
const MOST_STATEMENTS = 12;                                 // what one question can carry (the server's limit)
const LEAVING_KEY = "cashflow-copilot:removing:v1";
type Removal = { what: "chat" | "statements"; shop: string; user: string; at: number; tab: string; name?: string };
const TAB = Math.random().toString(36).slice(2);
const readRemovals = () => list<Removal>(read<unknown>(LEAVING_KEY, [])).filter((x) => x && typeof x.at === "number" && !!x.shop);
const sameRemoval = (a: Removal, b: Removal) => a.what === b.what && a.shop === b.shop && a.user === b.user && a.name === b.name;
const noteRemoval = (r: Removal) => write(LEAVING_KEY, [...readRemovals().filter((x) => !sameRemoval(x, r)), r]);
const forgetRemoval = (r: Removal) => { if (readRemovals().some((x) => sameRemoval(x, r))) write(LEAVING_KEY, readRemovals().filter((x) => !sameRemoval(x, r))); };
/** Is the tab that pressed it still open? It answers within a moment if so. */
const TABS = "cashflow-copilot:tabs";
function otherTabOpen(tab: string): Promise<boolean> {
  if (typeof BroadcastChannel === "undefined") return Promise.resolve(false);
  return new Promise((done) => {
    const ch = new BroadcastChannel(TABS);
    const end = (v: boolean) => { clearTimeout(timer); ch.close(); done(v); };
    const timer = setTimeout(() => end(false), 250);
    ch.onmessage = (e) => { if (e.data?.here === tab) end(true); };
    ch.postMessage({ who: tab });
  });
}
const secondsSince = (at: number) => Math.max(0, (Date.now() - at) / 1000);
const readOutbox = () => list<Waiting>(read<unknown>(OUTBOX_KEY, [])).filter((x) => x?.pending?.id);
/** An answer as the next question should see it: a slip that was saved or cancelled is no longer waiting for Confirm. */
const whatBecame = (m: Message): string => {
  if (m.role !== "assistant" || !m.pending) return m.text;
  if (m.pendingState === "saved") return `Saved as ${m.savedId ?? "an entry"}.\n${m.pending.lines.map((l) => `- ${l}`).join("\n")}`;
  if (m.pendingState === "cancelled" && !m.changed) return "That slip was cancelled. Nothing was recorded.";
  return m.text;
};
/** A question whose answer never came (the app was closed) comes back with Retry. */
const withRetry = (m: Message[], words: string): Message[] => {
  const last = m.at(-1);
  return last?.role === "user" ? [...m, { role: "error", text: words, retry: last.text }] : m;
};
/** A slip left on "Saving…" (the app was closed, or New chat was pressed) gets its true state back. */
function settle(messages: Message[], book: Book | null): Message[] {
  const waiting = new Set(readOutbox().map((x) => x.pending.id));
  return messages.map((m) => {
    if (m.role !== "assistant" || !m.pending || m.pendingState === "cancelled") return m;
    const saved = book?.log.find((e) => e.pending_id === m.pending!.id);
    if (saved) return { ...m, pendingState: "saved", savedId: saved.id, slipNote: undefined };
    if (waiting.has(m.pending.id)) return { ...m, pendingState: "waiting" };
    return m.pendingState === "saving" || m.pendingState === "saved" || m.pendingState === "waiting" ? { ...m, pendingState: "open" } : m;
  });
}
export const OFFLINE_NOTICE = "Can't reach the server right now.";
/** A failure that says nothing about the entry itself: the same Confirm can be tried again. */
/** "You saved the same thing a few minutes ago": told by the server's field, whatever language its words are in. */
const isRepeat = (e: unknown): e is ApiError => e instanceof ApiError && e.status === 409
  && (!!e.duplicateOf || /already saved|duplicate|pehle hi save|jaisi/i.test(e.message));
/** The server refused because this slip was cancelled on another of the owner's devices. */
const goneElsewhere = (e: unknown) => e instanceof ApiError && e.status === 409 && /slip was cancelled|parchi .*cancel/i.test(e.message);
const passing = (e: unknown) => e instanceof ApiError && (e.status >= 500 || [401, 408, 425, 429].includes(e.status));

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
  setBusinessName: (name: string) => Promise<void>;
  overview: Overview | null;
  overviewError: boolean;
  refreshOverview: () => void;
  lowCount: number;
  ask: (q: string, via?: "typed" | "voice" | "suggestion", rest?: Tap[]) => Promise<void>;
  /** the composer's text came from the mic: the next ask is counted as spoken (pilot, #44) */
  markVoice: () => void;
  prefill: (q: string) => void;
  confirm: (index: number, pending: Pending, again?: string) => Promise<void>;
  cancel: (index: number) => void;
  onFiles: (files: FileList | null) => Promise<void>;
  useSample: () => Promise<void>;
  removeStatements: (name?: string) => void;      // one by its name, or all of them
  newConversation: () => void;
  resetBook: () => Promise<void>;
  announce: string;
  setAnnounce: (s: string) => void;
  undo: Undo | null;
  closeUndo: () => void;
  done: string | null;               // a short "it worked" line, e.g. a statement was added
  closeDone: () => void;
  signInAgain: () => Promise<void>;
  signedOut: boolean;                // the session ended; the shop is still on screen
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
  const inputRef = useRef("");
  useEffect(() => { inputRef.current = input; }, [input]);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [provider, setProvider] = useState<string | null>(null);
  const [hybrid, setHybrid] = useState(false);
  const [aiForShops, setAiForShops] = useState(false);     // off: a signed-in shop is answered by free mode only
  const [settings, setSettings] = useState<Settings>({ theme: "system", minBalance: null });
  const [overview, setOverview] = useState<Overview | null>(null);
  const [overviewError, setOverviewError] = useState(false);
  const [announce, setAnnounce] = useState("");
  const [undo, setUndo] = useState<Undo | null>(null);
  const [evidence, setEvidence] = useState<number | null>(null);
  const [focusComposer, setFocusComposer] = useState(0);
  const overviewSeq = useRef(0);
  const bookRef = useRef<Book | null>(null);       // the newest book, for saves that wait their turn
  useEffect(() => { bookRef.current = book; }, [book]);
  const [account, setAccount] = useState<Account>({ status: accountsEnabled ? "loading" : "guest" });
  const signedRef = useRef(false);            // true while working on a shop's server book
  const tokenRef = useRef<string | null>(null);
  const shopRef = useRef<string | null>(null);     // the shop open in THIS tab (another tab may have another one open)
  const [done, setDone] = useState<string | null>(null);
  const [signedOut, setSignedOut] = useState(false);
  const chatNo = useRef(0);                        // goes up with every new conversation: late answers to an old one are dropped

  // Removals (New chat, Remove statements) reach the server when their Undo closes. Each one remembers the shop it
  // was pressed in, and runs early if something new is about to be added there, so it can never take that with it.
  const removals = useRef(new Map<"chat" | "statements", { timer: ReturnType<typeof setTimeout>; run: () => Promise<void>; note: Removal }>());
  const userRef = useRef("");
  const undoOf = useRef<"chat" | "statements" | "book" | "draft" | null>(null);
  const runRemoval = useCallback(async (which?: "chat" | "statements") => {
    for (const key of which ? [which] : (["chat", "statements"] as const)) {
      const r = removals.current.get(key);
      if (!r) continue;
      clearTimeout(r.timer);
      removals.current.delete(key);
      if (undoOf.current === key) { undoOf.current = null; setUndo(null); }
      await r.run();
    }
  }, []);
  const removeLater = useCallback((key: "chat" | "statements", shop: string, run: () => Promise<unknown>, failed: () => void, name?: string) => {
    const note: Removal = { what: key, shop, user: userRef.current, at: Date.now(), tab: TAB, ...(name ? { name } : {}) };
    noteRemoval(note);
    // it stays noted until the server has done it: with no signal, it is finished the next time the app opens
    const go = async () => { await run().then(() => forgetRemoval(note)).catch(failed); };
    // while its Undo is still on screen (a pointer or the keyboard can hold it there) nothing is removed yet
    const due = () => {
      if (undoOf.current === key) { mine.timer = setTimeout(due, 1000); return; }
      removals.current.delete(key); void go();
    };
    const mine = { timer: setTimeout(due, 10_500), run: go, note };
    removals.current.set(key, mine);
    return () => { clearTimeout(mine.timer); removals.current.delete(key); forgetRemoval(note); };
  }, []);
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const ch = new BroadcastChannel(TABS);
    ch.onmessage = (e) => { if (e.data?.who === TAB) ch.postMessage({ here: TAB }); };
    return () => ch.close();
  }, []);
  useEffect(() => {
    // the app is closed (or the page reloaded) with an Undo still open: that settles it
    const leaving = () => {
      for (const [key, r] of removals.current) {
        if (tokenRef.current) removeOnLeaving(key, { token: tokenRef.current, businessId: r.note.shop }, secondsSince(r.note.at), r.note.name);
        clearTimeout(r.timer);
        removals.current.delete(key);
        if (undoOf.current === key) { undoOf.current = null; setUndo(null); }
      }
    };
    window.addEventListener("pagehide", leaving);
    return () => window.removeEventListener("pagehide", leaving);
  }, []);
  /** leaving a shop (or the guest view): nothing of it may follow into the next one */
  const clearScreen = useCallback(() => {
    undoOf.current = null; setUndo(null); setEvidence(null); setDone(null); setNotice(null); setSignedOut(false);
    chatNo.current += 1;
  }, []);

  // ---- guest mode: records on this device (unchanged) --------------------------
  const loadGuest = useCallback(() => {
    signedRef.current = false;
    shopRef.current = null;
    setSigned(null);
    clearScreen();
    setAccount({ status: "guest" });
    const saved = readChat();
    const b = readBook();
    setStatements(saved.statements);
    setMessages(withRetry(settle(saved.messages, b), chatText(read<Partial<Settings>>(SETTINGS_KEY, {}).replyLang).chat.couldNotAnswer));
    if (b) {
      setBook(b);
      setReady(true);
      return;
    }
    let unreadable = false;
    try { unreadable = localStorage.getItem(BOOK_KEY) !== null; } catch { /* blocked */ }
    if (unreadable) setNotice(t.chat.bookUnreadable);
    sampleBook().then((sb) => { setBook(sb); write(BOOK_KEY, sb); })
      .catch(() => setNotice(t.chat.sampleFailed))
      .finally(() => setReady(true));
  }, [clearScreen]);

  // no signal when the app was first opened: get the sample shop as soon as the server can be reached
  useEffect(() => {
    if (!ready || book || account.status !== "guest") return;
    const again = () => { sampleBook().then((sb) => { setBook((cur) => cur ?? sb); write(BOOK_KEY, readBook() ?? sb); setNotice(null); }).catch(() => undefined); };
    window.addEventListener("online", again);
    const id = setInterval(again, 10_000);
    return () => { window.removeEventListener("online", again); clearInterval(id); };
  }, [ready, book, account.status]);

  // another tab of this browser saved something: show the same book and chat here
  const quiet = useRef(true);
  const fromOtherTab = useRef(false);
  useEffect(() => { quiet.current = !busy && !messages.some((m) => m.role === "assistant" && m.pendingState === "saving"); }, [busy, messages]);
  useEffect(() => {
    const changed = (e: StorageEvent) => {
      if (signedRef.current) return;
      if (e.key === BOOK_KEY) { const b = readBook(); if (b) setBook(b); }
      if (e.key === STORE_KEY && quiet.current) {
        const c = readChat();
        fromOtherTab.current = true;                  // shown here, not written back: an echo could undo what that tab does next
        setStatements(c.statements); setMessages(settle(c.messages, readBook()));
      }
    };
    window.addEventListener("storage", changed);
    return () => window.removeEventListener("storage", changed);
  }, []);

  // ---- signed in: the shop's book, statements and synced chat come from the server ----
  const openShop = useCallback(async (token: string, info: Awaited<ReturnType<typeof fetchMe>>, wanted?: string | null) => {
    const shops = info.businesses;
    const shopId = shops.find((b) => b.id === (wanted ?? read<string | null>(SHOP_KEY, null)))?.id ?? shops[0]?.id ?? null;
    const base = { status: "signed" as const, userId: info.user.id, email: info.user.email, name: info.user.name, shops };
    signedRef.current = true;
    userRef.current = info.user.id;
    clearScreen();
    shopRef.current = shopId;
    if (!shopId) {
      setSigned(null);
      setBook(null); setStatements([]); setMessages([]);
      setAccount({ ...base, shopId: null, role: null });
      setReady(true);
      return;
    }
    write(SHOP_KEY, shopId);
    setSigned({ token, businessId: shopId });
    // finish what was removed just before the app was closed; not one whose Undo may still be open in another tab
    for (const r of readRemovals().filter((x) => x.shop === shopId && x.user === info.user.id && x.tab !== TAB)) {
      if (secondsSince(r.at) < 15 && await otherTabOpen(r.tab)) continue;
      const at = { token, businessId: shopId };
      await (r.what === "chat" ? clearChat(at, secondsSince(r.at)) : removeShopStatements(at, secondsSince(r.at), r.name))
        .then(() => forgetRemoval(r))
        .catch((e) => { if (e instanceof ApiError && !passing(e)) forgetRemoval(r); });      // refused for good: don't ask again
    }
    const [b, h] = await Promise.all([shopBook(shopId), chatHistory()]);
    setBook(b.book);
    setStatements(b.statements as Statement[]);
    const cancelled = new Set(list<string>(read<unknown>(CANCELLED_KEY, [])));
    setMessages(settle(h.messages.map((m): Message => {
      if (m.role !== "assistant") return { role: m.role as "user" | "error", text: String(m.text ?? "") } as Message;
      const pending = isSlip(m.pending) ? m.pending : null;
      const saved = pending ? b.book.log.find((e) => e.pending_id === pending.id) : undefined;
      return { role: "assistant", text: String(m.text ?? ""), toolCalls: goodCalls(m.toolCalls),
               mode: m.mode as "free" | "ai" | "fallback", question: m.question as string | undefined, pending, taps: goodTaps(m.taps), then: goodTaps(m.then),
               pendingState: pending ? (saved ? "saved" : m.cancelled === true || cancelled.has(pending.id) ? "cancelled" : "open") : undefined, savedId: saved?.id,
               changed: m.changed === true || undefined };
    }), b.book));
    // cancelled on this device while there was no signal, or before cancels were shared: tell the server now
    for (const m of h.messages) {
      if (isSlip(m.pending) && !m.cancelled && cancelled.has(m.pending.id) && !b.book.log.some((e) => e.pending_id === (m.pending as Pending).id))
        void cancelSlip(m.pending.id).catch(() => undefined);
    }
    setAccount({ ...base, shopId, role: b.role });
    setReady(true);
  }, [clearScreen]);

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
    const draft = read<unknown>(DRAFT_KEY, "", "session");
    setInput(typeof draft === "string" ? draft : "");
    setSettings((s) => ({ ...s, ...read<Partial<Settings>>(SETTINGS_KEY, {}) }));
    health().then((h) => { setProvider(h.provider); setHybrid(!!h.hybrid); setAiForShops(!!h.ai_for_accounts); })
      .catch(() => setNotice(OFFLINE_NOTICE));
    if (!accountsEnabled) { loadGuest(); return; }
    const sb = getSupabase();
    // a sign-in that ran out mid-use: renew it once and carry on; only then ask to sign in again
    onSessionExpired(async () => {
      const { data } = await sb.auth.refreshSession().catch(() => ({ data: { session: null } }));
      if (!data.session) { setSignedOut(true); return null; }
      tokenRef.current = data.session.access_token;
      return data.session.access_token;
    });
    sb.auth.getSession().then(({ data }) => {
      if (data.session) void enterSigned(data.session.access_token); else loadGuest();
    }).catch(() => loadGuest());
    const { data: sub } = sb.auth.onAuthStateChange((event, session) => {
      if (event === "TOKEN_REFRESHED" && session) {
        tokenRef.current = session.access_token;
        // the shop open in this tab, not the one last opened in any tab
        if (signedRef.current && shopRef.current) setSigned({ token: session.access_token, businessId: shopRef.current });
      } else if (event === "SIGNED_OUT") {
        loadGuest();
      }
    });
    return () => sub.subscription.unsubscribe();
  }, [enterSigned, loadGuest]);

  const signOut = useCallback(async () => {
    await runRemoval();
    write(DRAFT_KEY, null, "session"); setInput("");
    // "local": this device is signed out even with no signal, and the owner's other devices stay signed in
    if (accountsEnabled) await getSupabase().auth.signOut({ scope: "local" }).catch(() => undefined);
    loadGuest();
  }, [loadGuest, runRemoval]);
  const signInAgain = useCallback(async () => {
    if (accountsEnabled) await getSupabase().auth.signOut({ scope: "local" }).catch(() => undefined);
    window.location.assign("/signin");
  }, []);

  const switchShop = useCallback((id: string) => {
    const token = tokenRef.current;
    if (token) void runRemoval().then(() => enterSigned(tokenRef.current ?? token, id));
  }, [enterSigned, runRemoval]);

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
    if (fromOtherTab.current) { fromOtherTab.current = false; return; }
    if (ready && !signedRef.current && write(STORE_KEY, { statements, messages: recent(messages) }) === "full")
      setNotice(t.chat.storageFull);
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
  /** a saved entry: never say "Saved" for something this phone could not keep */
  const keepEntry = useCallback((b: Book) => {
    if (!isBook(b)) throw new BrokenReply();            // never let a half-received answer replace the book
    const kept = signedRef.current ? "ok" : write(BOOK_KEY, b);
    if (kept === "full") throw new Error(t.chat.storageFull);
    if (kept === "blocked") setNotice(t.chat.storageBlocked);
    bookRef.current = b;
    setBook(b);
  }, []);

  const messagesRef = useRef<Message[]>([]);
  useEffect(() => { messagesRef.current = messages; }, [messages]);
  const statementsRef = useRef<Statement[]>([]);
  useEffect(() => { statementsRef.current = statements; }, [statements]);
  const onFiles = useCallback(async (files: FileList | null) => {
    if (!files) return;
    const picked = Array.from(files);       // at once: the input is emptied as soon as this first waits
    setUploading(true);
    setNotice(null);
    await runRemoval("statements");
    const added: string[] = [];
    const problems: string[] = [];
    // banks reuse file names: a different file called the same is kept beside the first, never instead of it
    const taken = new Map(statementsRef.current.map((x) => [x.name, x.text]));
    for (const file of picked) {
      if (taken.size >= MOST_STATEMENTS) { problems.push(`${file.name}: ${t.chat.tooManyStatements(MOST_STATEMENTS)}`); continue; }
      try {
        const st = await parseStatement(file);
        st.name = freeName(st.name, st.text, taken);
        taken.set(st.name, st.text);
        if (signedRef.current) await saveStatement(st.name, st.text);   // kept with the shop
        setStatements((l) => [...l.filter((x) => x.name !== st.name), st]);
        added.push(st.register ? `${st.name}: ${st.imported} entries added as a sales file, kept apart from your bank money.` : `${st.name}: ${st.imported} transactions added.`);
      } catch (e) {
        problems.push(`${file.name}: ${(e as Error).message}`);
      }
    }
    // a problem is said in full where it can be read; the short "added" line never covers it
    if (problems.length) { setDone(null); setNotice([...problems, ...added].join(" ")); }
    else if (added.length) { setDone(added.join(" ")); setAnnounce(added.join(" ")); }
    setUploading(false);
  }, [runRemoval]);

  const useSample = useCallback(async () => {
    setUploading(true);
    setNotice(null);
    try {
      await runRemoval("statements");
      const s = await sampleStatement();
      const st = await parseStatement(new File([s.text], s.name, { type: "text/csv" }));
      if (signedRef.current) await saveStatement(st.name, st.text);
      setStatements([st]);
      const line = `Sample statement added: ${st.imported} transactions.`;
      setDone(line); setAnnounce(line);
    } catch (e) {
      setNotice((e as Error).message);
    }
    setUploading(false);
  }, []);

  const removeStatements = useCallback(async (name?: string) => {
    await runRemoval("statements");                     // one removed a moment ago settles first, so its Undo can't bring this one back
    const before = statements;
    setStatements(name ? before.filter((s) => s.name !== name) : []);
    const at = signedHere();
    const cancel = signedRef.current && at
      ? removeLater("statements", at.businessId, () => removeShopStatements(at, 0, name), () => setNotice(t.records.error), name) : () => {};
    undoOf.current = "statements";
    setUndo({ message: name ? t.records.removedOne(name) : t.records.removed, undo: () => { cancel(); setStatements(before); } });
  }, [statements, removeLater, runRemoval]);

  const newConversation = useCallback(() => {
    const before = messages;
    chatNo.current += 1;
    setMessages([]);
    asking.current = false;
    setBusy(false);
    setEvidence(null);
    const at = signedHere();
    const cancel = signedRef.current && at ? removeLater("chat", at.businessId, () => clearChat(at), () => undefined) : () => {};
    undoOf.current = "chat";
    setUndo({ message: chatText(settings.replyLang).chat.newConversation, undo: () => {
      cancel();
      setMessages(withRetry(settle(before, bookRef.current), chatText(settings.replyLang).chat.couldNotAnswer));
    } });
  }, [messages, removeLater, settings.replyLang]);

  const resetBook = useCallback(async () => {
    const before = book;
    try {
      const sb = await sampleBook();
      saveBook(sb);
      undoOf.current = "book";
      setUndo({ message: t.settings.resetDone, undo: () => saveBook(before) });
    } catch (e) {
      setNotice(`Couldn't reset the records: ${(e as Error).message}`);
    }
  }, [book, saveBook]);
  /** something new was said or saved, so going back to an older copy would lose it */
  const dropUndo = useCallback((...kinds: ("chat" | "book")[]) => {
    if (undoOf.current && kinds.includes(undoOf.current as "chat" | "book")) { undoOf.current = null; setUndo(null); }
  }, []);

  const setBusinessName = useCallback(async (name: string) => {
    if (!book || !name.trim()) return;
    if (signedRef.current && account.status === "signed" && account.shopId) {
      // the shop profile (not a ledger entry); only the owner may change it (database policy)
      const { data, error } = await getSupabase().from("businesses").update({ name: name.trim().slice(0, 120) })
        .eq("id", account.shopId).select("id");
      if (error || !data?.length) throw new Error(t.settings.nameFailed);
      saveBook({ ...book, business: name.trim() });
      return;
    }
    saveBook({ ...book, business: name.trim().slice(0, 80) });
  }, [book, saveBook, account]);

  const updateSettings = useCallback((s: Partial<Settings>) => setSettings((old) => ({ ...old, ...s })), []);

  // ---- the conversation -----------------------------------------------------------
  const setSlip = useCallback((index: number, state: SlipState, extra: { savedId?: string; slipNote?: string; againOf?: string } = {}) => {
    setMessages((ms) => ms.map((m, i) => (i === index && m.role === "assistant" ? { ...m, pendingState: state, ...extra } : m)));
  }, []);
  /** the same, found by the slip's own id (its place in the chat can change while it waits) */
  const setSlipById = useCallback((pendingId: string, state: SlipState, extra: { savedId?: string; slipNote?: string; againOf?: string } = {}) => {
    setMessages((ms) => ms.map((m) => (m.role === "assistant" && m.pending?.id === pendingId
      ? { ...m, pendingState: state, ...extra } : m)));
  }, []);

  // ---- confirmed slips waiting for signal ----------------------------------------------
  const flushing = useRef(false);
  // Saves go one after another, each on the book the one before it left behind: two Confirms
  // pressed together must both end up in the book.
  const lastSave = useRef<Promise<unknown>>(Promise.resolve());
  // A guest's book lives in this browser and may be open in another tab: take turns with it too, and start from
  // what that tab last saved.
  const inTurn = useCallback(<T,>(save: (from: Book) => Promise<T>): Promise<T> => {
    const go = () => save((signedRef.current ? null : readBook()) ?? bookRef.current!);
    const turn = () => (!signedRef.current && navigator.locks
      ? navigator.locks.request("cashflow-copilot:save", go) as Promise<T> : go());
    const mine = lastSave.current.then(turn, turn);
    lastSave.current = mine.catch(() => undefined);
    return mine;
  }, []);
  const [waitingCount, setWaitingCount] = useState(0);
  const outbox = readOutbox;
  const keepOutbox = (w: Waiting[]) => { write(OUTBOX_KEY, w); setWaitingCount(w.filter((x) => x.shop === currentShop()).length); };

  /** "Already saved": an earlier try did save it and only the answer was lost, or another tab confirmed it. Shown as what it is. */
  const alreadyKept = useCallback(async (e: unknown, pending: Pending): Promise<boolean> => {
    if (!(e instanceof ApiError) || e.status !== 409 || e.duplicateOf) return false;
    const now = signedRef.current ? (shopRef.current ? (await shopBook(shopRef.current).catch(() => null))?.book ?? null : null) : readBook();
    const entry = now?.log.find((x) => x.pending_id === pending.id);
    if (!now || !entry) return false;
    bookRef.current = now;
    setBook(now);
    keepOutbox(outbox().filter((x) => x.pending.id !== pending.id));
    setSlipById(pending.id, "saved", { savedId: entry.id });
    setAnnounce(chatText(settings.replyLang).slip.saved);
    return true;
  }, [setSlipById, settings.replyLang]);

  /** Signed in: a cancel is kept with the shop as well as on this device. If another device had already saved the slip, say so. */
  const shareCancel = useCallback((slip: string, changed = false) => {
    write(CANCELLED_KEY, [...list<string>(read<unknown>(CANCELLED_KEY, [])), slip].slice(-200));
    void cancelSlip(slip, changed).then(async (r) => {
      if (!r.saved || !shopRef.current) return;
      write(CANCELLED_KEY, list<string>(read<unknown>(CANCELLED_KEY, [])).filter((x) => x !== slip));
      const now = (await shopBook(shopRef.current)).book;
      bookRef.current = now;
      setBook(now);
      setSlipById(slip, "saved", { savedId: r.saved });
      const said = chatText(settings.replyLang).slip.savedElsewhere(r.saved);
      setNotice(said); setAnnounce(said);
    }).catch(() => undefined);                       // no signal: this device remembers it, and tells the server when the shop next opens
  }, [setSlipById, settings.replyLang]);

  // back to this screen: slips cancelled meanwhile on another device are closed here too
  useEffect(() => {
    const back = () => {
      if (document.visibilityState !== "visible" || !signedRef.current || !quiet.current) return;
      if (!messagesRef.current.some((m) => m.role === "assistant" && m.pending && m.pendingState === "open")) return;
      const shop = shopRef.current;
      void chatHistory().then((h) => {
        if (shopRef.current !== shop) return;
        const gone = new Set(h.messages.filter((m) => m.cancelled === true && isSlip(m.pending)).map((m) => (m.pending as Pending).id));
        if (gone.size) setMessages((ms) => ms.map((m) => (m.role === "assistant" && m.pending && m.pendingState === "open" && gone.has(m.pending.id) ? { ...m, pendingState: "cancelled" } : m)));
      }).catch(() => undefined);
    };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);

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
          const res = await inTurn(async (from) => {
            const r = await confirmEntry(from, next.pending, next.again);
            keepEntry(r.book);
            return r;
          });
          setSlipById(next.pending.id, "saved", { savedId: res.entry?.id });
          setAnnounce(res.message);
        } catch (e) {
          if (e instanceof NetworkError || passing(e)) break;         // still no signal, or the server is busy: keep it, try later
          const msg = (e as Error).message;
          if (await alreadyKept(e, next.pending)) continue;
          if (goneElsewhere(e)) {
            setSlipById(next.pending.id, "cancelled", { slipNote: msg });
            setAnnounce(msg);
            keepOutbox(outbox().filter((x) => x.pending.id !== next.pending.id));
            continue;
          }
          const dup = isRepeat(e);
          setSlipById(next.pending.id, dup ? "duplicate" : "failed", { slipNote: msg, againOf: dup ? (e as ApiError).duplicateOf : undefined });
          setAnnounce(msg);
        }
        keepOutbox(outbox().filter((x) => x.pending.id !== next.pending.id));
      }
    } finally { flushing.current = false; }
    refreshOverviewRef.current();
  }, [keepEntry, setSlipById, inTurn, alreadyKept]);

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

  const confirming = useRef(new Set<string>());            // slips being sent right now: a second tap does nothing
  /** The ONLY save path in the app: the owner pressed Confirm on a slip. */
  const confirm = useCallback(async (index: number, pending: Pending, again?: string) => {
    if (!book || confirming.current.has(pending.id)) return;
    confirming.current.add(pending.id);
    dropUndo("chat", "book");
    setSlip(index, "saving", { slipNote: undefined, againOf: undefined });
    try {
      const res = await inTurn(async (from) => {
        const r = await confirmEntry(from ?? book, pending, again);
        keepEntry(r.book);
        return r;
      });
      setSlipById(pending.id, "saved", { savedId: res.entry?.id });
      setAnnounce(res.message);
      if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) navigator.vibrate?.(12);   // one light tick in the hand, only after a real save
    } catch (e) {
      const msg = (e as Error).message;
      if (e instanceof NetworkError) {
        // no signal: keep the owner's Confirm on this phone and send it when the connection is back
        keepOutbox([...outbox().filter((x) => x.pending.id !== pending.id),
                    { shop: currentShop(), pending, at: new Date().toISOString(), again }]);
        setSlipById(pending.id, "waiting");
        setAnnounce(chatText(settings.replyLang).slip.waitingNote);
        return;
      }
      if (await alreadyKept(e, pending)) return;
      if (goneElsewhere(e)) { setSlipById(pending.id, "cancelled", { slipNote: msg }); setAnnounce(msg); return; }
      if (isRepeat(e)) {
        setSlipById(pending.id, "duplicate", { slipNote: msg, againOf: e.duplicateOf });
        setAnnounce(msg);
        return;
      }
      const ct = chatText(settings.replyLang).chat;
      if (passing(e) || msg === t.chat.storageFull) {
        // nothing wrong with the entry: keep Confirm on the slip so it needn't be typed again
        setSlipById(pending.id, again ? "duplicate" : "open", { slipNote: `${ct.notSaved} ${msg}`, againOf: again });
        setAnnounce(`${ct.notSaved} ${msg}`);
        return;
      }
      setSlipById(pending.id, "failed", { slipNote: msg });
      setMessages((m) => [...m, { role: "error", text: `${ct.notSaved} ${msg}` }]);
      setAnnounce(`${ct.notSaved} ${msg}`);
    } finally { confirming.current.delete(pending.id); }
  }, [book, keepEntry, setSlip, setSlipById, settings.replyLang, inTurn, dropUndo, alreadyKept]);

  const cancel = useCallback((index: number) => {
    setSlip(index, "cancelled");
    const was = messagesRef.current[index];
    const words = chatText(settings.replyLang);
    if (signedRef.current) {
      const m = messagesRef.current[index];
      if (m?.role === "assistant" && m.pending) shareCancel(m.pending.id);
    }
    setAnnounce(was?.role === "assistant" && was.pending?.action === "correction" ? words.slip.keptNote : words.chat.cancelled);
  }, [setSlip, settings.replyLang]);

  const goToChat = useCallback(() => {
    if (pathname !== "/") startTransition(() => router.push("/"));
  }, [pathname, router]);

  /** Put a question in the composer (not sent) and open Chat. */
  const prefill = useCallback((q: string) => {
    const typed = inputRef.current;
    if (typed.trim() && typed.trim() !== q.trim()) {      // something was half typed: one tap brings it back
      undoOf.current = "draft";
      setUndo({ message: chatText(settings.replyLang).chat.draftReplaced, undo: () => setInput(typed) });
    }
    setInput(q);
    setFocusComposer((n) => n + 1);
    goToChat();
  }, [goToChat, settings.replyLang]);

  const viaRef = useRef<"typed" | "voice">("typed");
  const markVoice = useCallback(() => { viaRef.current = "voice"; }, []);
  const asking = useRef(false);                            // at once, before the screen has redrawn
  const ask = useCallback(async (text: string, via?: "typed" | "voice" | "suggestion", rest?: Tap[]) => {
    const q = text.trim();
    if (!q || busy || asking.current) return;
    asking.current = true;
    const how = via ?? viaRef.current;
    viaRef.current = "typed";
    goToChat();
    dropUndo("chat");
    setDone(null);
    const mine = chatNo.current;
    const history: Turn[] = messages
      .filter((m): m is Exclude<Message, { role: "error" }> => m.role !== "error")
      .map((m) => ({ role: m.role, content: whatBecame(m).slice(0, 8000) }))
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
      await runRemoval("chat");                         // the old chat goes before this question arrives, never with it
      const res = await sendMessage(q, statements, history, book, how);
      if (mine !== chatNo.current) return;              // New chat was pressed meanwhile
      const said = res.said ?? q;                       // a card or Aadhaar number typed here is hidden at once, and never sent again
      // several items in one message: the ones still to come follow the slip they came with, through a question or a correction
      const was = messagesRef.current.findLast((x) => x.role === "assistant");
      const then = rest ?? (res.then?.length ? res.then : was?.role === "assistant" && (res.replaces || (!was.pending && res.pending)) ? was.then : undefined);
      if (res.replaces) {                               // "no, make it 3": the old slip can't be confirmed as well
        const old = messagesRef.current.findLast((x) => x.role === "assistant" && x.pending && x.pendingState === "open");
        if (signedRef.current && old?.role === "assistant" && old.pending) shareCancel(old.pending.id, true);
        setMessages((m) => { const at = m.findLastIndex((x) => x.role === "assistant" && x.pending && x.pendingState === "open");
          return at < 0 ? m : m.map((x, i) => (i === at ? { ...x, pendingState: "cancelled", changed: true } as Message : x)); });
      }
      setMessages((m) => [...(said === q ? m : m.map((x) => (x.role === "user" && x.text === q ? { ...x, text: said } : x))), {
        role: "assistant", text: res.reply, toolCalls: res.tool_calls, mode: res.mode, question: res.asked ?? said, outcome: res.outcome, lost: res.lost,
        taps: res.taps?.length ? res.taps : undefined, then: then?.length ? then : undefined,
        pending: res.pending ?? null, pendingState: res.pending ? "open" : undefined,
      }]);
      const first = plainText(res.reply).split("\n")[0].slice(0, 160);
      setAnnounce(res.pending ? `${ct.checkSlip} ${first}` : `${ct.answer} ${first}`);
    } catch (e) {
      // the question stays in the conversation with Retry, so nothing typed is lost
      if (mine !== chatNo.current) return;
      const msg = `${ct.couldNotAnswer} ${e instanceof TooSlow || e instanceof BrokenReply ? ct.tryAgain : e instanceof NetworkError ? ct.offline : e instanceof ApiError ? e.message : ct.tryAgain}`;
      setMessages((m) => [...m, { role: "error", text: msg, retry: q, then: rest }]);
      setAnnounce(msg);
    } finally {
      if (mine === chatNo.current) { asking.current = false; setBusy(false); }
    }
  }, [busy, messages, statements, book, goToChat, settings.replyLang, dropUndo, runRemoval]);

  const badge = provider
    ? (provider === "rules" || (account.status === "signed" && !aiForShops) ? t.mode.free : hybrid ? t.mode.hybrid(provider) : t.mode.ai(provider))
    : null;
  const closeUndo = useCallback(() => { undoOf.current = null; setUndo(null); }, []);
  const closeDone = useCallback(() => setDone(null), []);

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
    // signed in, the chat is kept with the shop; if this fails the slip is still here to confirm
    if (signedRef.current) void keepSlip(p.reply, p.pending).catch(() => undefined);
    router.push("/");
  }, [router]);

  const value = useMemo<Ctx>(() => ({
    account, canSave, signOut, createShop, switchShop, markVoice,
    ready, book, statements, messages, input, setInput, busy, uploading, notice, provider, hybrid, badge,
    settings, updateSettings, setBusinessName, overview, overviewError, refreshOverview,
    lowCount: overview?.attention?.low_stock_count ?? 0,
    ask, prefill, confirm, cancel, onFiles, useSample, removeStatements, newConversation, resetBook,
    announce, setAnnounce, undo, closeUndo, done, closeDone, signInAgain, signedOut, evidence, setEvidence, focusComposer,
    deviceStatements, keepDeviceStatements, dismissDeviceStatements: markOffered, stageImport,
    canChangeBooks, setBooks, waitingCount,
  }), [canChangeBooks, setBooks, waitingCount, stageImport, deviceStatements, keepDeviceStatements, markOffered, ready, book, statements, messages, input, busy, uploading, notice, provider, hybrid, badge, settings,
       updateSettings, setBusinessName, overview, overviewError, refreshOverview, ask, prefill, confirm, cancel,
       onFiles, useSample, removeStatements, newConversation, resetBook, announce, undo, closeUndo, done, closeDone, signInAgain, signedOut, evidence,
       focusComposer, account, canSave, signOut, createShop, switchShop, markVoice]);

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
