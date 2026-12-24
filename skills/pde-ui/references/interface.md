# Interface Verification, Responsive Layout & WCAG Accessibility

## 1. Establish the Interface Baseline
Signals: UI baseline, browser engine, design system, tokens, viewport, RTL, reduced motion
Path signals: src/components/*, *.tsx, *.jsx, *.css, playwright*

Record target engines, min viewports, pointer/touch, themes (light/dark/contrast/reduced-motion), existing design-system components/tokens/harnesses, locale/RTL, role, and data shapes. Use local previews/isolated mocks; never trigger destructive live actions.

## 2. Real User-Journey & Owning Boundary Verification
Signals: user journey, hydration, CLS, real interaction, reload persistence, error recovery
Path signals: e2e/*, *.spec.ts, pages/*, routes/*

Verify end-to-end: (1) direct URL + clean hydration (zero console/hydration errors or CLS), (2) real control interactions on built bundle/preview so CSS/portals/routing execute, (3) outbound request + reload persistence at owning API/store, (4) recovery from validation, network, auth-expiry, and cancel flows.

## 3. High-Risk Interactive & Async Edge Cases
Signals: async form, duplicate submit, modal, scroll lock, AbortController, stale response, pagination
Path signals: components/*, hooks/*, forms/*, modals/*

| UI Pattern | Mandatory Edges | Common Failures |
| --- | --- | --- |
| **Async Forms** | Pending lock, double-submit, 4xx/5xx error, retry | Duplicate writes; stuck disabled btn; lost input |
| **Routing** | Deep link, Back/Forward, hard refresh, unsaved guard | Broken links; stale params; lost tab/scroll |
| **Modals / Menus** | Scroll behind, outside click, `Escape`, close btn | Clipped by `overflow: hidden`/header; stuck scroll lock |
| **Lists / Tables** | Empty, 1 item, long strings, rapid filter, out-of-order replies | Missing `AbortController` letting stale reply win |
| **Live Totals** | Dependent qty/currency/promo updates, slow recalc | Stale total; silent clobber; unannounced live price |

## 4. Responsive Layout, Overflow & Stacking Checks
Signals: responsive, mobile viewport, scrollWidth, overflow, z-index, stacking context, text wrap
Path signals: *.css, *.scss, tailwind*, styles/*

Test desktop (`1280x800`/`1440x900`), mobile (`360x800`/`375x812`), and 200% zoom: `scrollWidth <= clientWidth` (contained `overflow-x: auto` for wide tables/code), zero sticky-header/CTA clipping, intact `z-index`/portals inside `transform`/`overflow: hidden` parents, and `overflow-wrap` without silent truncation.

## 5. WCAG 2.1 / 2.2 Accessibility Invariants
Signals: WCAG, accessibility, keyboard, focus trap, focus restoration, ARIA, contrast, touch target
Path signals: *.tsx, *.jsx, *.html, *.css

- **Keyboard (2.1.1/2.1.2):** `Tab`/`Shift+Tab`, `Enter`/`Space`, `Escape` dismiss, zero keyboard traps.
- **Focus (2.4.3/2.4.7):** Logical DOM order, `:focus-visible` ring (no bare `outline: none`), modal trap + **restore focus to trigger**.
- **Semantics & live regions (4.1.2/4.1.3):** Native `<button>`/`<a>`/`<input>`/`<dialog>` over clickable `<div>`; explicit labels, `aria-describedby` + `aria-invalid="true"`, `role="alert"`/`aria-live="polite"`.
- **Contrast, targets, motion (1.4.3/1.4.11/2.5.8/2.3.3):** `>= 4.5:1` text / `>= 3:1` controls; `>= 24x24` px (`44x44` mobile); honor `prefers-reduced-motion: reduce`.

## 6. Semantic Assertions, Visual Baselines & Honest Layer Reporting
Signals: semantic locators, getByRole, screenshot baseline, verification layer, jsdom, playwright
Path signals: playwright*, cypress*, *.test.tsx

Query by role/label/ARIA (`getByRole`, `getByLabel`) over CSS classes. Visually inspect every changed screenshot before updating baselines. Report highest exercised layer:

| Layer | Establishes | Remains `NOT VERIFIED` |
| --- | --- | --- |
| **1. Static / TS** | Syntax, types, obvious ARIA gaps | CSS cascade, box geometry, overflow, runtime JS |
| **2. DOM (`jsdom`)** | State logic, ARIA attrs, callbacks | Real layout, clipping, focus rings, mobile quirks |
| **3. Headless (Playwright)** | Computed layout, `scrollWidth`, contrast, keyboard, screenshots | Touch ergonomics, mobile Safari bars, speech output |
| **4. Target device + AT** | Cross-engine render, touch, VoiceOver/NVDA | Untested OS versions or user roles |

## Primary References
Signals: references, WCAG 2.2, WAI-ARIA, MDN, Playwright

- [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/) | [WAI-ARIA APG](https://www.w3.org/WAI/ARIA/apg/) | [MDN Accessibility](https://developer.mozilla.org/en-US/docs/Web/Accessibility) | [Playwright Locators](https://playwright.dev/docs/locators)
