# Technical Requirements Document: Fast JEPA Computer Use Agent (CUA)

**Status:** Draft  
**Target Path:** `~/Github/backofficemac/docs/specs/fast-jepa-cua.md`  
**Summary:** In-house, two-tier Computer Use Agent (CUA) combining a Tinker-tuned `Qwen2.5-VL-7B` macro-planner with a host-side, sub-50ms `LeJEPA + GUI-JEPA` candidate-scoring policy operating over `MacEnv` and `OpenEnv MCP`.

---

## 1. System Architecture & Component Interactions

The architecture strictly decouples **high-level semantic planning** (remote VLM) from **low-level visual grounding and step execution** (host-side JEPA policy), isolating the untrusted guest OS (`MacEnv`) behind a framebuffer + `OpenEnv MCP` boundary.

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                           HOST CONTROL PLANE                                 │
│                                                                              │
│  ┌──────────────────────┐         Sub-goal Chunk (3–5 steps + payloads)      │
│  │  1. VLM Planner      │────────────────────────────────────────────────┐   │
│  │  (Qwen2.5-VL-7B vLLM)│◄──────────── Escalation (Stall / Low Conf) ──┐ │   │
│  └──────────────────────┘                                              │ │   │
│                                                                        │ ▼   │
│  ┌──────────────────────┐   z_t    ┌──────────────────────┐   top_k  ┌─────┐ │
│  │  2. LeJEPA Encoder   │─────────►│  3. GUI-JEPA Policy  │─────────►│ 4.  │ │
│  │  (SigLIP-B, ~86M)    │          │  (ROI Pred, ~40M)    │          │Gate │ │
│  └──────────▲───────────┘          └──────────▲───────────┘          └──┬──┘ │
│             │ Frame (RGB)                     │ Candidates (<=64)       │ OK │
│             │                      ┌──────────┴───────────┐             ▼    │
│             │                      │ 5. Candidate Gen     │       ┌────────┐ │
│             │                      │ (AXTree + Globals)   │       │6. MCP  │ │
│             │                      └──────────▲───────────┘       │Adapter │ │
│             │                                 │ AXTree JSON       └───┬────┘ │
└─────────────┼─────────────────────────────────┼───────────────────────┼──────┘
              │ ScreenCaptureKit / VNC          │ Read-only Hook        │ OpenEnv MCP
┌─────────────┴─────────────────────────────────┴───────────────────────▼──────┐
│                         GUEST SANDBOX (MacEnv)                               │
│   API: reset() | step(tool_call) | submit() | terminate()                    │
│   Runtime: Linux-macOS (Pre-train) OR Real macOS VM w/ Numbers (Adapt/Eval)  │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Runtime Execution Flow

1. **Init:** Harness calls `MacEnv.reset(task_id)` and captures `(frame_0, ax_tree_0)`.
2. **Plan:** `VLM Planner` receives `(task_goal, frame_0)` and returns a 3–5 step `SubGoalChunk`.
3. **Encode:** `LeJEPA Encoder` encodes `frame_t` once on-device into spatial patch latents $z_t$.
4. **Generate Candidates:** `Candidate Generator` merges `ax_tree_t`, fixed global actions, and the current sub-goal's text/hotkey payload into a bounded batch ($N \le 64$).
5. **Score:** `GUI-JEPA Policy` ROI-pools $z_t$ per candidate box and scores all $N$ candidates in one batched forward pass (<50ms).
6. **Gate & Execute:** `Escalation Gate` checks top-1 confidence $p_{\max} \ge \tau_{\text{conf}}$. If valid, `MCP Adapter` maps the winning candidate to one of the 17 Anthropic Computer Use tools and calls `MacEnv.step(tool_call)`.
7. **Verify:** Host captures `frame_{t+1}`, encodes $z_{t+1}$, and checks latent delta $\Delta z = 1 - \cos(z_t, z_{t+1})$. If $\Delta z < \delta_{\text{stall}}$ (no-op) or $p_{\max} < \tau_{\text{conf}}$, the chunk aborts and escalates to `VLM Planner`.
8. **Finish:** On chunk completion and goal satisfaction, harness calls `MacEnv.submit()` followed by `MacEnv.terminate()`.

---

## 2. Component Specifications & Interfaces (APIs)

### 2.1 `MacEnv` (Decoupled Sandbox Environment)

* **Responsibility:** Manages VM/container lifecycle, golden image state (pre-loaded with Numbers, Mail, Calendar, Reminders), and executes `OpenEnv MCP` tool calls.
* **Interface:**

```python
from typing import Protocol

class MacEnv(Protocol):
    def reset(self, task_id: str, instance_seed: int) -> EnvObservation: ...
    def step(self, tool_call: MCPToolCall) -> EnvObservation: ...
    def submit(self, final_answer: str | None = None) -> EvalResult: ...
    def terminate(self) -> None: ...
```

* **`EnvObservation` Payload:**
```json
{
  "frame_rgb": "<raw_bytes>",
  "resolution": [1280, 720],
  "ax_tree": {},
  "step_idx": 0
}
```

### 2.2 `VLM Planner` (Remote Macro-Planner)

* **Model:** `Qwen/Qwen2.5-VL-7B-Instruct` with Tinker-trained LoRA adapter, served via vLLM with prefix caching.
* **Interface:** `POST /v1/plan`

```json
// Request
{
  "task_goal": "Sum column B in Q3_Budget.numbers and bold the total.",
  "frame_b64": "<base64_webp>",
  "history": [
    {"subgoal": "Select cell B11", "status": "ok"}
  ],
  "escalation_reason": null
}
```

```json
// Response
{
  "chunk_id": "chk_04",
  "steps": [
    {
      "subgoal": "Type sum formula into B11",
      "op_hint": "type",
      "payload": "=SUM(B2:B10)",
      "requires_read": false
    },
    {
      "subgoal": "Press Return to commit formula",
      "op_hint": "key",
      "payload": "Return",
      "requires_read": false
    },
    {
      "subgoal": "Verify calculated total",
      "op_hint": "wait",
      "payload": null,
      "requires_read": true
    }
  ],
  "is_terminal": false
}
```

### 2.3 `LeJEPA Visual Encoder` (Host-Side)

* **Model:** `google/siglip-base-patch16-384` vision tower (~86M params), fine-tuned with `LeJEPA` (`SIGReg`) and **frozen** at inference. Served via MLX or ONNX Runtime (FP16).
* **Interface:** `encode(frame_rgb: Tensor[3, 384, 384]) -> (z_patches: Tensor[576, 768], z_global: Tensor[768])`
  * `z_patches`: $24 \times 24$ spatial patch grid.
  * `z_global`: L2-normalized global pool on the unit hypersphere for stall detection.

### 2.4 `Candidate Generator` (Host-Side Rule Engine)

* **Responsibility:** Deterministically builds a bounded batch of $N \le 64$ executable candidates per step.
* **Logic:**
  1. Prune `ax_tree` to visible, enabled interactive roles (`AXButton`, `AXTextField`, `AXMenuItem`, `AXPopUpButton`, `AXCell`). If $> 55$ nodes (e.g., large Numbers sheet), rank by proximity to focused element + lexical match to `subgoal`.
  2. Append fixed global actions (`scroll_up`, `scroll_down`, `key_return`, `key_escape`, `wait`, `escalate_to_vlm`).
  3. Bind `payload` from the current `VLM Planner` step to focusable text/cell candidates as `type_text(payload)` candidates.
  4. Fallback to a lightweight local UI box detector (YOLO/OmniParser) only if `ax_tree` is empty.
* **Output Schema:** `List[Candidate]` where each `Candidate` is:
```json
{
  "id": 12,
  "bbox": [0.41, 0.22, 0.48, 0.26],
  "op": "left_click",
  "role": "AXButton",
  "label": "Format",
  "payload": null
}
```

### 2.5 `GUI-JEPA Policy` (Host-Side Fast Action Scorer)

* **Model:** ~40M-parameter ROI- and action-conditioned residual predictor ($g_\phi$) + lightweight structural/text scoring head (per arXiv:2610.36877).
* **Interface:** `score(z_patches: Tensor[576, 768], subgoal_emb: Tensor[768], candidates: List[Candidate]) -> Tensor[N]`
* **Mechanism:** ROI-pools `z_patches` inside each candidate's `bbox`, concatenates with `op` and `label` embeddings, runs one batched forward pass, and returns softmax probabilities over all $N$ candidates.

### 2.6 `Escalation Gate` & `OpenEnv MCP Adapter`

* **Gate Logic:** Escalates to `VLM Planner` if any of the following hold:
  1. `argmax` selects `escalate_to_vlm`, OR
  2. $\max(\text{probs}) < \tau_{\text{conf}}$, OR
  3. `step.requires_read == True`, OR
  4. Post-step latent delta $1 - \cos(z_{\text{global}, t}, z_{\text{global}, t+1}) < \delta_{\text{stall}}$.
* **MCP Adapter:** Deterministically converts the winning `Candidate` into the exact Anthropic Computer Use `OpenEnv MCP` tool call (`left_click` at bbox center, `type`, `key`, `scroll`, etc.).

---

## 3. Data Requirements, Collection & Preprocessing

### 3.1 Data Volume & Sources

| Dataset Split | Source | Volume | Format | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Good-View Pairs (Linux)** | Headless Docker+Xvfb (LibreOffice, Geary, GNOME Cal, Chrome) | 100k pairs | Parquet (WebP + JSON) | Stage 1 LeJEPA pre-training |
| **Good-View Pairs (macOS)** | 2 local macOS VMs (Numbers, Mail, Calendar, Reminders) | 5k pairs | Parquet (WebP + JSON) | Stage 1 LeJEPA adaptation |
| **Decision Trajectories (Linux)** | OSWorld, Mind2Web + synthetic Docker rollouts | 150k steps | Parquet | Stage 2 GUI-JEPA pre-training |
| **Decision Trajectories (macOS)** | 2 local VMs + passive daily Mac logger (hindsight-relabeled) | 5k steps | Parquet | Stage 2 GUI-JEPA adaptation |
| **Chunked Plans** | Relabeled Linux + macOS trajectories (3–5 step chunks) | 25k chunks | JSONL + WebP | Stage 3 VLM Planner SFT/GRPO |

### 3.2 Collection Rules

* **Good Views:** Capture the exact same logical UI state across independent visual nuisances: **Light vs. Dark mode**, **720p vs. 1080p/Retina scaling**, and paired **Screenshot $\leftrightarrow$ `AXTree`/AT-SPI**. Never use simple crops or JPEG noise as good views.
* **Passive Mac Logger (for macOS adaptation):** Uses `CGEventTap` + `ScreenCaptureKit`. Coalesces consecutive keystrokes into one `type` turn, flushing on `Return`/`Tab`/`Cmd+*`, mouse click, focus change, or 500ms idle. Automatically skips `AXSecureTextField` and blocklisted apps.
* **Hard-Negative Stalls:** Inject 20k jittered clicks (15–30px off-target), disabled-button clicks, and focus-trap `Tab` presses to calibrate $\delta_{\text{stall}}$.

### 3.3 Preprocessing

* **Images:** Aspect-ratio-preserving letterbox resize to `384x384` + SigLIP normalization for LeJEPA; native `1280x720` for `VLM Planner`.
* **Action Canonicalization:** Map OS modifiers to `PRIMARY_MOD` (`Ctrl` on Linux, `Cmd` on macOS) during Linux pre-training; normalize all `bbox` coordinates to $[0, 1]$.

---

## 4. Suggested Training Recipe

### Stage 1: `LeJEPA` Visual Encoder (PyTorch + `HF Accelerate`, 4x A100)

1. **Pre-train (Linux):** Initialize from `google/siglip-base-patch16-384`. Train on 100k Linux good-view pairs using cosine alignment loss + `SIGReg` covariance regularization (~8 hours).
2. **Adapt (macOS):** Freeze early/mid ViT blocks; fine-tune top 2–3 blocks + projection head on 5k macOS good-view pairs (oversampling Numbers at 40%) (~30 min). **Freeze all encoder weights.**

### Stage 2: `GUI-JEPA` Policy (PyTorch, 1x A100)

1. **Skip dynamics pretraining** (per arXiv:2610.36877, random initialization matches dynamics-pretrained predictors for decision scoring).
2. **Pre-train (Linux):** Train the 40M-param ROI predictor + scoring head with cross-entropy loss over the $N \le 64$ candidates on 150k Linux steps (~4 hours).
3. **Adapt (macOS):** Full fine-tune of the 40M predictor on 5k macOS steps + hard negatives (~20 min).
4. **Calibrate Gate:** Sweep $\tau_{\text{conf}}$ and $\delta_{\text{stall}}$ on a 500-step held-out macOS validation set (`clean`, `stall`, `diverge`).

### Stage 3: `VLM Planner` (`Tinker` / `tinker_cookbook`)

1. **LoRA SFT:** Fine-tune `Qwen2.5-VL-7B-Instruct` on 25k chunked trajectories to output strict JSON `SubGoalChunk` schemas.
2. **GRPO Post-Training:** Run online GRPO in containerized Linux `MacEnv` instances with reward:
   $$R = \text{task\_success} - 0.05 \cdot N_{\text{vlm\_calls}} - 0.10 \cdot \text{chunk\_abort\_rate}$$
3. **macOS Light SFT / Offline DPO:** 1–2 epochs on 1.5k macOS chunks (chosen = clean human/VM chunks, rejected = backtracked/`Cmd+Z` chunks).

---

## 5. Evaluation Metrics & Target Scores

All targets are measured on a held-out suite of unseen `MacEnv` task instances (including unseen Numbers spreadsheets):

| Metric | Measurement | Target Score |
| :--- | :--- | :--- |
| **End-to-End Task Success** | % of `MacEnv.submit()` passing rubric | **$\ge 90\%$ of standalone `Qwen2.5-VL-7B` baseline** |
| **JEPA Policy Latency** | Host-side encode + score (64 candidates, p95) | **$< 50\text{ ms}$** |
| **VLM Call Reduction** | Mean VLM calls per episode vs. VLM-only | **$\ge 55\%$ reduction** |
| **Wall-Clock Speedup** | Median episode duration vs. VLM-only | **$\ge 2.5\times$ faster** |
| **Stall / Divergence Catch Rate** | Recall on no-ops & unexpected modals within 1 step | **$\ge 95\%$** (at $\le 10\%$ false-positive rate) |
| **MCP Schema Reliability** | % of episodes with zero invalid tool calls | **$100\%$** |

---

## 6. Sequenced Implementation Plan & Definition of Done (DoD)

| Milestone | Scope & Tasks | Verifiable Delivery Artifact (DoD) |
| :--- | :--- | :--- |
| **M1: Harness & MCP Bridge** (Weeks 1–2) | Build `Candidate Generator`, `MCP Adapter` (17 Anthropic tools), and `MacEnv` read-only `ax_tree` + framebuffer hook. | **Integration Test Suite:** 50 scripted `MacEnv` episodes (including Numbers) execute end-to-end with 100% schema compliance and logged Parquet traces. |
| **M2: Data Factory** (Weeks 3–4) | Deploy Linux Docker+Xvfb good-view crawler, 2-VM macOS Numbers crawler, and passive Mac logger with password filtering. | **Versioned Parquet Dataset:** 100k Linux + 5k macOS good-view pairs and 155k decision steps verified by automated schema/PII audit scripts. |
| **M3: `LeJEPA` & `GUI-JEPA` Training** (Weeks 5–6) | Build 1–4 GPU PyTorch/`Accelerate` training infra; run Stage 1 (LeJEPA) and Stage 2 (GUI-JEPA); export to MLX/ONNX. | **Benchmark Report + Checkpoints:** One-command training script produces exported FP16 weights hitting **<50ms p95** latency and **$\ge 85\%$ top-1 candidate accuracy** on held-out macOS steps. |
| **M4: `VLM Planner` & Gate Calibration** (Weeks 7–8) | Run Tinker LoRA SFT + GRPO for chunked planning; wire `Escalation Gate`; sweep $\tau_{\text{conf}}$ and $\delta_{\text{stall}}$. | **Calibration Curve + Planner Adapter:** Held-out ROC report showing **$\ge 95\%$ stall catch rate** and Tinker checkpoint emitting valid 3–5 step JSON chunks at $\ge 99\%$ parse rate. |
| **M5: End-to-End `MacEnv` Eval & Handoff** (Week 9) | Run full A/B benchmark (Decoupled VLM+JEPA vs. Standalone VLM-only) on unseen Numbers/Mail/Calendar/Reminders tasks. | **Sign-Off Eval Dashboard:** Reproducible one-command eval run proving **$\ge 90\%$ accuracy parity**, **$\ge 55\%$ VLM call reduction**, and **$\ge 2.5\times$ wall-clock speedup**. |