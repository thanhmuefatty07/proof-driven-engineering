# Interface Verification, Responsive Layout & WCAG Accessibility

Use this reference alongside `pde-ui` when building, fixing, or auditing web, desktop, or mobile user interfaces. Never equate a clean compilation or mocked unit test with a verified rendered user experience.

## 1. Establish the Interface Baseline

Before changing markup, styles, or state logic, record the concrete context:
- **Supported platform & engine:** Target browsers/renderers (Chromium, WebKit/Safari, Firefox, Electron, native views), minimum viewport widths, pointer vs. touch inputs, and supported OS themes (light/dark, high contrast, reduced motion).
- **Authoritative design system & test runner:** Inspect existing UI components, CSS tokens, layout utilities, z-index scales, Storybook stories, and E2E/component test harnesses (Playwright, Cypress, Testing Library) before introducing custom primitives.
- **Scenario parameters:** Viewport dimensions, locale (including verbose translations or RTL where supported), authenticated role/permissions, and realistic data shapes (empty, typical, long strings, dense tables).
- **Safe verification boundary:** Use local previews, fixtures, or isolated staging mocks; never trigger destructive live user mutations (charges, deletions, external notifications) during UI checks.

## 2. Real User-Journey & Owning Boundary Verification

Trace each critical user journey end-to-end rather than asserting isolated component props:
1. **Entry & hydration:** Direct URL navigation, initial loading skeleton/spinner, and hydration without layout shift (CLS) or unhandled console errors/hydration mismatches.
2. **Real control interaction:** Drive the actual rendered controls (click, fill, select, keyboard keys) in the target renderer against the built bundle or live local preview so runtime CSS, asset paths, portals, and routing are truly exercised.
3. **Persistence at the owning boundary:** When a control writes data (form submit, filter preference, settings toggle, checkout update), verify the outbound request payload and the persisted state across a full page reload — not merely optimistic client state.
4. **Recovery:** Confirm the UI recovers cleanly from validation errors, network failures, session expiration, and user cancellation.

## 3. High-Risk Interactive & Async Edge Cases

Choose targeted checks matched to the actual UI surface rather than an unfocused test matrix:

| UI Pattern | Mandatory Edge Cases to Probe | Common Failure Modes |
| --- | --- | --- |
| **Async Forms & Drawers** | Pending state, rapid double-click / double-Enter submit, validation error, HTTP 4xx/5xx failure, retry after failure | Duplicate mutations; permanently stuck disabled button; form/quantity reset when switching dropdown or currency; lost user input on error |
| **Navigation & Routing** | Direct deep-link URL, browser Back/Forward, hard refresh, unsaved-change guard | Broken deep links; stale query params; lost drawer/tab state; broken scroll position |
| **Modals, Menus & Popovers** | Trigger open, scroll body behind overlay, outside click, `Escape` key, close button | Menu clipped by `overflow: hidden` parent or hidden under sticky header; scroll lock stuck after unmount; `Escape` ignored |
| **Lists, Tables & Filters** | Empty state, 1 item, long unbroken strings/URLs, rapid filter/sort changes, slow out-of-order responses | Stale earlier response overwriting newer filter result (missing `AbortController`/sequence guard); horizontal table blowout; overlapping pagination |
| **Multi-Step & Live Totals** | Dependent field updates (currency, quantity, promo code), slow recalculation, partial errors | Stale total shown during pending calc; silent input clobber; unannounced live price changes for screen readers |

## 4. Responsive Layout, Overflow & Stacking Checks

Exercise at least one standard desktop viewport (e.g., `1280x800` or `1440x900`) and one constrained mobile viewport (e.g., `360x800` or `375x812`), plus 200% browser zoom where text scaling matters:
- **Horizontal overflow:** Verify `document.documentElement.scrollWidth <= document.documentElement.clientWidth` (no unintended page-level sideways scroll) and check narrow tables/code blocks use deliberate contained scrolling (`overflow-x: auto`) with visible cues.
- **Clipping & occlusion:** Confirm fixed/sticky headers, footers, cookie/security banners, and floating action buttons do not cover interactive inputs, primary CTA buttons, or open dropdown menus.
- **Stacking contexts & portals:** Check `z-index` layering when modals, tooltips, or select popovers open inside scrolled containers or transformed parents (`transform`, `isolation`, `overflow: hidden`).
- **Text wrapping & truncation:** Test long localized labels, email addresses, SKUs, and numeric totals so buttons do not wrap awkwardly out of containers or silently truncate critical data without accessible full text.

## 5. WCAG 2.1 / 2.2 Accessibility Invariants

Treat accessibility as a hard correctness invariant — never trade it away for visual shortcuts:
- **Keyboard operability (WCAG 2.1.1 / 2.1.2):** Every interactive control must be reachable via `Tab` / `Shift+Tab`, activatable via `Enter`/`Space`, and dismissible via `Escape` (menus, popovers, dialogs) with zero unintentional keyboard traps.
- **Focus management & visibility (WCAG 2.4.3 / 2.4.7):**
  - Maintain logical DOM-aligned focus order matching visual layout.
  - Keep clear visible focus indicators (`:focus-visible`, never bare `outline: none` without a replacement).
  - Trap focus inside active modal dialogs and **restore focus to the exact trigger element** when a modal/drawer closes.
- **Semantics, Names & Live Regions (WCAG 4.1.2 / 4.1.3):**
  - Prefer native controls (`<button>`, `<a href>`, `<input>`, `<select>`, `<dialog>`) over clickable `<div>`/`<span>` elements.
  - Give every input, icon button, and dialog a clear programmatic accessible name (`<label>`, `aria-label`, `aria-labelledby`) and associate validation errors via `aria-describedby` + `aria-invalid="true"`.
  - Announce asynchronous errors, form feedback, and dynamic subtotal/status changes with `role="alert"` or `aria-live="polite"` without jarring focus jumps.
- **Contrast, Targets & Motion (WCAG 1.4.3 / 1.4.11 / 2.5.8 / 2.3.3):**
  - Ensure `>= 4.5:1` contrast for normal text and `>= 3:1` for large text, icons, and interactive borders/focus rings.
  - Ensure interactive targets meet WCAG 2.2 AA minimum size (`>= 24x24` CSS px with spacing; `44x44` px recommended for mobile touch).
  - Honor `@media (prefers-reduced-motion: reduce)` by disabling or replacing non-essential animations and parallax transitions.

## 6. Semantic Assertions, Visual Baselines & Honest Layer Reporting

- **Semantic assertions over brittle selectors:** Query elements by accessible role, label, text, and state (`getByRole`, `getByLabel`, `aria-expanded`, `aria-live` content) so tests simultaneously guard behavior and accessibility semantics.
- **Disciplined visual baselines:** Use screenshots to detect clipping, overlap, alignment, and font/asset glitches. **Visually inspect every screenshot before accepting or updating a baseline** — blind snapshot refreshes preserve regressions as the new "expected" image.
- **Honest Verification-Layer Ladder:** Always state the highest layer actually exercised and mark unexercised layers `NOT VERIFIED`:

| Layer | What It Can Establish | What Remains `NOT VERIFIED` |
| --- | --- | --- |
| **1. Static code / CSS / TypeScript** | Syntax, types, obvious missing ARIA attributes or handler logic | Actual CSS cascade, layout box geometry, overflow, z-index, runtime JS behavior |
| **2. DOM unit tests (`jsdom` / `happy-dom`)** | Component state logic, ARIA attributes, event callbacks, async state machines | Real CSS layout, clipping, stacking, browser focus rings, Safari/mobile quirks |
| **3. Headless real browser (Playwright / Puppeteer)** | Computed layout boxes, `scrollWidth` overflow, computed contrast, real keyboard Tab/Escape focus, network/routing integration, inspected screenshots | Physical touch ergonomics, real iOS Safari viewport/keyboard bars, live screen-reader speech output |
| **4. Target browser / device + assistive tech** | Real cross-engine rendering (WebKit/Gecko/Chromium), touch, VoiceOver/NVDA announcements | Untested OS versions or unexercised user roles |

## Primary References

- [W3C Web Content Accessibility Guidelines (WCAG) 2.2](https://www.w3.org/TR/WCAG22/)
- [W3C WAI-ARIA Authoring Practices Guide (APG)](https://www.w3.org/WAI/ARIA/apg/)
- [MDN: Accessibility & CSS Stacking Contexts](https://developer.mozilla.org/en-US/docs/Web/Accessibility)
- [Playwright: Locators & Accessibility-First Testing](https://playwright.dev/docs/locators)
