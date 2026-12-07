# Design Constitution --- Chatbot Interface

> **Purpose:** This document defines the baseline design principles, UX
> standards, and implementation expectations for this chatbot interface.
> It is the project's design constitution, not a finished visual theme.
> Extend it as the product's identity, users, and features become
> clearer.

**Status:** Foundation\
**Scope:** All user-facing interface work: layout, components,
interaction, responsive behavior, accessibility, content presentation,
and motion.

------------------------------------------------------------------------

## 1. How to use this document

Treat these principles as persistent project constraints whenever
designing, implementing, refactoring, or reviewing the interface.

### Priority order

When design decisions conflict, resolve them in this order:

1.  **User understanding and task completion**
2.  **Accessibility and inclusion**
3.  **Clarity and information hierarchy**
4.  **Consistency and predictability**
5.  **Performance and responsiveness**
6.  **Visual refinement and personality**

A visually impressive interface is not successful if it makes the
product harder to understand or use.

### Rules for Claude

-   Inspect the existing codebase, framework, component library, and
    established visual patterns before making changes.
-   Extend existing patterns rather than introducing a second design
    system.
-   Do not invent a brand identity, colour palette, typography system,
    or decorative style when the project has not defined one.
-   Do not redesign unrelated parts of the product when implementing a
    focused feature.
-   Prefer reusable, composable components and design tokens over
    one-off styling.
-   Explain meaningful design trade-offs briefly when a decision is not
    obvious.
-   If a requirement is ambiguous, choose the simplest accessible
    solution consistent with the existing product.
-   Do not treat fashionable trends as design principles. Every visual
    effect must serve a purpose.
-   Keep this document and the implementation aligned. When a new
    project-wide rule is agreed, add it here.

------------------------------------------------------------------------

## 2. Core design philosophy

The interface should feel **clear, calm, capable, trustworthy, and
effortless to use**.

### 2.1 Clarity over decoration

Every visible element should help users understand information,
navigate, make a decision, or complete an action.

-   Remove visual elements that do not serve a clear purpose.
-   Avoid decoration that competes with the conversation.
-   Use whitespace to create structure, not to make the interface feel
    empty.
-   Prefer direct labels over clever but ambiguous wording.
-   Make the primary action obvious without making every action visually
    prominent.

### 2.2 Function creates form

Visual decisions must reinforce the product's purpose.

-   Establish the user's primary task before designing a screen.
-   Give the most important content the strongest visual priority.
-   Make secondary tools available without allowing them to dominate.
-   Avoid adding features or controls solely because competing chat
    products have them.

### 2.3 Consistency creates confidence

-   The same component must look and behave consistently throughout the
    product.
-   Use shared tokens for spacing, colour, typography, radius, borders,
    and elevation.
-   Use familiar interaction patterns unless there is a strong reason to
    depart from them.
-   Similar actions should have similar labels, placement, and feedback.

### 2.4 User control and trust

-   Users should understand what the system is doing.
-   Never imply that an action succeeded before it has actually
    succeeded.
-   Make consequential actions reversible where practical.
-   Preserve user input when errors occur.
-   Make privacy, data handling, and AI limitations understandable where
    relevant.

------------------------------------------------------------------------

## 3. Visual hierarchy and composition

A user should understand the structure of a screen at a glance.

### Rules

-   Establish one clear primary focus per screen or major section.
-   Use size, weight, contrast, position, and spacing to express
    hierarchy.
-   Group related information visually; separate unrelated information.
-   Align elements to a consistent grid and shared edges.
-   Use indentation deliberately to communicate nested relationships.
-   Keep reading order natural and predictable.
-   Avoid competing headings, multiple primary buttons, and unnecessary
    visual emphasis.
-   Keep content width appropriate for comfortable reading. Do not
    stretch long text across the entire desktop viewport.
-   Use consistent page margins and container widths across related
    screens.
-   Do not rely on colour alone to communicate status or meaning.

### Layout discipline

-   Prefer a small, repeatable spacing scale over arbitrary values.
-   Use a consistent alignment system.
-   Design for the actual content, including long messages, code,
    tables, citations, and empty states.
-   Let content determine container height; avoid clipping or fixed
    heights that hide important information.
-   Keep important controls visible and reachable.
-   Respect device safe areas and avoid placing controls where they are
    obscured.

### Whitespace

Whitespace is a structural tool.

-   Give related elements enough space to read as a group.
-   Give separate groups enough separation to avoid visual merging.
-   Avoid both cramped interfaces and excessively sparse layouts.
-   Maintain consistent spacing between repeated items.

------------------------------------------------------------------------

## 4. Typography and content readability

Typography is a functional part of the interface, not decoration.

### Rules

-   Use a restrained type scale with clear roles: display, page heading,
    section heading, body, secondary text, label, and metadata.
-   Prefer readable typefaces and dependable system fallbacks.
-   Use font weight to establish hierarchy; do not use many different
    weights without purpose.
-   Keep body text comfortably readable.
-   Use line height that supports scanning and long-form reading.
-   Limit line length for paragraphs and documentation.
-   Avoid using small, low-contrast text for important information.
-   Do not use all caps for long labels or sentences.
-   Avoid excessive italics, underlining, and decorative typography.
-   Support user text scaling without clipping, overlap, or loss of
    functionality.

### Content design

-   Write interface copy in plain, concise language.
-   Use verbs for actions: "Copy", "Retry", "Save", "Edit".
-   Make button labels describe the outcome.
-   Avoid unexplained technical jargon.
-   Keep helper text close to the control it explains.
-   Distinguish user-facing language from internal system terminology.

------------------------------------------------------------------------

## 5. Colour and visual system

No final brand palette is defined by this document. Establish one only
after the product's personality and context are understood.

### Colour principles

-   Define semantic colour tokens rather than scattering raw colour
    values throughout the code.
-   Establish roles for background, surface, elevated surface, primary
    text, secondary text, borders, primary action, focus, success,
    warning, and error.
-   Ensure text and controls have sufficient contrast against their
    backgrounds.
-   Use colour consistently: the same semantic state should use the same
    treatment.
-   Use accent colours sparingly so that important actions remain
    distinctive.
-   Do not use colour as the only signal for errors, status, selection,
    or meaning.
-   Design light and dark themes intentionally if both are supported; do
    not simply invert colours.
-   Check colours in real interface contexts, not only in isolated
    swatches.

### Avoid by default

These are not prohibited, but must be justified by the product's
identity and usability:

-   Generic AI gradients and neon accents.
-   Glassmorphism and excessive blur.
-   Strong shadows on every card.
-   Multiple competing accent colours.
-   Low-contrast grey text.
-   Decorative borders around every element.
-   Colourful backgrounds behind large amounts of body text.

------------------------------------------------------------------------

## 6. Spacing, shape, borders, and elevation

### Spacing

-   Define a base spacing unit and a consistent scale.
-   Use spacing tokens for component padding, gaps, and section
    separation.
-   Prefer consistent rhythm over isolated pixel-level adjustments.
-   Avoid using margins to compensate for poorly structured components.

### Shape

-   Define a limited radius scale for small controls, standard
    components, and larger containers.
-   Use shape to communicate grouping and hierarchy.
-   Avoid rounding every element indiscriminately.
-   Maintain consistent corner treatment for components with the same
    role.

### Borders and shadows

-   Use borders when they clarify boundaries or interaction states.
-   Use elevation sparingly to communicate layering and priority.
-   Do not rely on shadows to separate every component.
-   Keep separators subtle and consistent.
-   Avoid nested cards unless the hierarchy genuinely requires them.

------------------------------------------------------------------------

## 7. Chatbot-specific experience

The conversation is the primary product surface. The interface should
make asking, reading, understanding, and continuing feel natural.

### 7.1 Conversation layout

-   Give messages a clear, consistent reading order.
-   Visually distinguish user messages from assistant responses without
    making either difficult to read.
-   Prioritize readable message width over filling the entire screen.
-   Support long responses, headings, lists, tables, links, code blocks,
    and structured content.
-   Preserve whitespace and formatting in code and structured outputs.
-   Ensure long conversations remain navigable.
-   Avoid excessive bubbles, cards, dividers, or decorative containers
    that fragment a response.
-   Keep message actions discoverable and close to the relevant message.
-   Make timestamps and metadata secondary to the content.

### 7.2 Composer and message input

The message composer is a primary control and deserves careful design.

-   Make it easy to find, focus, and use.
-   Clearly communicate where users type and how to submit.
-   Support multiline input and natural text expansion.
-   Do not let the composer obscure the latest conversation content.
-   Keep send, stop-generation, attachment, and other controls visually
    distinct.
-   Provide clear disabled, hover, focus, loading, and active states.
-   Preserve a draft if submission fails or the user navigates within
    the conversation, where practical.
-   Support keyboard submission conventions and make them discoverable.
-   Ensure the composer remains usable on narrow screens and with an
    on-screen keyboard.

### 7.3 Conversation states

Design all meaningful states, not just the ideal response:

-   New conversation / empty state.
-   Suggested prompts, if useful.
-   User message submitted.
-   Assistant thinking or generating.
-   Streaming response.
-   Response completed.
-   Generation stopped by the user.
-   Network or server failure.
-   Retry state.
-   Empty search or no results.
-   Long response and content overflow.
-   Attachment upload, processing, success, and failure.
-   Disabled or unavailable capability.

System feedback should be timely, calm, and specific. Do not show fake
progress or misleading status.

### 7.4 Streaming and generation

-   Make it apparent when a response is being generated.
-   Keep streaming text readable and stable as it grows.
-   Avoid disruptive layout jumps.
-   Provide a clear way to stop generation when supported.
-   Distinguish an incomplete response from a completed one.
-   Do not animate every token with unnecessary visual effects.
-   Respect reduced-motion preferences.

### 7.5 Assistant response actions

Where relevant, support actions such as copy, regenerate, edit/resubmit,
feedback, and source inspection.

-   Keep actions visually secondary to the response.
-   Use clear icons with accessible labels or tooltips.
-   Give immediate feedback when an action succeeds.
-   Avoid presenting actions that are not actually implemented.
-   Keep source links and citations understandable and usable.
-   Make copied content useful; avoid unexpectedly copying hidden UI
    labels or irrelevant metadata.

### 7.6 Rich response content

The assistant may return more than plain text.

-   Tables must remain readable on small screens; provide a sensible
    overflow or alternative layout.
-   Code blocks need clear boundaries, readable formatting, and a copy
    action where appropriate.
-   Links must be distinguishable from ordinary text.
-   Images and media should scale within the message column.
-   Charts and visualizations need labels and accessible alternatives
    where possible.
-   Structured cards should be used only when they improve comparison or
    comprehension.
-   Do not force every answer into a card or dashboard layout.
-   Preserve semantic heading order and readable document structure.

### 7.7 Conversation navigation

If the product supports conversation history:

-   Make starting a new conversation easy.
-   Make existing conversations easy to identify and revisit.
-   Use meaningful titles or summaries rather than opaque identifiers.
-   Provide clear active, hover, focus, and selected states.
-   Make destructive actions such as delete distinguishable from
    ordinary navigation.
-   Provide confirmation or undo for destructive actions where
    appropriate.
-   Ensure navigation works on both desktop and mobile.

------------------------------------------------------------------------

## 8. Interaction design and feedback

Every interactive element must communicate its affordance and state.

### Required interaction states

For every relevant control, consider:

-   Default
-   Hover (where pointer hover exists)
-   Focus-visible
-   Active / pressed
-   Disabled
-   Loading
-   Success
-   Error

Do not add meaningless states to controls that do not need them.

### Interaction rules

-   Controls should look interactive when they are interactive.
-   Use familiar patterns for buttons, inputs, menus, dialogs, tabs, and
    toggles.
-   Make click/tap targets comfortably usable.
-   Prevent accidental destructive actions.
-   Provide immediate feedback after user actions.
-   Avoid ambiguous icon-only controls; add accessible names and
    tooltips where appropriate.
-   Keep focus visible during keyboard navigation.
-   Avoid unexpected navigation, context changes, or automatic
    submission.
-   Use confirmation for high-impact or irreversible actions.
-   Make errors actionable: explain what happened and what the user can
    do next.

### Micro-interactions

Motion should explain a state change, provide continuity, or confirm an
action.

-   Keep transitions subtle, short, and purposeful.
-   Avoid animation that delays task completion.
-   Avoid continuous decorative motion.
-   Respect `prefers-reduced-motion`.
-   Do not use motion as the only way to communicate a change.
-   Keep interaction timing consistent across similar components.

------------------------------------------------------------------------

## 9. Accessibility and inclusive design

Accessibility is a baseline requirement, not a later enhancement.

Use **WCAG 2.2 Level AA** as the target baseline unless the project
specifies a stricter requirement.

### Requirements

-   All functionality must be available using a keyboard.
-   Use semantic HTML and native controls where possible.
-   Provide visible keyboard focus indicators.
-   Maintain sufficient text and non-text contrast.
-   Provide accessible names for controls and meaningful alternative
    text for informative images.
-   Associate form fields with labels and useful error messages.
-   Do not communicate information through colour alone.
-   Ensure focus is managed correctly in dialogs, menus, and dynamic
    interfaces.
-   Do not trap keyboard users.
-   Support zoom and text resizing without loss of content or
    functionality.
-   Respect reduced-motion preferences.
-   Ensure touch targets are practical; use WCAG 2.2 target-size
    guidance as a minimum, and aim larger where feasible.
-   Announce important dynamic status changes to assistive technologies
    without making the conversation unbearably verbose.
-   Use logical heading levels and landmarks.
-   Test with keyboard-only navigation and at least one screen-reader
    workflow.

### Accessibility is not

-   A colour contrast check alone.
-   Adding ARIA to compensate for avoidable semantic mistakes.
-   A final QA task after the interface is complete.

Prefer correct semantic structure first; use ARIA only when native
semantics are insufficient.

------------------------------------------------------------------------

## 10. Responsive design

The interface must adapt to available space rather than merely shrink.

### Desktop

-   Use available space thoughtfully.
-   Keep long-form conversation content at a readable maximum width.
-   Use sidebars and secondary panels only when they add meaningful
    utility.
-   Avoid excessive empty space around the primary conversation.

### Tablet

-   Re-evaluate layout density and navigation.
-   Ensure controls remain comfortably reachable.
-   Allow multi-column layouts to collapse when content becomes
    constrained.

### Mobile

-   Prioritize the conversation and composer.
-   Use a single-column layout for the main conversation.
-   Keep primary actions reachable and appropriately sized.
-   Prevent horizontal overflow.
-   Respect safe areas and the on-screen keyboard.
-   Avoid hover-only functionality.
-   Ensure menus and dialogs fit within the viewport.
-   Keep text, code, tables, and media usable at narrow widths.

### General rule

Use content-driven breakpoints where possible. Test real content at
narrow, medium, and wide viewport sizes rather than relying only on
device labels.

------------------------------------------------------------------------

## 11. Performance and perceived speed

A polished interface should also feel fast.

-   Avoid unnecessary re-renders and expensive visual effects.
-   Prefer lightweight transitions.
-   Reserve space for media when possible to reduce layout shifts.
-   Lazy-load non-critical content where appropriate.
-   Keep input interactions responsive during generation and loading.
-   Provide useful loading feedback when an operation takes time.
-   Avoid blocking the entire interface for an operation that can happen
    locally or independently.
-   Handle slow networks and failed requests gracefully.

------------------------------------------------------------------------

## 12. Design-system and component architecture

The interface should become more consistent as it grows.

### Tokens

Create or maintain a central token layer for:

-   Colour and semantic colour roles.
-   Typography and type scale.
-   Spacing.
-   Border radius.
-   Borders.
-   Shadows / elevation.
-   Motion duration and easing.
-   Layering / z-index.
-   Breakpoints or layout constraints.

Avoid hardcoding repeated values in unrelated components.

### Components

-   Build reusable components around meaningful interface patterns.
-   Keep components focused and composable.
-   Separate content, behavior, and visual styling where appropriate for
    the framework.
-   Define component variants explicitly rather than adding arbitrary
    style overrides.
-   Make state behavior predictable.
-   Avoid premature abstraction: reuse patterns that are genuinely
    repeated.
-   Do not create duplicate components that differ only slightly without
    a reason.
-   Document non-obvious component behavior and variants.

### Change discipline

Before introducing a new component or token:

1.  Check whether an existing one already serves the purpose.
2.  Check whether the new pattern is genuinely reusable.
3.  Check how it behaves across screen sizes and states.
4.  Check accessibility and semantic behavior.
5.  Update this document if the change establishes a new global
    convention.

------------------------------------------------------------------------

## 13. Anti-patterns to avoid

Do not introduce these without a clear, defensible reason:

-   Generic AI-product styling with no relationship to the product's
    identity.
-   Visual noise, excessive gradients, glow, blur, or shadows.
-   Too many competing font sizes, colours, radii, or spacing values.
-   Tiny low-contrast labels and controls.
-   Inconsistent icon styles or mixed icon libraries.
-   Buttons that look different but perform the same action.
-   Clickable elements with no hover, focus, or pressed feedback.
-   Hover-only menus or actions.
-   Layouts that break when a response is long.
-   Fixed-height message areas that clip content.
-   Unnecessary modals and confirmation dialogs.
-   Fake loading indicators or false success messages.
-   Decorative animation that distracts from reading.
-   Repeated cards nested inside other cards.
-   Placeholder content shipped as if it were real.
-   Desktop-only assumptions in responsive components.
-   Accessibility added as an afterthought.

------------------------------------------------------------------------

## 14. Definition of done --- design review checklist

Before considering a UI feature complete, verify the relevant items:

### Purpose and hierarchy

-   [ ] The screen has a clear primary purpose.
-   [ ] The most important content is visually prominent.
-   [ ] Every visible element has a reason to exist.
-   [ ] Related elements are grouped and aligned consistently.

### Visual consistency

-   [ ] Existing design tokens and components are reused.
-   [ ] Typography, spacing, colour, and shape are consistent.
-   [ ] No arbitrary decorative effects have been introduced.
-   [ ] Long and short content both look intentional.

### Interaction

-   [ ] All controls have clear labels and predictable behavior.
-   [ ] Hover, focus, active, disabled, and loading states are handled
    where relevant.
-   [ ] Success and failure provide useful feedback.
-   [ ] Destructive actions are protected appropriately.

### Chat experience

-   [ ] The composer is easy to use.
-   [ ] Long responses and rich content render correctly.
-   [ ] Streaming and stopped-generation states are understandable.
-   [ ] Copy, retry, and other visible actions work as represented.
-   [ ] Errors do not silently discard user input.

### Accessibility

-   [ ] Keyboard navigation works.
-   [ ] Focus is visible and logical.
-   [ ] Contrast is sufficient.
-   [ ] Semantic elements and labels are used correctly.
-   [ ] Dynamic content is exposed appropriately to assistive
    technology.
-   [ ] Reduced motion is respected.

### Responsive behavior

-   [ ] The feature works at narrow, medium, and wide widths.
-   [ ] There is no unintended horizontal overflow.
-   [ ] The mobile composer and keyboard do not obscure content.
-   [ ] Text scaling does not break the layout.

### Engineering quality

-   [ ] Existing architecture and conventions are respected.
-   [ ] No unnecessary duplicate styling or components were added.
-   [ ] Performance remains acceptable.
-   [ ] The implementation matches this document.

------------------------------------------------------------------------

## 15. Project-specific design decisions --- to be filled in later

Do not guess these values. Keep them open until the product direction is
agreed.

### Product identity

-   Product name: `[TBD]`
-   Product purpose: `[TBD]`
-   Primary audience: `[TBD]`
-   Desired emotional qualities: `[TBD]`
-   Brand personality: `[TBD]`

### Visual direction

-   Design references: `[TBD]`
-   Overall aesthetic: `[TBD]`
-   Light / dark / both: both, following the system setting (each theme's
    colours set separately and contrast-checked; not an inversion). Final choice `[TBD]`.
-   Primary and accent colours: `[TBD]`
-   Typography: `[TBD]`
-   Icon family: `[TBD]`
-   Density: `[TBD]`
-   Radius and elevation direction: `[TBD]`

### Product experience

-   Primary use cases: `[TBD]`
-   Chat capabilities: `[TBD]`
-   Navigation model: `[TBD]`
-   Conversation history behavior: `[TBD]`
-   Attachments and rich media: `[TBD]`
-   Authentication and account states: `[TBD]`

### Technical constraints

-   Framework: Next.js (App Router, React, TypeScript) in `frontend/`
-   Styling approach: one global stylesheet, `frontend/app/globals.css`, driven by
    the token layer at its top (colour roles, type scale, 4px spacing scale,
    radius, elevation, motion, z-index, layout widths). Components use tokens and
    the shared classes (`.btn` + `.btn-primary` / `.btn-secondary` / `.btn-quiet` /
    `.btn-link`, `.chip`, `.meta`, `.secondary`, `.status-*`), never raw values.
-   Component library: none; small local components in `frontend/components/`
    (`Composer`, `CopyButton`, `UndoToast`, `ShopPanel`, `ToolCalls`, `RichText`,
    `ForecastChart`)
-   Supported browsers: `[TBD]` (tested in Chromium; current evergreen browsers assumed)
-   Supported devices: desktop and phone widths; single-column layout below 48rem

### Decisions log

Record important design decisions here so future work remains
consistent.

  Date         Decision                                                   Reason                                                     Affected areas
  ------------ ---------------------------------------------------------- ---------------------------------------------------------- -----------------------------
  2026-12-07   Keep the existing teal/neutral palette as interim tokens;  §1 and §5: don't invent a brand; fix only failing contrast   All colour use
               adjust only failing pairs (light secondary text #626b68;
               dark on-primary #0b2a20; control borders #848d89 / #66706c)
  2026-12-07   Add a central token layer; all values in rem               §6, §12; §4 text scaling                                    globals.css, all components
  2026-12-07   Multiline composer, Enter sends, Shift+Enter new line,     §7.2                                                       Composer
               stays editable while an answer is pending; draft kept
               for the tab session
  2026-12-07   Failed requests keep the question in the thread with a     §2.4, §7.3, §8: actionable errors, no lost input           Conversation
               Retry action
  2026-12-07   Undo (10 s) instead of confirm dialogs for New             §8, §13: protect destructive actions without extra modals   Sidebar, top bar
               conversation, Reset sample records, Remove statements
  2026-12-07   Copy action on every answer ("Copy reminder" on reminder   §7.5                                                       Message footer
               drafts), with visible and announced "Copied"
  2026-12-07   One polite live region announces answers, saves and        §9: announce status without verbosity                      Whole page
               errors; messages carry hidden "You:" / "Cashflow Copilot:"
               labels
  2026-12-07   Below 48rem the conversation gets the full screen; records §10 mobile: conversation and composer first              Layout
               open in a panel from the top bar (focus moves in, Escape
               closes, focus returns)
  2026-12-07   Sentence-case section headings (no all-caps labels)        §4                                                         Sidebar
  2026-12-07   No streaming yet, so no Stop control; no Regenerate        §7.5: don't show unimplemented actions                      Conversation

------------------------------------------------------------------------

## 16. Reference principles and sources

These references inform the principles in this document. They are not
templates to copy wholesale; apply them with judgment to the product's
context.

1.  **Nielsen Norman Group --- 10 Usability Heuristics for User
    Interface Design**\
    https://www.nngroup.com/articles/ten-usability-heuristics/\
    Foundational guidance on system status, real-world language, user
    control, consistency, error prevention, recognition, efficiency,
    minimalism, recovery, and help.

2.  **Apple Human Interface Guidelines --- Design Principles**\
    https://developer.apple.com/design/human-interface-guidelines/design-principles\
    Guidance on purpose, agency, flexibility, simplicity, craft,
    delight, familiarity, and responsibility.

3.  **Apple Human Interface Guidelines --- Foundations**\
    https://developer.apple.com/design/human-interface-guidelines/foundations\
    Guidance covering accessibility, colour, layout, motion, typography,
    writing, and related foundations.

4.  **Apple Human Interface Guidelines --- Layout**\
    https://developer.apple.com/design/human-interface-guidelines/layout\
    Guidance on visual hierarchy, alignment, grouping, adaptability, and
    responsive layout.

5.  **Material Design 3**\
    https://m3.material.io/\
    A systematic reference for design foundations, components,
    interaction patterns, accessibility, and adaptive layouts.

6.  **W3C --- Web Content Accessibility Guidelines (WCAG) 2.2**\
    https://www.w3.org/TR/WCAG22/\
    Accessibility success criteria for perceivable, operable,
    understandable, and robust interfaces.

------------------------------------------------------------------------

## Final instruction

**Design for the person using the product, not for the screenshot.**

The interface should be understandable before it is impressive,
consistent before it is clever, and useful before it is decorative. When
in doubt, reduce complexity, preserve user control, and choose the
clearest accessible solution.
