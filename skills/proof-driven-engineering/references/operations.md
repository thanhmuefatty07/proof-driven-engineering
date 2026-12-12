# Inspect or change a running system

Use for local devices, network or power settings, services, deployment configuration and
incident work. Keep inspection, modification and verification distinct.

1. Identify the specific host, component, environment, version, ownership and operating
   conditions. Check effective configuration, policy overrides and actual capabilities.
   Separate a requested outcome from a theory about which toggle achieves it.
2. Establish a representative baseline under the user's conditions. For connectivity, separate
   link state, local gateway behavior, DNS, remote path and load. For power, separate the
   selected plan, supply state, battery flow, thermal limits and observed workload. A setting
   name or nominal link speed alone cannot demonstrate a hardware or end-to-end result.
3. Define what must stay usable, protected or connected. Record prior values and a tested
   recovery path before changing settings. Check whether a change could terminate the control
   channel, stop unsaved work, transmit data, alter billing, require restart or affect others.
   Resolve missing authorization for those effects. Do not disable protective controls for speed.
4. Prefer a small reversible change at the verified owner. Change one separable factor at a
   time when attribution matters. Use supported interfaces and confirm the active value after
   refresh. If the setting is unsupported or policy-controlled, keep it unchanged and explain.
5. Verify the intended user journey under equivalent conditions. Include error rate, resource
   pressure, disconnects and relevant competing objectives. If the change breaches a hard limit,
   restore the owned delta when safe and authorized, then confirm recovery. Avoid speculative
   changes when the baseline already satisfies the request.
6. Report original value, applied change, effective readback, observed impact, reversibility and
   any persistence or hardware behavior still unknown. Distinguish saved, running and stable
   after restart. Do not restart a device just to strengthen an unrequested claim.
