# Slice 0 operating boundaries

## Assumptions

- The target is a single-user Windows or Linux workstation with a 6 GiB GPU, 32 GiB
  of RAM and an idle, trusted, loopback-only Ollama service. A dedicated daemon
  limits loaded models and parallel requests to one each. Multi-host inference,
  multiple GPUs and shared inference services are outside this test.
- Python 3.11+, Git and a writable checkout suffice for local tests. Setup uses the
  JSON subset of YAML 1.2. Candidate tags, context settings, reserves, batch limit
  and cancellation interval are adjustable within validated bounds.
- Rank reflects preference. The default context windows are 2,048 tokens for
  navigation and ROI and 4,096 for planning. The 512 MiB GPU and 8 GiB RAM reserves
  are provisional. Candidates are screened against reported sizes and a static
  budget. Active memory availability is not reserved.
- Only startup and explicit diagnostics load models. A smoke test can call the
  image path without a UI miss because it uses a generated blank image. Action
  execution and skill replay are in-memory, deterministic and model-free.
- A human reviews critic packets. There is no outbound critic client, remote URL,
  chosen source license, persistent scheduler or provisioned VM in this slice.

## Permissions

| Capability | Boundary |
| --- | --- |
| Checkout and Git | Write source, ignored logs and local Git metadata. Enable hooks for this checkout. No global Git changes. |
| Local diagnostics | Permit loopback HTTP, hardware queries, use of compute and RAM, and loading and unloading the diagnostic's own models. A dedicated temporary service may be started for verification. |
| Pulls and packaging | Check model terms, network access, available disk space and download cost before opting in. Package installation needs a writable environment with build tools. |
| Fixture actions | Preview by default. Applying `ui_nav` or `file_write` requires per-batch grants. A simulated save only toggles fixture state. Privilege requests are always denied. |
| Native desktop | Future adapters need user-session accessibility and appropriate OS or compositor grants for observation, approved region capture, input, overlays and physical input monitoring. No global hooks or elevation are installed. |
| Voice | Future microphone use requires consent and OS permission. Streaming ASR, VAD and endpointing must remain on CPU/RAM, outside the GPU inference path. |
| Remote services | Require endpoint authorization, transport and credentials, a data policy and human review before sending anything. Git pushes need a chosen remote and write access. Server rules need repository administration. |
| Recurring tests | Require an explicit schedule and a trusted fixture branch or a resettable VM with no host profile, real credentials or host input. No background job is created. |

## Action and adapter contracts

The [action schema](../skyfall/action.schema.json) describes a single closed action.
The executor checks each action again, including the fixed operation-to-risk map.
For example, the following batch operates on a fixture named `editor`.

```json
[
  {"op":"activate","risk":"ui_nav","target":"palette","window":"editor","revision":0},
  {"op":"save_fixture","risk":"file_write","target":"document","window":"editor","revision":1}
]
```

1. Require a unique opaque control and an exact window and revision match.
   A protected or unknown password flag blocks even inspection. Prefer a
   Windows UIA or Linux AT-SPI observation, then a verified hotkey or command
   palette. Only a specifically cleared crop of up to 512 × 512 may yield an
   ROI route. A future adapter must check the whole crop and redact neighbors.
2. For non-preview execution, snapshot immutable fixture state before each
   change. A stale invariant, cancellation or exception reverts the batch in
   reverse order. Macros enter the in-memory cache only after successful applied
   execution. Replay requires the original state and rechecks permissions and
   every step. No model call is possible in this path.
3. Wire distinct physical Esc key-down edges to `BargeIn.escape`. Two within
   350 ms latch cancellation. Other physical input calls `physical_input`
   immediately. Filter repeat and self-injected events at the adapter. The
   latch invalidates the remaining batch and future work in the same session.
   Check it before dispatch and after each step. Only a fresh session rearms.
4. The overlay protocol expects a non-activating, click-through surface that can
   be hidden on cancellation or failure. Native window creation, compositor
   negotiation, hooks, OCR, audio, actual keyboard and pointer injection, file
   writers and privileged operations remain unimplemented.
5. A future planner worker may consume a reviewed packet through llama.cpp,
   llama-server or human ChatGPT review. Keep the live cursor path independent.
   Coordinate GPU ownership with the same exclusive lifecycle or use another
   host. Do not accept planner text as an action grant.

## Unresolved risks

- External clients and other checkouts can race the local lock. The Ollama API
  cannot attest to exclusive GPU use, driver allocations, all KV overhead or
  peak memory. A crash may leave a runner alive until its TTL. Check residency
  before retrying. Never evict another client's existing model to free space.
- Tag availability, mutable weights, model terms, CPU placement, RAM pressure,
  GPU spill, backend-specific reporting, long cold loads and timeouts vary.
  A single repeated JSON response can be cached. Measure p50 and p95 cold,
  warm, swap and end-to-end timings and grounding accuracy on matched fixtures
  before making a comparison with Freefall.
- Real focus can move between checks. Password metadata may be wrong or missing,
  neighboring pixels may expose secrets, and application text can be hostile.
  Native adapters must fail closed. Barge-in cannot retract issued OS events.
  Real files, registry changes, network sends and other external effects cannot
  inherit the fixture's rollback guarantee.
- Secure desktops, elevated windows, mixed DPI, Linux compositor restrictions,
  injected-input classification and scheduling delays require native testing.
  UIA, AT-SPI, OCR quality, overlays and Linux behavior are unverified.
- Private logs may contain local tag names. Git ignores and a field allowlist
  reduce accidental exposure but cannot guarantee privacy or prevent forced
  staging. Review timing metadata and diffs before sharing. Set retention
  limits before recurring runs. Branch hooks are bypassable. Sandbox escape,
  VM snapshot correctness and CI trust require separate validation.
