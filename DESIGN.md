
# Design Constitution — Cashflow Copilot

> **Purpose:** This document sets the design principles, UX standards and implementation expectations for this chatbot interface. Its evergreen principles are fixed. Section 0 is a dated snapshot of current context. Section 15 holds this product's own decisions. Extend it as the product's identity becomes clearer.

**Status:** Direction chosen, in build (Khata ledger)
**Last fresh scan:** 2026-12-07
**Scope:** All user-facing interface work: layout, components, interaction, responsive behaviour, accessibility, content presentation and motion.

---

## 0. Current context (refresh at each major design pass)

*Time-sensitive. Scanned 2026-12-07. Re-research rather than trusting this section after about March 2027.*

| Finding | Source | Verdict | Why, for this product |
|---|---|---|---|
| Trend away from decoration towards deliberate, trust-building UI; AI as an optional copilot, not an autopilot | https://blog.tubikstudio.com/?p=17271 | Adopt | Matches "calm and trustworthy"; the owner stays in charge of every entry |
| Data-dense utilitarian screens returning for expert workflows | https://trends.daisyui.com/ui-design-trends-2026/ | Adapt | Ledger rows with right-aligned tabular figures, but phone-sized and not cramped |
| Hybrid interfaces: conversation plus familiar controls | https://www.uxpin.com/studio/blog/icon-design-trends/ | Adopt | Tap-to-ask stock rows and grouped Check / Record prompts beside the composer |
| Pre-action preview before an agent acts (describe, confirm, then execute) | https://dev.to/victor_desg/agent-ux-is-not-chatbot-ux-and-most-teams-in-2026-ship-them-as-if-they-were-23bi | Adopt (signature) | The entry slip: every write is previewed and saved only on Confirm |
| Generic placeholders like "Ask anything…" leave users stuck | https://thefrontkit.com/blogs/ai-chat-ui-best-practices | Adopt | Prompts come from the shop's real jobs; placeholder says what can be recorded |
| Token streaming as baseline | https://dev.to/greedy_reader/best-ai-chat-ui-kits-chatbot-templates-in-2026-7-options-compared-3de0 | Defer | Backend returns whole answers (most in < 1 s in free mode); add Stop and streaming states when the API streams |
| Liquid Glass / glassmorphism, claymorphism, Y2K chrome | https://mockflow.com/blog/ui-design-trends | Reject | No layering reason; costs contrast and performance on low-end phones |
| Dark mode expected as standard | https://abp.io/community/articles/ui-ux-trends-that-will-shape-2026-bx4c2kow | Adopt | Both themes, chosen separately (blue-black ledger at night) |
| Indian fintech: ease of use read as trustworthiness; vernacular and Devanagari-ready type | https://www.billcut.com/blogs/fintech-migration-web-to-mobile-india | Adopt | Mukta covers Latin and Devanagari in one family for later Hindi support |
| Digitising the existing khata habit rather than making owners into accountants | https://miracuves.com/blog/what-is-khatabook-and-how-does-it-work.md | Adopt | The direction's source: ledger rows, slips, entry numbers |

- **Current "generic AI" tells to avoid:** Inter plus blue-to-purple gradient plus three rounded cards (https://www.925studios.co/blog/ai-slop-design-tells); the default 12/14/16/18/24/30… font-size stack (https://github.com/Laith0003/ux-skill/wiki/How-to-detect-AI-slop-in-your-design); clear-but-useless error copy (https://builtin.com/articles/ai-design-slop-era); centred hero plus suggestion pills; sparkle icons.
- **Platform features now safe to use:** `field-sizing: content` (Baseline newly available, June 2026: https://web.dev/blog/baseline-digest-jun-2026), used for the composer with a JavaScript fallback; OKLCH colour, `text-wrap: balance / pretty`, `:has()` (widely available).
- **Accessibility and legal baseline for target markets:** WCAG 2.2 AA. WCAG 3 is still a Working Draft (September 2026 update) and does not replace WCAG 2 (https://www.w3.org/WAI/WCAG3). India has draft RPwD (Amendment) Rules 2026 proposing enforceable digital accessibility with Accessibility Conformance Reports (https://isoclive.substack.com/p/india-pwd); track it before launch.

---

## 1. How to use this document

### Priority order

When design decisions conflict, resolve them in this order:

1. User understanding and task completion
2. Accessibility and inclusion
3. Clarity and information hierarchy
4. Honesty and trust (system status, AI limits, data handling)
5. Consistency and predictability
6. Performance and responsiveness
7. Identity, personality and visual refinement

An interface that looks impressive but is harder to understand or use has failed. Equally, an interface that is usable but indistinguishable from every competitor has left value on the table. Identity comes last in priority, but it is not optional.

### Rules for whoever builds this (human or AI)

- Inspect the existing codebase, framework, component library and visual patterns before changing anything.
- Extend existing patterns. Do not introduce a second design system.
- Do not invent brand identity silently. Where section 15 is `[TBD]`, propose options and ask, or mark the choice `[ASSUMED]`.
- Do not redesign unrelated parts of the product while implementing a focused feature.
- Prefer reusable, composable components and design tokens over one-off styling.
- Explain non-obvious trade-offs briefly.
- When a requirement is ambiguous, choose the simplest accessible solution that fits the product.
- Trends are inputs, not principles. Every visual effect must serve a purpose or express identity on purpose.
- Keep this document and the implementation aligned. When a project-wide rule is agreed, add it here and in the decisions log.

---

## 2. Core design philosophy

The interface should feel **clear, calm, capable, trustworthy, and warm and familiar, like a careful munim who knows your shop**.

### 2.1 Clarity over decoration

- Every visible element helps users understand, navigate, decide or act, or carries identity deliberately.
- Avoid decoration that competes with the conversation.
- Use whitespace to create structure, not emptiness.
- Prefer direct labels over clever but ambiguous wording.
- Make the primary action obvious without making every action loud.

### 2.2 Function creates form

- Establish the user's primary task before designing a screen.
- Give the most important content the strongest visual priority.
- Keep secondary tools available but quiet.
- Do not add controls only because competing chat products have them.
- Ask whether chat is even the right interface for a given task. Sometimes a button, a form or a direct-manipulation control is better than asking the user to type.

### 2.3 Consistency creates confidence

- The same component looks and behaves the same everywhere.
- Use shared tokens for spacing, colour, type, radius, borders, elevation and motion.
- Use familiar interaction patterns unless there is a strong reason to depart.
- Similar actions get similar labels, placement and feedback.

### 2.4 User control and trust

- Users can always tell what the system is doing and why.
- Never imply an action succeeded before it has.
- Make consequential actions reversible where practical, and ask for consent before the AI acts on the user's behalf.
- Preserve user input when errors occur.
- Make privacy, data handling, costs and AI limitations understandable where relevant, said once and clearly rather than repeated on every message.

### 2.5 Identity on purpose

- The product should be recognisable without its logo.
- Identity comes from deliberate choices (type, colour logic, voice, composition, one signature move), not from added decoration.
- The signature move must not compromise any accessibility or clarity rule.

---

## 3. Visual hierarchy and composition

A user should understand the structure of a screen at a glance.

- One clear primary focus per screen or major section.
- Express hierarchy through size, weight, contrast, position and spacing.
- Group related items and separate unrelated ones.
- Align to a consistent grid and shared edges. Use indentation to show nesting.
- Keep reading order natural and predictable.
- Avoid competing headings, multiple primary buttons and unnecessary emphasis.
- Keep long text at a comfortable measure. Never stretch it across a wide desktop viewport.
- Never rely on colour alone to convey status or meaning.

### Layout discipline

- Use a small, repeatable spacing scale.
- Design for real content: long messages, code, tables, citations, agent steps and empty states.
- Let content set container height. Avoid fixed heights that clip.
- Keep important controls visible and reachable, and respect device safe areas.
- Compose for this product's content rather than a stock template. A layout should look like it was made for what it holds.

### Whitespace

- Give related elements enough proximity to read as a group, and separate groups clearly.
- Avoid both cramped and needlessly sparse layouts. Choose density deliberately (see section 15).
- Keep spacing between repeated items consistent.

---

## 4. Typography and content readability

- Use a restrained type scale with clear roles: display, heading, section heading, body, secondary, label and metadata.
- Choose typefaces **for a reason**: readability at chat sizes, character that matches the product, and dependable fallbacks. A default font chosen by inertia is not a choice.
- Use weight for hierarchy without piling up weights.
- Keep body text comfortably large, with line height suited to both scanning and long reading.
- Limit line length for paragraphs.
- Never put important information in small, low-contrast text.
- No all caps for long labels or sentences. Avoid excessive italics, underlining or decorative type in reading text.
- Support user text scaling and zoom without clipping or overlap.
- Use balanced or pretty text wrapping for headings and short text where supported.

### Content design and voice

- Write interface copy in plain, concise language **in the product's voice** (section 15).
- Use verbs for actions: "Copy", "Retry", "Save", "Edit". Button labels describe the outcome.
- Avoid unexplained jargon. Keep helper text next to its control.
- Separate user-facing language from internal system terms.
- Status messages describe what is actually happening ("Searching 3 sources…"), not a vague "Thinking…" where more is known.

---

## 5. Colour and visual system

The palette is defined in section 15.

- Use semantic tokens, not raw values scattered through components.
- Define roles: background, surface, elevated surface, primary text, secondary text, border, primary action, focus, success, warning, error and info.
- Build from four to six named colours with roles. Define them in a perceptual colour space such as OKLCH where supported, so tints and dark-mode variants stay even.
- Meet contrast requirements for text and for non-text UI such as borders, icons and focus rings, checked in real context and not only as swatches.
- Use the same treatment for the same semantic state everywhere.
- Use accent colour sparingly so that important actions stay distinctive.
- Design light and dark themes intentionally if both are supported. Do not just invert.

### Needs a product-specific reason (otherwise remove)

Generic AI gradients and neon accents, gradient text, glassmorphism and blur, strong shadows on every card, multiple competing accents, low-contrast grey text, decorative borders everywhere, and colourful backgrounds behind long body text. Add the current wave from section 0.

---

## 6. Spacing, shape, borders and elevation

- **Spacing:** use a base unit and a consistent scale, with tokens for padding, gaps and section separation. Do not patch poorly structured components with margins.
- **Shape:** use a limited radius scale (small controls, standard components, large containers). Use shape to signal grouping and role. Do not round everything indiscriminately. Give the same role the same corners.
- **Borders and shadows:** use borders to clarify boundaries or states. Use elevation sparingly to show layering. Keep separators subtle. Avoid nested cards unless the hierarchy really needs them.

---

## 7. Chatbot-specific experience

The conversation is the primary product surface. AI chat is **not** a messenger, a scripted support bot or a search results page. Copying the wrong reference leads to cute SMS bubbles, dead-end flows or walls of text.

### 7.1 Conversation layout

- Keep a clear, consistent reading order.
- Distinguish user and assistant messages without making either hard to read. Assistant output that reads like a document often works better without a bubble.
- Put readable message width ahead of filling the screen.
- Support long responses, headings, lists, tables, links, code, citations and structured content. Preserve whitespace in code.
- Keep long conversations navigable, for example with jump-to-latest and in-conversation search where useful.
- Avoid bubbles, cards and dividers that fragment a single response.
- Keep message actions close to their message. Keep metadata secondary.

### 7.2 Composer

- Make the composer easy to find, focus and use. It is a primary control.
- Show clearly where to type and how to send. Support multiline input that grows naturally (prefer native auto-sizing where supported over JavaScript resize hacks).
- Never let the composer cover the latest content, including when the on-screen keyboard is open.
- Keep send, stop, attach, voice and other controls visually distinct, with clear disabled, hover, focus, loading and active states.
- Preserve drafts on failed submission and in-conversation navigation.
- Make keyboard conventions (Enter / Shift+Enter) discoverable.
- Make empty-state suggestions specific to real use cases, written in the product's voice.

### 7.3 Conversation states (design every one)

New or empty conversation; suggested prompts; submitted; queued (before the first token); thinking or working (with honest labels for what it is doing); streaming; completed; stopped by the user (keep the partial reply and offer Continue or Regenerate); regenerated (keep prior versions navigable); network or server failure; retry; rate-limited or quota reached; content refused or out of scope; empty search; long-response overflow; attachment upload, processing, success and failure; disabled or unavailable capability; offline.

Feedback is timely, calm and specific. An error says what happened, why if known, and the one action that fixes it. Never use a bare "Something went wrong". Never show fake progress or fake typing delays.

### 7.4 Streaming and generation

- Make it obvious that generation is in progress. Show a queued state if the first token is slow.
- Keep streaming text stable: render Markdown incrementally, reserve space, avoid reflowing code blocks on every token, and batch DOM updates.
- Auto-scroll only when the user is already near the bottom. If they scroll up, hold their position and offer "Jump to latest".
- Keep Stop visible while streaming. Show an incomplete reply differently from a completed one, for example with a caret or marker so a paused stream does not look finished.
- Do not animate every token. Respect reduced motion.

### 7.5 Agent steps, tools and reasoning (if the product acts, not just answers)

- Show what the system is doing in plain language as it happens: tool name or action, its status, and the result. Collapse finished steps so long turns do not become walls.
- Surface the moments that matter, such as decisions, ambiguities and anything that spends money or touches the user's data, instead of dumping every log line.
- Before consequential actions, show what will happen and ask for consent. Let users set how much autonomy the system has where relevant.
- For multi-step tasks, a visible plan or step list often serves better than burying the plan in chat text.
- Pair output with concrete actions where useful, such as Apply, Insert or Open.

### 7.6 Response actions

- Offer copy, regenerate, edit and resubmit, feedback, and source inspection where relevant.
- Keep actions visually secondary, with clear icons, accessible names and tooltips.
- Confirm success immediately. Never show an action that is not implemented.
- Copied content is clean: no hidden labels or UI metadata.

### 7.7 Trust, sources and uncertainty

- When answers draw on retrieval, show sources inline and make them inspectable. Never fake citations.
- Help users verify, since a confident wrong answer is the main failure mode.
- Explain AI limitations once (in the welcome state, on errors and in settings), not on every message.
- Show which model or mode produced a reply where that helps users understand differences.

### 7.8 Rich response content

- Tables stay readable on small screens, with sensible overflow or an alternative layout.
- Code blocks have clear boundaries, readable formatting and a copy action.
- Links are distinguishable from text. Images and media scale within the column, with reserved space.
- Charts have labels and accessible alternatives.
- Use cards and generated UI components only when they improve comparison or action. Do not force every answer into a dashboard.
- Keep semantic heading order.

### 7.9 Conversation navigation (if history exists)

- Starting a new conversation is easy. Existing ones have meaningful titles and are easy to find.
- Show clear active, hover, focus and selected states.
- Keep destructive actions distinct from navigation, with confirmation or undo.
- Navigation works on desktop and mobile.

---

## 8. Interaction design and feedback

Consider these states for every relevant control: default, hover (where hover exists), focus-visible, active, disabled, loading, success and error. Do not add states a control does not need.

- Interactive things look interactive. Use familiar patterns for buttons, inputs, menus, dialogs, tabs and toggles, preferring native elements such as `<dialog>` and popover where suitable.
- Make targets comfortably large.
- Prevent accidental destructive actions. Confirm high-impact ones, and prefer undo over confirmation for routine ones.
- Give immediate feedback. Avoid unexpected navigation or automatic submission.
- Give icon-only controls accessible names and tooltips.
- Make errors actionable.

### Motion

- Use motion to explain a change, provide continuity or confirm an action, or as a deliberate part of the product's character (section 15).
- Keep it short, subtle and consistent across similar components. Prefer native view transitions where supported over heavy libraries.
- No continuous decorative motion near reading content. Never make motion the only signal of a change.
- Respect `prefers-reduced-motion`.

---

## 9. Accessibility and inclusive design

Accessibility is a baseline, not a later enhancement.

**Target:** WCAG 2.2 Level AA, unless section 0 or the project names something stricter. Check section 0 for the current legal baseline in target markets. WCAG 3 is still a draft at the time of writing, and its contrast method is undecided, so do not replace WCAG 2 contrast checks with an experimental algorithm alone.

- All functionality works with a keyboard, with visible focus and no traps.
- Use semantic HTML and native controls first. Use ARIA only when native semantics fall short.
- Meet text and non-text contrast requirements.
- Give controls accessible names and informative images alt text.
- Label form fields and give them useful errors.
- Manage focus correctly in dialogs, menus and dynamic regions.
- Support zoom and text resizing without loss of content or function.
- Meet WCAG 2.2 target-size guidance at minimum, and aim larger.
- Announce important status changes (response started, finished, failed) without reading every streamed token aloud.
- Use logical headings and landmarks.
- Test keyboard-only and with at least one screen reader.

Accessibility is not a contrast check alone, not ARIA patched over avoidable semantic mistakes, and not a final QA task.

---

## 10. Responsive design

Adapt to the available space rather than shrinking.

- **Desktop:** keep conversation content at a readable maximum width. Add sidebars or panels only when they add real utility. Avoid dead space around the conversation.
- **Tablet:** re-evaluate density and navigation. Collapse columns when content is constrained.
- **Mobile:** put the conversation and composer first, in a single column. Keep primary actions reachable. Prevent horizontal overflow. Respect safe areas and the keyboard. Nothing should depend on hover. Menus and dialogs must fit the viewport. Text, code, tables and media must stay usable.
- Use content-driven breakpoints, and container queries for components that live in different-sized regions. Test real content at narrow, medium and wide sizes.

---

## 11. Performance and perceived speed

- Avoid unnecessary re-renders and expensive effects, especially blur and large shadows during streaming.
- Prefer lightweight transitions. Reserve space for media to avoid layout shift. Lazy-load non-critical content.
- Keep input responsive during generation.
- Users tolerate latency they can interpret, so give honest, specific progress for long operations.
- Do not block the whole interface for independent operations. Handle slow and failed networks gracefully.

---

## 12. Design system and component architecture

### Tokens

Keep a central token layer for colour roles, type scale, spacing, radius, borders, elevation, motion duration and easing, z-index layers, and breakpoints or container sizes. Never hardcode repeated values in unrelated components.

### Components

- Build reusable components around real interface patterns. Keep them focused and composable.
- Define variants explicitly rather than adding arbitrary overrides.
- Make state behaviour predictable.
- Avoid premature abstraction and near-duplicate components.
- Document non-obvious behaviour.

### Change discipline

Before adding a component or token:

1. Check whether an existing one already serves.
2. Check whether it is genuinely reusable.
3. Check it across sizes and states.
4. Check accessibility and semantics.
5. Update this document if it sets a new convention.

---

## 13. Anti-patterns

None of these without a clear, product-specific reason:

- Generic AI styling with no tie to this product (see the current tells in section 0).
- A product that would be indistinguishable from competitors if the logo were swapped.
- Visual noise: excessive gradients, glow, blur or shadows.
- Too many font sizes, colours, radii or spacing values.
- Tiny low-contrast labels and controls.
- Mixed icon libraries or styles.
- Different-looking buttons that do the same thing.
- Clickable elements with no hover, focus or pressed feedback.
- Hover-only menus or actions.
- Layouts that break on long responses, or fixed-height areas that clip.
- Unnecessary modals and confirmations.
- Fake loading indicators, fake typing delays or false success messages.
- Decorative animation that distracts from reading.
- Cards nested in cards.
- Generic placeholder copy or prompt suggestions shipped as real.
- Desktop-only assumptions.
- Accessibility as an afterthought.

---

## 14. Definition of done: review checklist

### Purpose and hierarchy

- [ ] The screen has a clear primary purpose, and the most important content is most prominent.
- [ ] Every visible element has a reason to exist.
- [ ] Related elements are grouped and aligned.

### Identity

- [ ] The screen could not be mistaken for a generic AI template (the slop check passes).
- [ ] The signature move from section 15 is present and does not compromise usability.
- [ ] Copy is in the product's voice.

### Visual consistency

- [ ] Tokens and components are reused, with no arbitrary decorative effects.
- [ ] Type, spacing, colour and shape are consistent.
- [ ] Long and short content both look intentional.

### Interaction

- [ ] Controls have clear labels and predictable behaviour.
- [ ] Hover, focus, active, disabled and loading states are handled where relevant.
- [ ] Success and failure give useful feedback, and destructive actions are protected.

### Chat experience

- [ ] The composer is easy to use and never covers content.
- [ ] Long responses and rich content render correctly.
- [ ] Queued, streaming, stopped, error and retry states are understandable.
- [ ] Agent steps and sources are visible and honest (if applicable).
- [ ] Visible actions work as represented, and errors never discard user input.

### Accessibility

- [ ] Keyboard navigation works, and focus is visible and logical.
- [ ] Contrast is sufficient for text and UI.
- [ ] Semantics and labels are correct, and dynamic content is announced appropriately.
- [ ] Reduced motion is respected.

### Responsive behaviour

- [ ] Works at narrow, medium and wide widths with no unintended horizontal overflow.
- [ ] The mobile keyboard does not obscure content, and text scaling does not break the layout.

### Engineering quality

- [ ] Existing architecture is respected, with no duplicate styling or components.
- [ ] Performance is acceptable during streaming.
- [ ] The implementation matches this document.

---

## 15. Project-specific decisions (owner inputs)

### Product identity

- Product name: Cashflow Copilot
- Purpose (one sentence): Let a small Indian trading business manage stock and payments, and see its cash position, by simply asking.
- Primary audience and their context: the shop or distributor owner, on a phone, between tasks or at the counter (intake 2026-12-07).
- How it should feel: calm, trustworthy, warm, familiar (intake).
- How it must *not* feel: `[ASSUMED: flashy, "AI magic", like a trading terminal, or like a bank form]`
- Voice and tone of interface copy: plain Indian English, short, polite and warm ("Namaste"), the owner's words (stock, dues, entry, book), never accounting jargon. `[ASSUMED from the feel answers]`

### Visual direction

- References: the paper khata / bahi-khata and shop receipts (parchi). Anti-references: `[TBD]`
- Chosen direction and where it came from: **A · Khata ledger**, chosen by the owner on 2026-12-07 over "Counter quick-actions" and a combination. It comes from the habit owners already trust (writing entries in a ledger) and from the need to check figures before anything is saved.
- Signature move: **the entry slip.** Every write (goods in, sale, payment) appears as a dashed paper slip with ruled rows and right-aligned figures. Nothing is saved until Confirm; then the slip closes with a quiet green "✓ Saved" line, as on the website (2026-12-31; it was a red stamp with the entry number, which now shows only in the Entries log). Cancelled slips strike the values through. No "Saved" without a successful save.
- Creative latitude: one bold move (intake).
- Light, dark or both: both, following the system; each chosen separately, not inverted.
- Palette (2026-12-09, owner-supplied style reference "parchment and clean glass"; contrast measured on the page canvas):

  | Name | Role | Light | Dark |
  |---|---|---|---|
  | Parchment | page canvas | `#faf8f5` | `#1c1b18` |
  | Soft paper | cards, slips, composer bar | `#fdfbfa` | `#23221e` |
  | Rail | left navigation | `#f4f1ec` | `#191815` |
  | Ink | text; the one filled button style | `#27251e` (14.5:1) | `#ece9e2` (14.2:1) |
  | Graphite | secondary text, inactive nav | `#6b6964` (5.0:1; the reference's `#72706b` darkened for AA) | `#a8a59d` (7.0:1) |
  | Ash | decorative / disabled only, never reading text (3.0:1) | `#92918b` | `#77746c` |
  | Warm mist | hairline dividers and card edges | `#d1d1cd` | `#3d3b35` |
  | Control edge | input borders (WCAG 1.4.11) | `#8f8d86` (3.1:1) | `#77746c` (3.7:1) |
  | Deep teal | active nav fill, selected states, badges, the saved stamp, composer glow, focus ring, chart line | `#016a71` (white on it 6.4:1) | fill `#016a71`, line `#5fb9be` (7.5:1) |
  | Red | errors and low stock only, always with a word | `#b42318` (6.2:1) | `#f07a6a` (6.3:1) |
  | Amber | warnings only, always with a word | `#8a5a00` (5.6:1) | `#e0b45a` (8.9:1) |

  Teal is never used for body text or links; links are ink with an underline. Red and amber are a deliberate exception to the reference's "one accent" rule: they carry status, never decoration.
- Typography: **Mukta** (EK Type, self-hosted via `@fontsource/mukta`, weights 400 and 500 only, per the reference) for everything. Reasons: one humanist family for Latin and Devanagari so Hindi can follow without a second face; warm but plain at chat sizes; has tabular figures for ledger columns (Hind was tried and rejected because its figures are proportional). Fallbacks: system UI, Noto Sans / Noto Sans Devanagari. Scale: 12 micro / 14 UI labels / 16 body / 19 and 22 headings (weight 500), in rem. The reference's own font (pplxSans) is proprietary and has no Devanagari, so Mukta stays as the substitute: it covers Hindi and has tabular figures (Poppins was tried and rejected: proportional figures).
- Icon family: Lucide (owner choice, 2026-12-08), 20 px, 2 px stroke, always next to a text label; → and ✓ glyphs stay.
- Density: comfortable for thumbs (44 px targets), compact ledger rows for figures.
- Shape: 6 px ghost buttons and rows, 12 px inputs, filled buttons and nav items, 16 px cards, slips and notes, pills for chips and badges. Flat: one subtle shadow (`0 1px 2px rgb(0 0 0 / 0.08)`) on suggestion cards only; the drawer and toast use hairlines. Slips keep the dashed border for "not saved yet" and turn solid when saved.
- Motion character: almost none; one 220 ms stamp-in on save (now a teal pill, no tilt), removed under reduced motion.

### Product experience

- Primary use cases: check stock and low items; record goods in, sales and payments; see who owes what; follow-ups and reminder drafts; cash position and forecast from bank statements.
- Capabilities: tool use with visible "Figures from your data" disclosure; forecast chart with table view; copy; reminder drafts (never sent). No streaming, attachments other than CSV statements, or voice yet.
- Autonomy level: acts with consent. The AI can only prepare an entry; saving needs the owner's Confirm.
- Navigation model and history behaviour: routes Today (`/`), Chat (`/chat`), Records (`/records/stock|parties|entries|cash`), Settings (`/settings`); desktop sidebar ≥ 64rem, top bar + navigation drawer below; the low-stock count sits on Records everywhere. One conversation, kept in this browser (last 40 messages); New chat with 10 s undo. Insights joins the navigation in Phase 4.
- Authentication and account states: Supabase chosen (phone OTP + Google); until connected, guest / this-device mode only, auth screens behind `NEXT_PUBLIC_AUTH_ENABLED`.
- Data, privacy and AI-limitation messaging: said once in the sidebar footer (records stay in the browser, sample data is made up, no tax/legal/investment advice); mode shown per answer ("Instant answer · free mode" / "Answered by AI").

### Technical constraints

- Framework: Next.js 16 (App Router, React 19, TypeScript) in `frontend/`.
- Styling approach: one stylesheet, `frontend/app/globals.css`, driven by the token layer at its top. Components use tokens and shared classes, never raw values.
- Component library: none; local components in `frontend/components/` (`AppShell`, `TodayScreen`, `ChatScreen`, `RecordsScreen`, `SettingsScreen`, `SignInScreen`, `Composer`, `EntrySlip`, `EvidencePanel`, `ForecastChart`, `RichText`, `CopyButton`, `ShareButton`, `UndoToast`); shared state in `frontend/lib/workspace.tsx`; all interface strings in `frontend/lib/strings/en.ts`; icons from `lucide-react`.
- Supported browsers and devices: current evergreen browsers (tested in Chromium with touch emulation); phone-first, also desktop. Single column below 48rem; title shortens to "Cashflow" at 24rem (360 px) and below.
- Phone rules (apply to all new UI):
  - Every tap target is at least 44 px on touch screens (`@media (pointer: coarse)`); composer text at least 16 px so iOS doesn't zoom.
  - The app is exactly as tall as the visible area: `interactive-widget=resizes-content` (Android) and `--app-height` from `visualViewport` (iOS), so the composer sits on top of the keyboard.
  - Safe-area insets on all four sides (notch, home bar, landscape).
  - Primary actions in slips fill the row at thumb height; Confirm is the wider button.
  - Scroll: follow new messages only when already near the bottom; long answers (over 60% of the screen) are pinned at their first line; "Jump to latest" appears when scrolled up.
  - No pull-to-refresh or scroll chaining (`overscroll-behavior`), no double-tap delay (`touch-action: manipulation`).
  - Installable: web manifest, home-screen icons (the site's green ₹ coin on near-black, plus a maskable version), theme colour per light/dark, standalone display.
  - Reminder drafts get "Share reminder" (native share sheet, e.g. WhatsApp) where supported; the owner sends, the app never does.
- Accessibility or legal requirements beyond WCAG 2.2 AA: watch India's draft RPwD (Amendment) Rules 2026.

### Decisions log

| Date | Decision | Reason | Alternatives considered | Affected areas |
|---|---|---|---|---|
| 2026-12-07 | Central token layer; all sizes in rem | §6, §12; text scaling | Inline styles | globals.css, all components |
| 2026-12-07 | Multiline composer, Enter sends, Shift+Enter new line, editable while waiting, draft kept per tab | §7.2 | Single-line input | Composer |
| 2026-12-07 | Failed requests keep the question, with Retry | §2.4, §7.3 | Toast-only error | Conversation |
| 2026-12-07 | Undo (10 s) instead of confirm dialogs for New conversation, Reset sample records, Remove statements | §8 | Modal confirms | Sidebar, top bar |
| 2026-12-07 | Copy on every answer ("Copy reminder" on drafts) with announced "Copied" | §7.6 | — | Message footer |
| 2026-12-07 | One polite live region; hidden "You:" / "Cashflow Copilot:" labels | §9 | Announcing every message | Whole page |
| 2026-12-07 | Below 48rem: conversation full screen, records in a drawer (focus managed) | §10 | Stacked sidebar | Layout |
| 2026-12-07 | No streaming yet, so no Stop or Regenerate | §7.6: no unimplemented actions | — | Conversation |
| 2026-12-07 | Intake: owner on phone; calm, trustworthy, warm, familiar; one bold move; no fixed constraints | Owner answers | — | §15 |
| 2026-12-07 | Direction "Khata ledger"; signature = entry slip stamped with the real entry number | Owner choice; derived from the khata habit and confirm-before-save | Counter quick-actions bar; both together | EntrySlip, page |
| 2026-12-07 | New OKLCH palette: paper, ink, ledger rule, teal, red ink, amber (replaces interim teal/neutral) | §5; identity; all pairs pass AA | Keep interim palette | All colour |
| 2026-12-07 | Mukta for Latin + Devanagari, 17 px body, modular scale | Hindi-ready, tabular figures, phone-first | Hind (no tabular figures), system UI | Type |
| 2026-12-07 | Assistant answers without a bubble; user messages as teal-wash notes | §7.1: answers read like a page of the book | Bubbles both sides | Conversation |
| 2026-12-07 | Empty state: "Namaste" + Check / Record lists of real tasks as ruled rows (no pills, not centred) | Slop check; §7.2 | Centred chip cloud | Empty state |
| 2026-12-07 | Low stock in red ink with the word "low" (was amber) | Owner-approved colour logic | Amber | Shop records |
| 2026-12-07 | Composer grows with `field-sizing: content`, JS fallback | Baseline June 2026 | JS only | Composer |
| 2026-12-07 | Saved entries confirmed by the stamp plus live-region announcement, no extra chat message | Avoid repeating the same fact | Separate "Saved as…" message | Conversation |
| 2026-12-07 | Phone pass: keyboard-aware height, 44 px touch targets, thumb-width slip buttons, answer-start scrolling with Jump to latest, low-stock count on the Records button, share sheet for reminders, home-screen install | Owner request "optimise for phone use"; audience is the owner on a phone (§15) | Bottom tab bar; quick-action bar (direction B) | Whole app |
| 2026-12-08 | Grow into a shop workspace: Today, Chat, Records, Insights, Settings (master prompt; Phase 1 audit in docs/phase1-assessment.md) | Owner request | Keep one chat screen | Whole app |
| 2026-12-08 | Sign-in and storage: Supabase (phone OTP + Google, Postgres in Mumbai); guest mode stays until it is connected | Owner choice | Firebase + DB, Clerk + DB, Auth.js | Account, API |
| 2026-12-08 | Home is Today with the composer; typing hands over to Chat | Owner choice | Straight into Chat | Routing |
| 2026-12-08 | One conversation per device; the entry log is the history | Owner choice | Multiple saved chats | Chat |
| 2026-12-08 | AI "Suggestion" insights run only on request; computed insights are free | Owner choice; cost and privacy | Precomputed | Insights |
| 2026-12-08 | Navigation icons: Lucide (lucide-react), always beside a text label, aria-hidden | Owner choice | Text only | Navigation |
| 2026-12-08 | Hindi kept ready: all interface strings move to lib/strings/en.ts | Owner choice | Hindi now | All copy |
| 2026-12-08 | Today figures come from POST /api/overview (tested, read only); no forecast alert unless the owner sets an alert level | Rule: every figure from tested Python; no invented thresholds | Compute in React | Today, API |
| 2026-12-08 | Phase 3 built: shell and routes, Today, Chat with evidence panel, Records, Settings, sign-in behind `NEXT_PUBLIC_AUTH_ENABLED` | Master prompt Phase 3; owner approved the review canvas | — | Whole app |
| 2026-12-08 | Wider Send button on desktop (`--send-min: 9rem`) | Owner's hand edit on the review canvas | — | Composer |
| 2026-12-08 | "Figures from your data" opens the evidence panel (complementary region on desktop, dialog below 64rem) instead of an inline disclosure; read only, never shows Confirm | Prompt §6; trust | Inline disclosure | Chat |
| 2026-12-08 | Records figures come from POST /api/records (ledger functions + the chat's own cash tools); the old browser-side sums in the records panel were removed | Rule: every figure from tested Python | Keep browser sums | Records, Today |
| 2026-12-08 | Typing on Today moves into Chat with the draft (composer morphs with a view transition); "Ask about this" pre-fills, never sends; "Draft reminder" asks for a draft | Prompt §5 | Stay on Today | Today, Chat |
| 2026-12-08 | Theme setting (device / light / dark) via `data-theme`; cash alert level setting feeds the overview | Prompt §8 | — | Settings |
| 2026-12-08 | A duplicate save (409) is shown on the slip as "already saved" with the server's message, not as an error | Honest status | Error bubble | Entry slip |
| 2026-12-08 | CI guard `npm run check:confirm`: the save call exists only in the API client and the workspace's confirm(), triggered only by the slip | Rule 1: confirm before save | — | CI |
| 2026-12-09 | Master Prompt 2 (shop platform) adopted; Stage A audit in docs/stageA-assessment.md | Owner request | — | Whole app |
| 2026-12-09 | Members at launch: owner, staff and accountant roles | Owner choice | Owner only | Accounts, RLS, Settings → Members |
| 2026-12-09 | Who can Confirm: owner and staff; accountant reads and exports only | Owner choice | Owner only (approval queue); everyone | Entry slips, API, RLS |
| 2026-12-09 | The one conversation syncs across the owner's devices once signed in (stored in Postgres; guest stays per device) | Owner choice | Per device | Chat, storage, privacy notice |
| 2026-12-09 | "Bought ₹X of stock" without items: always ask which items | Owner choice; keeps stock true | Amount-only purchase bill | Chat, ledger |
| 2026-12-09 | Loans left out of v1 | Owner choice | Payable to a lender | Ledger |
| 2026-12-09 | Shop types: Kirana / general store, Wholesale / distributor, Hardware, Pharmacy, Clothing, Other; shared default expense categories plus a few per type; owners can add their own | Owner choice | — | Onboarding, expenses |
| 2026-12-09 | Landing page English only at launch (strings stay Hindi-ready) | Owner choice | English + Hindi | Landing |
| 2026-12-09 | First imports: plain spreadsheets (our CSV/XLSX templates + column mapping), no billing-app formats yet | Owner choice | Billing-app exports | Imports |
| 2026-12-09 | Visual restyle to the owner's style reference ("parchment and clean glass"): parchment canvas, ink text, warm hairlines, single deep-teal accent for active and selected states, ink filled buttons, 6/12/16 px radii, pills, weights 400–500, flat with one card shadow, 900 px page width, suggestion cards in a grid | Owner request with a supplied style reference | Keep the Khata ledger palette | All styling |
| 2026-12-09 | Kept from before, on purpose: Mukta (Hindi-ready, tabular figures) instead of the reference's proprietary font; red/amber for status with words; dashed-to-solid entry slips; dark theme (designed in the same spirit, not in the reference); Graphite darkened to pass AA; input borders darker than the hairline | Accessibility, honest status, Hindi decision | Follow the reference literally | Type, status, slips |
| 2026-12-09 | Marketing website is a separate app in `website/` (own Vercel service); the app keeps `/` | Owner choice; `/` is the Today workspace | Route group in frontend/ | Website, Vercel |
| 2026-12-09 | Website positioning: trading khata (stock, dues, payments, cash position), as this app does today | Owner choice; matches what is built | General MSME copy from the brief | Website copy |
| 2026-12-09 | Registration stays closed (honest page, no form that saves) until Supabase is connected | Owner: Supabase not set up yet; brief forbids mock success | Form with simulated success | Website, sign-in |
| 2026-12-09 | Excel uploads listed on the website as Planned, never as available | Owner choice; CSV is the only import built | Omit or list as available | Website copy |
| 2026-12-09 | Website uses a separate visual system: "Forest and lime" style reference (Forest Ink, lime CTA fill, Inter 900 display, pill actions, 10px cards), not the app's Khata ledger palette or Mukta. The app's tokens are unchanged. Divergence is deliberate: this is a second system for the public site. | Owner request (style reference supplied) | Keep the Khata ledger look on the website; share one token file | Website styles, DESIGN.md §12 |
| 2026-12-09 | Website secondary text uses Slate (#6a6c6a), not Pebble (#868685); Pebble is for borders only | Pebble is about 3.5:1 on white and fails WCAG AA for text (DESIGN.md §9) | Pebble for text | Website styles |
| 2026-12-09 | Website font is Inter (no Devanagari); Hindi on the website needs a Devanagari face later | Reference specifies Inter; Mukta was the app's choice | Keep Mukta on the website | Website fonts |
| 2026-12-12 | K10 resolved: two sites. The marketing website (`website/`, own Vercel project) advertises and signs people up; this web app is where signed-up shops keep their book. One Supabase project and one account for both | Owner decision: sell to small businesses; website for sign-ups, app for use | Landing inside the app | Website, app, auth |
| 2026-12-12 | The app's schema builds on the website's 0001 (owners, businesses) instead of a second one; 0002 adds members, the book, statements and synced chat | One account, one database | Separate schemas | Database |
| 2026-12-12 | App sign-in: email one-time code (same as the website); Google appears when `NEXT_PUBLIC_GOOGLE_SIGNIN=true`; phone OTP later | Prompt 2 ship order; no SMS provider yet | Phone first | Sign-in |
| 2026-12-12 | Browsers can only read the book; every write goes through the API (`cashflow_api` role, RLS with the user's claims) and the Confirm slip | Rule 1 and rule 10 together | Let the browser insert under RLS | Database, API |
| 2026-12-12 | API functions run in Mumbai (`bom1`) to sit next to the database | Latency (Stage A K8) | Default region (Washington) | Vercel |
| 2026-12-12 | Website branch `website-phase2` merged into `main`: both sites build from one codebase and one Supabase schema; the website deploys as its own Vercel project (Root Directory `website`); one chat builds both | Owner choice (avoid two chats diverging) | Keep separate branches | Repo, Vercel |
| 2026-12-18 | Direction: a money assistant on top of how shops already work (khata/UPI/billing apps), not a replacement khata. Hinglish understanding and voice are now in scope for the app (landing stays English); WhatsApp reminder share (owner presses send); pilot with 5–10 shops before Stages C–G are built in full | Owner agreed after competitor review (Khatabook, Vyapar, OkCredit) | Full khata replacement; English-only app | Product, chat, roadmap |
| 2026-12-18 | Website redesigned for the pilot (replaces "Forest and lime"): deep lagoon teal + marigold + the app's parchment; Anek Latin (variable width) display + Mukta body; hero is a live demo of the real app in free mode (`/demo-api` → app `/api`, `free_only`); "A day at the counter" scroll story with real answers; sign-up is account only (email code), then the session is handed to the app in the URL fragment and the app asks for the shop name | Owner intake: pilot shops; kirana + wholesale; live demo, bold motion, sleek premium fintech; English with Hinglish touches; minimal onboarding; fresh design linked to the app | Keep Forest and lime; full onboarding on the website | Website, app sign-in |
| 2026-12-31 | **The website's craft in the app, same fonts and colours.** One easing `cubic-bezier(.2,.7,.1,1)`; two button heights (44 in forms and slips, 40 inside content, 48 beside a field; 44+ on touch); icons 16 in buttons and 20 on their own; example lines as 8px cards with a 3px edge in their job's colour; green-edged pills for short choices; a drawn plus for things that open; the ₹ coin beside the name and as the home-screen icon; paise quiet, rupees strong | Owner: "instill the design language used in the site in the app too", fonts and colours unchanged | A second typeface for figures; chalk, tilt or lift in the app; braces everywhere | All app screens |
| 2026-12-31 | **Every answer has a next step that only drafts or fills the box:** reminder buttons after dues answers, "Add Ramesh" when a name isn't known and then "Now write: …", cards near the question's own words when it isn't understood ("I didn't get that") | Round 2 task review: these were the places owners got stuck | Doing the step without a tap | Chat |
| 2026-12-31 | **A slip says what it will not do and offers a way back:** a credit sale with no amount warns that nothing is added to what they owe ("Add the price"); an open slip has "Change it"; the last saved slip has "Wrong? Cancel this entry"; a correction's buttons are "Cancel the entry" and "Keep the entry", because "Cancel" could mean either | Same review; nothing new can save: each only fills the box or prepares a slip that still needs Confirm | Editing a saved entry; a third full button on the slip | Slip |
| 2026-12-31 | Entries log: one line per entry (what, who, when), grouped by day, details and "Cancel this entry" behind the row; search from 11 entries. Statements and cash: results first, "Where the money went", upload below. Low stock first, with its usual supplier. A forecast from a statement over 7 days old says so | Same review | Paging | Records, Today |
| 2026-12-31 | No single-key shortcuts ("/" was tried and removed) | WCAG 2.1.4: speech input can trigger them | A setting to turn it off | Chat, Today |

---

## 16. Reference principles

Use these with judgment. They are not templates to copy.

1. Nielsen Norman Group: 10 Usability Heuristics. https://www.nngroup.com/articles/ten-usability-heuristics/
2. Apple Human Interface Guidelines. https://developer.apple.com/design/human-interface-guidelines/
3. Material Design 3. https://m3.material.io/
4. W3C WCAG 2.2. https://www.w3.org/TR/WCAG22/ and WCAG 3 status: https://www.w3.org/WAI/WCAG3
5. web.dev Baseline (which platform features are safe to use). https://web.dev/baseline
6. Smashing Magazine on AI interface patterns and agentic transparency. https://www.smashingmagazine.com/
7. Sources in section 0 (scan of 2026-12-07).

---

**Design for the person using the product, not for the screenshot.** Be understandable before impressive, consistent before clever, useful before decorative, and specific before generic. When in doubt, reduce complexity, preserve user control, choose the clearest accessible solution, and make it unmistakably this product.

