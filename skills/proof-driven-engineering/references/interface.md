# Check the actual interface

Trace one intended journey from entry through state changes to persisted result and recovery.
Identify the supported platform, design system, input methods and existing test runner. Load an
available domain-specific design skill only when the task needs its expertise.

- Capture the baseline state, viewport or window size, locale, data shape and user role.
  Exercise real controls with the target renderer. Confirm the resulting value at the owning
  data boundary when the control writes data. Avoid destructive live actions during verification.
- Follow the risk. For an asynchronous form test pending, duplicate submit, failure and retry
  without losing entries. For navigation test direct entry, back/forward and refresh. For a list
  check empty and long content, filtering and stale results. Avoid an unrelated state matrix.
- Check normal and constrained layouts for clipping, overlap and missing controls. Verify
  keyboard reachability, focus movement and restoration, accessible names, error announcement,
  usable contrast and touch targets as relevant. Respect reduced-motion settings.
- Use semantic assertions for behavior and screenshots for appearance. Inspect screenshots
  before accepting a visual baseline. A changed snapshot can capture a regression. Check
  the installed build or live preview when runtime styles, assets or routing matter.
- If the renderer, role, data or device is unavailable, report the tested layer and missing
  observable behavior. A successful build cannot establish the rendered result.
