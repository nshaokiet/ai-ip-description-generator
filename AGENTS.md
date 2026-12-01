# AGENTS.md

## Quy tắc phối hợp AI của dự án

> **Role-transition candidate only.** Sections4–12/26 describe the prospective
> allocation. Formal effectiveness requires Section26 acceptance, not branch presence.
> Until then the predecessor at `e01886e6b6702e3da27899483bbaa0fb52b2c676` and actual
> later Human task-specific exceptions govern execution. Human explicitly permits
> Codex to author THIS governance candidate and selects its independent review models.
> No merge or product implementation is authorized by that exception.

### Metadata

| Thuộc tính | Giá trị |
|---|---|
| Document ID | SPEC-003 |
| Document title | AGENTS.md — Quy tắc phối hợp AI của dự án |
| Version | 0.7.0 |
| Status | Role-transition candidate; NOT_ACTIVATED pending independent reviews, CI and Human-approved merge/postmerge |
| Owner | Human / Product Owner |
| Author | ChatGPT/Codex |
| Reviewer | Human / Product Owner |
| Created date | 18/09/2026 |
| Last updated | 01/12/2026 — GOV-ROLE-REVERSAL-001 candidate |
| Related task ID | SPEC-003 |
| Source of Truth | GitHub — `AGENTS.md` |
| Confidentiality level | Internal |

### Lịch sử phiên bản

| Phiên bản cũ | Phiên bản mới | Ngày | Người thực hiện | Thay đổi | Lý do | Finding/Decision liên quan | Breaking change |
|---|---|---|---|---|---|---|---|
| Chưa có | 0.1.0 | 18/09/2026 | ChatGPT/Codex | Tạo quy tắc phối hợp AI ban đầu | Khởi tạo Phase 1 | SPEC-003 | No |
| 0.1.0 | 0.1.1 | 18/09/2026 | ChatGPT/Codex | Ghi nhận repository GitHub Private đã được xác minh | Đồng bộ trạng thái thực tế trước khi publish | Yêu cầu Human đưa artefact lên GitHub | No |
| 0.1.1 | 0.2.0 | 20/09/2026 | ChatGPT/Codex | Ghi nhận SPEC-003 là approved baseline sau independent review và Human decisions | Khóa quy tắc phối hợp trước APP-001 | SPEC-003, REV-002, DEC-001/002/003 | No |
| 0.2.0 | 0.3.0 | 26/09/2026 | ChatGPT | Tách rõ Human, ChatGPT, Codex, Antigravity Reviewer Agent và Project Orchestrator MCP; loại NotebookLM khỏi operating model | Đồng bộ workflow thực tế sau khi MCP được tích hợp vào VS Code/Codex và Antigravity | Human decision 26/09/2026 | No |
| 0.3.0 | 0.3.1 | 28/09/2026 | Codex | Sửa riêng factual project-status sentence sau các implementation merges; không đổi vai trò hoặc quyền hạn | P0-008 current-state reconciliation | P0-007 closeout `8142692c6e92670b4b09996d733f93c409e93e49` | No |
| 0.3.1 | 0.4.0 | 29/09/2026 | Codex | Đề xuất standing delegation cho Codex, Antigravity read-only review và merge gate có evidence; đối chiếu lại trạng thái P1-001 trên main mới | Human yêu cầu giảm xác nhận lặp trong task; chuyển đề xuất PR #34 sang baseline hiện hành | Human instruction 29/09/2026; main `88f38851a7c61966eb409172979c62a08fa9e646`; pending independent review/PR merge | Yes — governance workflow |
| 0.4.0 | 0.4.1 | 29/09/2026 | ChatGPT | Bắt buộc đồng bộ bảng Project status trong README khi task đổi trạng thái, đặc biệt tại closeout/merge | Human yêu cầu README luôn phản ánh tiến độ task hiện hành | Human instruction 29/09/2026; PR #38 | No |
| 0.4.1 | 0.5.0 | 07/10/2026 | Codex | Conditional V2 selection, four roles, manual/external verification and rollback; retain V1 | Human GOV-AGENT-001-E E-01–E-06; spec v0.2.1; exact base `5d8d4b555b1c11407db4671b9c2af88f4baad8bb` | Independent governance review pending | Yes — workflow governance; pre-1.0 minor follows 0.4.0 convention; no product/API change |
| 0.5.0 | 0.6.0 | 08/10/2026 | Codex | Prospective conditional project adoption; G-01–G-09; retain V1, manual gates and operational limits | HUMAN-GOV-AGENT-001-G-ADOPT-V2-CONDITIONAL-2026-10-08; frozen G spec 0.1.0 | Dual independent fixed-SHA review pending; effective after accepted G merge/postmerge verification | Yes — prospective governance; no product/API change; preserve history and separately reviewed rollback |
| 0.6.0 | 0.6.1 | 08/10/2026 | Codex | Reconcile frozen G spec v0.1.1 and preserved v0.1.0 supersession | Human SEC-001/SEC-002 remediation approval | Supported freeze spec3/provenance8; dual review pending | No — factual references only |
| 0.6.1 | 0.6.2 | 15/10/2026 | ChatGPT/Codex | Record prospective Gemini 3.8 Flash High / Antigravity STRICT READ-ONLY reviewer default for authorized V1 tasks; preserve independent review gates and historical records | Human standing choice effective 14/10/2026 | [GOV-REVIEWER-001 #113](https://github.com/nshaokiet/ai-ip-description-generator/issues/113); [Human decision](https://github.com/nshaokiet/ai-ip-description-generator/pull/112#issuecomment-6164405254) | No — reviewer model-selection guidance only |
| 0.6.2 | 0.7.0 | 01/12/2026 | Codex — transition exception | Controlled early role transition, Technical Review, model allocation, Human merge approval and accepted effectivity/rollback | Human GOV-ROLE-REVERSAL-001 | Yes — prospective governance; no runtime/API change |

## 1. Project identity

- **Project:** AI Intellectual Property Description Generator.
- **Repository:** `ai-ip-description-generator`.
- **GitHub:** `https://github.com/nshaokiet/ai-ip-description-generator` — Private, đã xác minh ngày 18/09/2026.
- **Mục tiêu MVP:** nhận một bài báo khoa học PDF/DOCX, tạo Structured JSON có source evidence, bản dự thảo patent specification cần Human review và DOCX.
- **Deadline MVP:** 02/10/2026.
- **Trạng thái dự án:** **MVP COMPLETE — LOCAL/SYNTHETIC**. P1-001 **CLOSED / COMPLETED — MERGED**: application merge `56d7217c0f09fe591585cb298e0b4df0c92f8aa4`, governance closeout merge/current main `88f38851a7c61966eb409172979c62a08fa9e646`.
- **Ranh giới hiện hành:** EVAL-001 PRODUCT_RUNTIME **DEFERRED — AWAITING FUNDING**; semantic acceptance **NOT_DETERMINED**; provider authorization **NOT GRANTED**, provider/API budget **0**; BLK-003 **OPEN**; production readiness **NO**. P1-002…P1-006 vẫn **PLANNED**, không được tự động phê duyệt. Không suy diễn public deployment hoặc quyền dùng dữ liệu nghiên cứu thật.
- **Nguyên tắc pháp lý:** output là bản dự thảo, không phải bằng sáng chế, kết luận patentability, tư vấn pháp lý hoặc hồ sơ được bảo đảm chấp thuận.

## 2. Mục tiêu của AGENTS.md

Tài liệu này quy định quyền hạn, workflow, review, versioning, source grounding, bảo mật và handoff. Agent đọc tài liệu trước khi hành động. Human instruction mới hơn, rõ phạm vi là authorization evidence; khi có xung đột hoặc phần việc vượt quyền, agent áp dụng Sections 8 và 19, tiếp tục phần độc lập đã được phép và chỉ chuyển Human quyết định phần bị chặn. Không hỏi lại cho từng thao tác đã thuộc standing delegation.

## 3. Source of Truth

| Loại thông tin | Nguồn chính thức | Giới hạn |
|---|---|---|
| Kỹ thuật | GitHub repository | Source code, API, schema, prompt, template, docs, tests, ADR, release version |
| Trạng thái vận hành | `01_PROJECT_CONTROL_CENTER` + Project Orchestrator MCP | MCP giữ state/lease/budget/checkpoint; không thay thế quyết định Human hoặc canonical Git artefact |
| Review | `02_GEMINI_REVIEW_LOG` (legacy filename) | Lịch sử review; review mới phải ghi Antigravity reviewer + exact model/profile; finding chưa phải quyết định dự án |

Khi có mâu thuẫn, ưu tiên theo thứ tự:

1. Quyết định mới nhất được Human phê duyệt và ghi lại.
2. ADR/decision record đã được phê duyệt trong `docs/decisions/`.
3. Artefact production hiện hành trong GitHub.
4. `docs/system-specification.md`.
5. `PROJECT_CONTEXT.md`.
6. Project Control Center.
7. Review Log.
8. MCP checkpoint/state chỉ dùng như operational evidence, không phải authority để ghi đè các nguồn trên.

Mọi mâu thuẫn phải được ghi thành issue, finding, open question hoặc handoff. Không được âm thầm xóa một quan điểm.

## 4. Human — Product Owner and Final Decision Authority

Subject to Section26 effectivity, Human retains task/scope, major architecture,
security/confidentiality, provider/model policy and budget, real research inputs,
Claims, exact-candidate merge, production and major governance authority. ChatGPT
prompts and MCP records are not Human approval; backlog presence is not authorization.
Routine actions within actual task authority need no repeated permission. Every merge
requires separate explicit Human approval of the actual immutable candidate; task
standing delegation is not standing merge approval. Section19/platform gates remain. Human may revoke/narrow delegation; later explicit
Human decisions take precedence under Section3.

## 5. ChatGPT and Codex

### ChatGPT — Project Advisor, Strategic Planning Assistant and Prompt Engineer

Analyze requirements, continuity, progress, evidence, roadmaps and critical paths;
recommend directions/priorities/models; draft implementation, review, authorization,
recovery and debugging prompts; evaluate accessible reports and supported GitHub
sources. Prompts are advisory until Human adopts/submits them. ChatGPT cannot create
Human authority, replace technical/independent review or CI, or claim unsupported
filesystem access, background execution or direct agent communication.

### Codex — Technical Lead, Project Orchestrator, Technical Reviewer and Integration Owner

Inspect architecture, current state, dependencies, authority and task eligibility;
prepare actual before-code scope, file allowlists, AC, tests/security requirements;
assign the authorized builder; maintain status/checkpoints and supported MCP evidence;
make routine in-scope decisions. Assignments identify task, purpose, exact baseline,
scope/files, requirements/tests, restrictions, requested model/profile and stop conditions.

Directly inspect EVERY material candidate before independent review: correctness,
algorithms/business logic, architecture, integration, scope, failure handling,
lifecycle/integrity, regression adequacy, maintainability, relevant performance,
CI readiness and obvious security defects. Return TECHNICAL_REVIEW_PASS,
TECHNICAL_REVIEW_REVISION_REQUIRED or TECHNICAL_REVIEW_BLOCKED against BASE/HEAD/TREE.
Return focused defects to the builder before using independent reviewer quota.
Technical Review is an internal engineering gate, NEVER independent Security/Quality
PASS, even for code Codex did not author. Do not rely solely on builder summaries.

Reconcile actual code, CI/security artifacts, independent findings, original reports,
model/session provenance, fresh PR state, scope and Render safety. Only all required
evidence permits READY_FOR_HUMAN_MERGE_DECISION. Execute a separately Human-approved
normal expected-head merge, then verify actual parents/TREE/main and exact-main
postmerge CI/security/safety before honest closeout/README synchronization.

Do not routinely implement product features when the default builder is available.
Fallback requires explicit task authority or an approved documented fallback condition.
For THIS governance task Human Section15 expressly permits Codex authorship. Its
self-check is not independent review and cannot independently approve its own work.

## 6. Antigravity implementation and independent review

### Primary Implementation Agent

After Section26 effectivity, Gemini 4 Neon Medium through Antigravity is the default
builder. Read actual specifications, implement/test/debug approved scope in an isolated
worktree, create authorized branches/commits/pushes/Draft PRs, resolve technical and
independent findings and return reproducible immutable evidence. Routine in-scope
recovery is autonomous. Report actual errors, deviations and blocked requirements.
Do not silently expand scope, merge own PR, approve/review own candidate, change policy
without authority, activate paid providers/Claims or deploy production.

### Independent Security and Quality

Both streams are required for material implementation under this allocation. Risk
selects an authorized Security model, never permission to omit a mandatory stream.
Builder, Security and Quality use DISTINCT execution sessions. The same model family
is allowed only with actual session isolation. Reviewers are fresh STRICT READ-ONLY,
inspect exact final SHA/spec/diff/evidence and separately author PASS / REQUEST CHANGES /
BLOCKED without consuming the other verdict before completing their own assessment.
Technical Review and CI are not proof of independent PASS.

Security covers permissions/confidentiality, authorization/trust boundaries, data
integrity, dependencies, resources/lifecycle, fail-closed behavior and security tests.
Quality covers function, specification/AC, regressions, compatibility, maintainability
and evidence. Relevant isolated tests are allowed; tracked edits/remediation, commit,
push, merge, deploy and approval-state changes are forbidden in reviewer role. Tracked
reviewer writes block independent PASS. Preserve originals/hashes/attribution; no
fabricated MCP state or GitHub-native approval. Codex records only actual evidence.

### 6.1 Canonical model allocation — conditional on Section26

| Work | Default requested model / actor |
|---|---|
| Strategy and prompt engineering | ChatGPT |
| Specification, orchestration, Technical Review and final reconciliation | Codex |
| Application/website implementation and routine remediation | Gemini 4 Neon Medium |
| Genuinely simple documentation or test-only work, when suitable | Gemini 4 Hydrogen Medium |
| Independent low-risk Security | Gemini 4 Neon Low |
| Independent standard/high-risk Security | Gemini 4 Neon Medium |
| Independent Quality | Gemini 4 Hydrogen Medium |
| Complex Quality escalation | Gemini 4 Neon Medium, justified and authorized under applicable policy |
| Exceptional technical escalation | Gemini 4 Carbon Medium, justified authorization only |

Do not switch builders merely because another model is available. Choose the lowest
suitable complete-capability profile. Escalation needs material uncertainty, evidenced
repeated failure, difficult architecture/security or otherwise unverifiable AC and
applicable authority. Carbon is exceptional. Do not dispatch multiple builders without
a concrete reason or claim measured quota savings without actual usage evidence.
Unavailable/unverifiable model blocks that gate; no silent substitution. Record
requested AND actual runtime model/profile, session ID, role, task, candidate identities,
execution evidence and escalation reason. Do not fabricate model identity.

For THIS candidate Human selects Security Gemini 4 Neon Medium and Quality Gemini 4
Hydrogen Medium in fresh separate sessions, despite pending general effectivity.
No review execution follows from that selection.

Historical policy: Human's 2026-10-14 V1 choice was Gemini 3.8 Flash High
([decision](https://github.com/nshaokiet/ai-ip-description-generator/pull/112#issuecomment-6164405254),
[Issue113](https://github.com/nshaokiet/ai-ip-description-generator/issues/113)). Later
Argon task records remain historical; Human now reports Argon unavailable. Do not
rewrite/alias those records or retroactively approve reviews. Before general
activation actual task-specific choices control; afterward this table replaces
obsolete operational defaults. Product/provider model configuration is unchanged.
See the [standing-reviewer guide](docs/operations/GOV-REVIEWER-001-standing-reviewer-default.md).

## 7. Vai trò Project Orchestrator MCP

Project Orchestrator MCP là **Coordination & State Management Layer**:

- Quản lý queue/lifecycle/dependencies, authorization reference/delegation scope, task lease và manual budget/quota.
- Lưu checkpoint/handoff, branch/worktree/owner/blocker/next action, reviewed SHA, required CI, blocking findings và merge evidence khi tool hỗ trợ.
- Nếu tool thiếu một trường hoặc transition, ghi `BLOCKED BY TOOL CAPABILITY` và đối chiếu Git evidence; không bịa state/lease.
- Không viết code, review, tự approve task, merge Git, force/reset history hoặc tự kích hoạt quota reset.

## 8. Authority matrix and routine delegation

Prospective under Section26; actual task authority controls.

| Actor | Write / implement | Review | Scope/exception authority | Merge | MCP/state |
|---|---|---|---|---|---|
| Human | As owner | Final decision | Final | Exact-candidate approval | Authorized admin decisions |
| ChatGPT | Assigned advisory prompts/documents | Advisory | None | None | No invented access/state |
| Codex | Planning/integration; explicit implementation fallback/transition exception | Mandatory Technical Review, not independent PASS | Routine in-scope decisions only | Executes separate Human-approved eligible merge | Actual supported operations only |
| Antigravity builder | Approved isolated implementation; authorized commit/push/Draft PR | Self-tests | None | Cannot merge own PR | Authorized implementer operations |
| Security reviewer | No tracked implementation writes | Independent Security only | None | None | Actual assigned review evidence |
| Quality reviewer | No tracked implementation writes | Independent Quality only | None | None | Actual assigned review evidence |
| Project Orchestrator MCP | No code/Git execution | Records, not a reviewer | No authority generation | Never | Existing contracts; recorded != verified |

### 8.1 Standing routine delegation

A Human-approved task ID/scope/AC/reference permits routine reads/plans, authorized
worktree/branch/edit/test/build/lint/typecheck/debug, in-scope recovery/remediation and
authorized commit/push/Draft PR without repeated questions. Inspect errors, attempt
safe in-scope recovery, use only approved fallback and preserve evidence. Escalate
actual material blockers and authority boundaries; do not invent unavailable state.

Separate explicit Human authority remains required for merge, governance authority,
major architecture/scope expansion, security/confidentiality policy, paid API/services,
real inputs, Claims, production/deployment, destructive Git, branch protection,
sensitive evidence publication, excluded PRs, exhausted CI retries and waiver or
replacement of mandatory gates. Platform denial cannot be bypassed.

### 8.2 Merge eligibility

Immediately before merge require authorized complete diff, TECHNICAL_REVIEW_PASS,
separate independent Security AND Quality PASS on exact final SHA, zero blocking
findings, actual required exact-head CI SUCCESS/security artifacts, fresh correct
OPEN/mergeable PR/BASE/HEAD/TREE, scope/confidentiality/Render/platform safety and no
Section 19 stop condition. Any exception needs separate explicit Human authority;
this task grants no waiver. Require separate exact-candidate Human merge approval.
Changed candidates require applicable fresh Technical Review, CI and independent
reviews. Normal merge uses expected-head protection; no squash/rebase/force-push or
protection bypass unless specifically authorized. Verify merge commit/both parents,
reviewed TREE/file identity/current main, then exact-main CI/security/safety before
closeout. Premerge evidence cannot substitute for required postmerge acceptance.

## 9. Tài liệu bắt buộc phải đọc

Trước khi hành động, đọc theo thứ tự:

1. `AGENTS.md`.
2. `PROJECT_CONTEXT.md`.
3. `docs/system-specification.md`.
4. ADR, task specification và authorization liên quan trong `docs/decisions/`, `docs/tasks/`.
5. `docs/operations/01_PROJECT_CONTROL_CENTER.md` và MCP state nếu truy cập được.
6. `docs/operations/02_GEMINI_REVIEW_LOG.md` (legacy filename) khi có review.

Nếu không truy cập được nguồn, ghi giới hạn evidence; không suy diễn approval, lease hoặc state. Bản Git là source of truth cho artefact kỹ thuật.

## 10. Canonical development workflow

Human requirements -> ChatGPT advisory prompt adopted by Human -> Codex actual
specification/eligibility/assignment -> authorized Neon implementation/self-tests
-> Codex Technical Review -> exact-candidate CI/security and authorized Draft PR
-> independent Security + Quality -> builder remediation/fresh affected gates
-> Codex final reconciliation -> ChatGPT advisory evaluation/prompt -> separate
exact-candidate Human approval -> Codex normal expected-head merge -> exact-main
postmerge CI/security/safety -> evidence-backed closeout/next eligible task.

CI and Technical Review may overlap on the same immutable candidate. Independent
review cannot start before TECHNICAL_REVIEW_PASS. Reuse valid immutable tests/CI/reviews;
avoid duplicate branches/PRs, unstable-review dispatch, unnecessary repository-wide
reviews and unrelated refactoring. Quota efficiency cannot weaken acceptance.

Existing V2 enrollment, distinct Planner/freeze/Implementer lease/current-candidate
pointer, MANUAL_EXTERNAL and Sections24–25 remain for actually enrolled tasks. This
allocation adds no MCP role enum, automatic R0–R4 routing, verifier adapter, enrollment
or service. Invalid existing V2 prerequisites require disposition, not silent V1 fallback.

## 11. Review and remediation

Builder self-tests -> direct Codex Technical Review -> fresh independent Security
and Quality on a stable TECHNICAL_REVIEW_PASS candidate. Each stream independently
checks actual scope/AC/evidence; no borrowed verdict or substitute for real CI.

Material reports identify task/role, requested and actual model/profile/session,
BASE/HEAD/TREE/spec/AC, real changes/files/tests/results, all three review statuses,
findings/severity/blockers/observations, read-only attestation, provenance/hashes,
uncertainties, required Human decision and next action. Distinguish VERIFIED /
REPORTED / INFERENCE / NOT_OBSERVED / NOT_RUN / BLOCKED. Codex reconciles ACCEPT /
PARTIALLY ACCEPT / REJECT WITH REASON / ESCALATE TO HUMAN without deleting findings.
Unresolved CRITICAL/HIGH blocks the affected operation.

Return focused remediation to the authorized builder. Changed implementation/spec
requires applicable Technical Review, CI and independent re-review; old PASS remains
history. Preserve separately authored originals/identical backups, hashes/attribution.
Codex self-check cannot approve Codex-authored work. Replacing a mandatory independent
review needs separate governance authority.

## 12. Quy tắc không overwrite

- Antigravity không sửa tracked files, implementation branch hoặc production artefact trong reviewer role; test output tạm phải nằm ngoài tracked worktree hoặc được dọn trước handoff.
- Mọi agent kiểm tra file hiện có và diff trước khi sửa; không ghi đè chỉnh sửa của Human/agent khác.
- Khi có conflict, dừng phần xung đột và ghi rõ; thay đổi production artefact phải bảo toàn Git history và version.
- Review Log append-oriented; Codex ghi report/resolution có attribution, không xóa finding cũ.

## 13. Quy tắc versioning

- Prompt, JSON Schema, DOCX Template, API Contract, System Specification, Project Context và Review Log format phải có version.
- Dùng semantic version khi phù hợp: `MAJOR.MINOR.PATCH`.
- `MAJOR`: breaking change; `MINOR`: bổ sung tương thích; `PATCH`: sửa nhỏ không đổi contract.
- Tên runtime artefact nên có version rõ: `extraction-prompt-v1`, `invention-schema-v1`, `patent-template-v1`.
- Mỗi thay đổi ghi version cũ/mới, ngày, người thực hiện, nội dung, lý do, finding/decision và `Breaking change: Yes/No`.
- Không tái sử dụng cùng version cho hai nội dung khác nhau.
- Breaking change cần Human phê duyệt và migration/compatibility plan.

## 14. Quy tắc source grounding

Mỗi phát biểu kỹ thuật quan trọng phải liên kết evidence nếu xác định được:

- Tên/file ID nguồn.
- Trang, mục, đoạn hoặc chunk ID.
- Bảng/hình nếu áp dụng.
- Trích đoạn ngắn đủ làm căn cứ.
- Evidence type và Human confirmation status.

Nhãn hợp lệ:

- `SOURCE_FACT`: có căn cứ trực tiếp.
- `PARAPHRASE`: diễn đạt lại căn cứ.
- `INFERENCE`: suy luận từ một hay nhiều căn cứ.
- `MISSING`: chưa tìm thấy căn cứ.
- `HUMAN_CONFIRMED`: đã được người có thẩm quyền xác nhận; phải có audit evidence.

Không được chuyển `INFERENCE` thành `SOURCE_FACT`. Nội dung không có căn cứ phải ghi `[CẦN TÁC GIẢ XÁC NHẬN]` nếu cần tác giả trả lời.

## 15. Quy tắc chống hallucination

Không tự tạo hoặc suy đoán như fact:

- Thông số, kết quả thí nghiệm, công dụng hoặc hiệu quả kỹ thuật.
- Thành phần, process step, embodiment hoặc biến thể.
- Tài liệu tham khảo hoặc prior art.
- Claim element hoặc phạm vi bảo hộ.
- Funding, inventor, assignee, related application.
- Quyết định, approval, test result hoặc project status.

Khi chưa đủ dữ liệu:

- Dùng `[CẦN XÁC NHẬN]` cho quyết định dự án.
- Dùng `[CẦN TÁC GIẢ XÁC NHẬN]` cho nội dung nghiên cứu.
- Dùng `[FILE CHƯA TỒN TẠI]` cho artefact không có bằng chứng tồn tại.
- Dùng `[CẦN XÁC NHẬN TRẠNG THÁI]` khi không kiểm tra được trạng thái.

## 16. Quy tắc bảo mật

- Không commit API key, password, token, secret, `.env` có giá trị thật hoặc signed URL.
- API key chỉ ở backend environment/secret manager.
- Không log toàn văn paper, parsed content đầy đủ, prompt/response chứa dữ liệu mật hoặc credentials.
- File nguồn và output nhạy cảm phải ở private storage và được kiểm tra quyền.
- Không đưa dữ liệu sang dịch vụ/AI provider chưa được Human phê duyệt.
- Không dùng tài liệu nghiên cứu để fine-tune hoặc tạo dataset khi chưa có phép rõ ràng.
- Security/privacy decision có ảnh hưởng dữ liệu mật phải do Human phê duyệt.

## 17. Quy tắc dữ liệu nghiên cứu chưa công bố

- Mặc định xử lý là Confidential.
- Xác minh quyền upload, xử lý, chia sẻ và retention trước dùng dữ liệu thật.
- Không commit paper, excerpt dài, derived dataset hoặc export vào repository.
- Chỉ dùng test fixtures đã được cấp quyền và loại bỏ dữ liệu nhận dạng không cần thiết.
- Cần khả năng xóa source và derived data; retention `[CẦN XÁC NHẬN]`.
- Nếu repository public ngoài dự kiến, dừng việc thêm dữ liệu thật và báo Human ngay.

## 18. Quy tắc commit

- Commit nhỏ, liên quan một phạm vi và có bằng chứng kiểm tra.
- Mẫu message: `docs: add system specification`, `ai: add extraction schema v1`, `backend: add document upload endpoint`, `test: add grounding evaluation cases`.
- Không dùng message chung chung như `update`, `fix stuff`, `done`.
- Không commit secret, tài liệu mật, file tạm, output generated nhạy cảm hoặc dependency cache.
- Trước commit: kiểm tra `git diff`, secret exposure, file list và test phù hợp.
- Không rewrite lịch sử shared branch nếu chưa được Human cho phép.

## 19. Stop conditions và thay đổi scope

Codex chỉ cần Human decision **trước phần việc bị ảnh hưởng** khi:

- Task chưa được phê duyệt hoặc yêu cầu vượt ID/scope/acceptance criteria/authorization hiện có.
- Thêm/bỏ chức năng sản phẩm, đổi deadline, tech stack, provider/model policy, kiến trúc chính hoặc deployment platform.
- Breaking change API/schema/template; thay đổi patent specification, Claims/Draft Claims.
- Thay đổi auth, data handling, retention, privacy/security policy; dùng dữ liệu nghiên cứu thật hoặc chưa công bố.
- Paid API/provider call, tăng chi phí, mua dịch vụ hoặc thêm external dependency/service chưa nằm trong authorization/budget.
- Production/public deployment, production security acceptance, legal/filing decision; BLK-003 và EVAL-001 PRODUCT_RUNTIME chỉ mở theo approval riêng.
- Required review/CI không đạt, unresolved CRITICAL/HIGH finding, nghi secret/data exposure hoặc conflict chưa giải được.

Codex chuẩn bị lựa chọn, evidence, ảnh hưởng, rủi ro và recommendation để Human quyết định đúng phần bị chặn. Không coi im lặng là approval; tiếp tục phần độc lập đã được phép nếu an toàn. `AGENTS.md` không vượt quyền hệ thống, GitHub branch protection hoặc approval bắt buộc của nền tảng.

## 20. Handoff format

Mọi handoff phải dùng đầy đủ:

```text
Task ID:
Agent:
Reviewer:
Status:
Version:
Work completed:
Files affected:
Evidence checked:
Findings:
Decisions:
Issues:
Security impact:
Recommended next action:
```

`Status: Completed` chỉ hợp lệ khi có ít nhất một bằng chứng: file tồn tại, commit/PR, test đạt, output được kiểm tra hoặc Human xác nhận.

Khi handoff/closeout làm thay đổi trạng thái task, Codex phải kiểm tra và đồng bộ bảng `README.md` → `Project status` trong cùng scope trước khi task được coi là hoàn tất.

## 21. Conflict resolution

Khi Codex và Antigravity không thống nhất:

1. Ghi cả hai quan điểm, evidence và assumptions.
2. Đánh giá ảnh hưởng tới requirement, kiến trúc, bảo mật, pháp lý, chi phí và deadline.
3. Thử giải quyết bằng Source of Truth/ADR đã duyệt và targeted verification.
4. Chuyển Human quyết định nếu CRITICAL/HIGH vẫn bất đồng hoặc ảnh hưởng kiến trúc/pháp lý/scope; không merge khi còn blocker.
5. Ghi decision và artefact/version chịu ảnh hưởng.

## 22. Definition of Done

Một task chỉ `Completed` khi:

- Dòng tương ứng trong bảng `README.md` → `Project status` đã được cập nhật theo trạng thái cuối có bằng chứng của task; README chỉ là status summary và không thay thế task record/Project Control Center/Git evidence.

- Output và acceptance criteria được kiểm chứng bằng evidence.
- Test/lint/validation và required CI đạt hoặc có exception cụ thể được Human chấp thuận.
- Mandatory Codex Technical Review and independent Security/Quality PASS on final implementation SHA; blocking findings resolved; exact-candidate Human merge approval.
- Diff đúng scope, không secret/dữ liệu nghiên cứu mật; version/docs liên quan cập nhật.
- PR đã merge theo Section 8.2, post-merge evidence được kiểm tra, handoff và project/MCP state cập nhật trung thực.
- Output AI/SHTT có disclaimer/Human review status phù hợp; task completion không đồng nghĩa production release hoặc semantic acceptance.

## 23. Các hành vi bị cấm

- Bịa requirement, trạng thái, nguồn, decision, test, review PASS, CI hoặc approval.
- Tự mở rộng task, dependency/service, tech stack, paid provider, dữ liệu thật, production hoặc Claims ngoài authorization.
- Commit secret, paper mật hoặc generated data nhạy cảm; chuyển inference thành fact.
- Đóng finding chưa xử lý hoặc xóa review history; tuyên bố output có giá trị pháp lý hay chắc chắn được cấp bằng.
- Antigravity reviewer sửa tracked files, commit/push/merge hoặc đổi approval; Codex bỏ qua HIGH/CRITICAL thiếu resolution.
- Merge thiếu fixed-SHA PASS/required CI hoặc còn blocker; đánh dấu `Completed` khi thiếu evidence.
- Tự động nộp hồ sơ lên USPTO.

## 24. Conditional Workflow V2 governance — GOV-AGENT-001-E

### 24.1 Human decisions and effective activation

Human E-01–E-06 select MANUAL_EXTERNAL authoritative verification,
PROCEDURAL_TRUST_BASED identity, no automatic R0–R4 routing, explicit V2 enrollment,
the reviewed Phase E PR merge commit as activation commit, and evidence-preserving
rollback. The single canonical marker is
[WORKFLOW_V2_ACTIVATION.yaml](docs/operations/WORKFLOW_V2_ACTIVATION.yaml), version
1.0.0; the [manual verification runbook](docs/operations/WORKFLOW_V2_MANUAL_VERIFICATION.md)
preserves the decisions and concrete source-by-source procedure.

Sections 4–23 remain the V1 authority baseline until this reviewed activation merge
is verified on main; afterward they continue governing V1 and Human exception
authority. The marker's enabled=true setting is conditional policy on this branch.

PHASE E BRANCH PRESENT != WORKFLOW V2 ACTIVATED.
PHASE E REVIEW PASS != WORKFLOW V2 ACTIVATED.
PHASE E PR OPEN != WORKFLOW V2 ACTIVATED.

Only the reviewed Phase E PR merge commit on main becomes
WORKFLOW_V2_ACTIVATION_COMMIT after explicit Human approval, independent governance
review PASS on exact final SHA, required CI SUCCESS and satisfied merge gates.
Verify actual merge/main/reviewed ancestry and post-merge CI; record that immutable
merge SHA in durable closeout. The implementation SHA is not the activation commit;
do not embed a future merge's own SHA in its pre-merge tree or amend reviewed history.
Schema/tool/role/skill availability does not activate governance.

This Phase E implementation instruction stops at independent review. It does not
authorize merging this PR, enrollment, automatic routing, Phase F/G or AI-CONV.

### 24.2 Selection and explicit enrollment

Before each proposed admission/action, read current main's marker and accepted
activation record from real sources. Disabled, unmerged, missing or unverifiable
activation means OFF. A later main commit must retain the accepted activation
merge in its ancestry; check any later reviewed disable and Human decision.

```text
IF effective activation is OFF: new/unenrolled tasks use the authorized V1 path.
ELSE IF task is explicitly Human-authorized and V2-enrolled,
        references WORKFLOW_V2_ACTIVATION_COMMIT,
        and required role/spec/evidence state exists for the action: use V2.
ELSE: tasks with no V2 execution history use the authorized V1 path.
Existing V2 history with invalid/disabled prerequisites: BLOCK affected work,
checkpoint and obtain Human disposition; never silently translate it into V1.
```

Historical V1 tasks/evidence remain V1; no automatic migration/backfill. Enrollment
is not task authorization or implementation permission. Missing role/spec/evidence
blocks the proposed action. An authorized Human/operator may use the existing
`npm run admin -- enroll-v2 /absolute/path/to/enrollment.json` only after external
preflight with the exact accepted activation merge SHA. No enrollment is executed
during Phase E. PLANNED eligibility is not permission to execute a task.

### 24.3 Four standing roles and flow

Role defines authority; skill defines procedure; task spec defines requirements.
Use the [agents role/P0 package](agents/README.md); roles remain client/model
independent. No lower layer expands Human governance.

| Role | Responsibility / boundary |
|---|---|
| PLANNER | Plan and author versioned spec; no implementation ownership/lease; cannot self-freeze or independently approve implementation |
| IMPLEMENTER | Own scoped tracked implementation/remediation/lease; self-check is not independent Security/Quality review |
| SECURITY_REVIEWER | Independent/read-only for implementation; Security verdict only; no remediation/commit/push/merge in reviewer role |
| QUALITY_REVIEWER | Independent/read-only for implementation; Quality verdict only; no remediation/commit/push/merge in reviewer role |

Security and Quality have independent identities/sessions and separately authored
verdicts. Neither consumes the other's verdict as proof. Reviewer tracked writes
block independent PASS; all required CI/reviews target the same exact final SHA.

V2 flow: Human task authorization → explicit enrollment → Planner assignment →
versioned spec → Human-authorized freeze → Implementer assignment/lease → scoped
implementation → mandatory Codex Technical Review → exact-SHA CI → required independent reviews → external authoritative
verification → exact-candidate Human approval → merge eligibility → merge → post-merge verify → evidence-backed
closeout/README synchronization. Use the sole persisted same-task current candidate
pointer. Changed implementation/spec requires applicable fresh CI/review; old PASS
remains history. Frozen spec changes require explicit supersession/re-planning.

Automatic R0–R4 routing is NOT ACTIVATED. Risk metadata cannot reduce reviews.
The separately authorized Phase F pilot requires BOTH Security and Quality on the
same final SHA regardless of risk class. Other V2 tasks before Phase G require
explicit Human/task-spec review requirements; unclear policy fails closed.

### 24.4 Manual/external merge eligibility

Section 8.2 standing delegation stays conditional. Immediately before merge, the
integration owner follows the linked runbook: verify actual Human scope/exceptions;
committed frozen spec/version/SHA and Human freeze evidence; real Git final/base/
branch/PR; every actual required CI SUCCESS on final SHA; canonical independent
read-only required-stream PASS reports with exact identities/no blocking findings;
fresh correct repository/OPEN/mergeable PR and exact reviewed head; no newer commit,
conflict, secret/confidential exposure, scope violation or Section 19 stop condition.
Preserve source links, attribution, timestamps and each check's result.

Only all satisfied current governance/platform gates AND separate exact-candidate
Human merge approval permit delegated normal merge
with expected-head protection. Head/spec movement or missing/failed evidence stops
merge and requires new applicable validation/review. A platform denial cannot be
bypassed through another tool/API/CLI. Post-merge verify actual merge/main/ancestry
and required exact main CI before completion. No force/local-merge/history bypass.

This approved MANUAL_EXTERNAL strategy is outside B3's adapter computation.
`authoritative_merge_eligible=false` remains expected and unchanged while accepted
adapters are unavailable. Do not override/reinterpret it or treat provisional_ready
as permission. A complete recorded checklist is not external source verification.

### 24.5 Identity and MCP limits

Initial identity is PROCEDURAL_TRUST_BASED, not cryptographically authenticated.
agent_id/session/model/profile and Human references do not authenticate authority;
GOV-IDENTITY-001 remains FUTURE/separately authorized. Fabrication remains forbidden.

RECORDED != VERIFIED. provisional_ready != authoritative_merge_eligible.
MCP state != authenticated external truth. model_profile != authenticated identity.
review PASS != CI PASS. CI PASS != review PASS.
review PASS + CI PASS != automatic merge permission.

MCP is operational state, not a verifier of this marker. Its installation-era
NOT ACTIVATED diagnostic does not override verified main's governance record.
Enrollment/activation preflight is procedural; Phase E does not claim automatic
runtime enforcement or modify B1/B2/B3 core behavior.

### 24.6 Disable / rollback

A separately reviewed Human governance change setting the marker enabled=false
on verified main stops NEW V2 enrollment. Preserve all database rows, specs,
assignments, reviews, CI, verifications and Git artifacts. No deletion/reset,
historical backfill or silent V2-to-V1 translation. Checkpoint in-progress V2 work;
Human decides finish-under-V2 or explicit stop/reauthorize/restart-under-V1.
Unenrolled/new tasks use approved V1 if authorized. Keep safe read/checkpoint/
handoff access and immutable activation/disable history; re-enable does not refresh
stale CI/review. Budget/quota, provider/API, confidential-data, product/production
and legal boundaries remain unchanged. Sections 16–19 stop conditions apply.

## 25. Conditional project adoption (Phase G)

The actual Human decision is **ADOPT V2 WITH CONDITIONS — APPROVED** on
2026-10-08, reference
`HUMAN-GOV-AGENT-001-G-ADOPT-V2-CONDITIONAL-2026-10-08`.
Source: attachment `017d9dd4-8e55-4e2f-a49e-f74eb7daaecf/Pasted text.txt`,
SHA-256 `19C98EDB6C1EEAC33374C293BF22DCBCFD288363FDF54329DDEE62EF3B980D60`.
This reference/hash records provenance; it is not authenticated identity or Human
review of a future commit. The [distinct-Planner specification](docs/tasks/GOV-AGENT-001-G_ADOPTION_SPEC.md)
v0.1.1 is FROZEN/spec3 at `7c42db54909506cef5d57739072a58b3dad68943` after supported
ADMIN reconciliation/freeze under the Human-approved SEC-001/SEC-002 supersession.
Provenance8 is RECORDED; v0.1.0/spec2 at
`d92c9ad5ddcb08f7b4af430bbed879c11b8a2b89` remains SUPERSEDED history.

Phase E activation remains `9c291325d409f74bc767f9b870e81d75c9b70802`;
[accepted Phase E closeout](https://github.com/nshaokiet/ai-ip-description-generator/pull/90#issuecomment-6034290739).
Phase F is canonically COMPLETED, pilot acceptance PASS, in its
[verified receipt](https://github.com/nshaokiet/ai-ip-description-generator/pull/91#issuecomment-6051437979).
Phase F operational MCP remains AWAITING_REVIEW; no completion transition is fabricated.
Its AC-12 retains actual A CI staleness, A review staleness not independently
demonstrated, and no fabricated A review.

This branch proposes the approved adoption policy. **Phase G adoption is ACTIVE
only after accepted Phase G merge/postmerge verification**: both required independent
PASS on the same final SHA, required exact-head CI SUCCESS, fresh MANUAL_EXTERNAL,
normal expected-head-protected merge, actual main ancestry/tree/policy verification,
required exact merge push/main CI SUCCESS and canonical closeout/readback.
Branch presence, Human scope approval, static checks, PR OPEN and reviewer PASS
alone do not establish that boundary. Record the actual G adoption merge externally;
it is distinct from the immutable Phase E activation commit and adds no new marker.

| Policy field | Required value |
|---|---|
| Adoption policy | CONDITIONAL |
| Adoption effective boundary | Accepted Phase G merge/postmerge verification |
| Preferred process | V2 for eligible explicitly Human-authorized tasks |
| V2 enrollment | EXPLICIT_ONLY |
| Historical/unenrolled V1 | PRESERVED |
| MANUAL_EXTERNAL | MANDATORY |
| Phase G reviews | Security AND Quality, separate identities and actual Antigravity sessions |
| Automatic R0-R4 | NOT ACTIVATED |
| Identity | PROCEDURAL_TRUST_BASED |
| Accepted verifier adapters | UNAVAILABLE |
| B3 authoritative_merge_eligible | false |
| Evidence | RECORDED != VERIFIED; provisional_ready != authoritative_merge_eligible |
| MCP completion transition | BLOCKED BY TOOL CAPABILITY — disclosed separately |
| Rollback | Preserve evidence; separately reviewed Human disable; in-progress Human disposition |
| Product/provider/production authority | NOT GRANTED |
| Phase H / AI-CONV | NOT STARTED |
| WORKFLOW_V2_ACTIVATION_COMMIT | 9c291325d409f74bc767f9b870e81d75c9b70802 |

| Condition | Required practice |
|---|---|
| G-01 | Each task still needs actual Human authorization, valid registration, approved scope, explicit enrollment with accepted activation, and action-specific roles/frozen spec/evidence. No automatic admission, approval or V1 backfill. |
| G-02 | Before every merge inspect actual Human/freeze/Git/complete diff/required CI/reviews/findings/independence/fresh PR-head-base/platform/scope/confidentiality/stop sources; preserve source-backed evidence. Complete checklists and MCP readiness are not permission. |
| G-03 | When both streams are required, separate reviewer identities AND actual sessions; separately authored read-only reports target the same exact final SHA, no borrowed verdict, no unresolved blocker. G requires both streams regardless of R3 metadata. |
| G-04 | Risk classes remain metadata; no automatic R0-R4 activation or risk-based review shortcut. Future tasks need explicit Human/task-spec review requirements; unclear policy blocks. |
| G-05 | Identity stays procedural/trust-based; hashes and model/session labels are not authentication. GOV-IDENTITY-001 remains FUTURE. |
| G-06 | Accepted authoritative adapters remain unavailable and B3 authoritative eligibility remains false; the separate authorized MANUAL_EXTERNAL path is required. Installation-era MCP/package NOT_ACTIVATED diagnostics are not global activation verifiers. |
| G-07 | Report canonical Git/governance completion separately from actual MCP state. Unsupported operational completion stops that operation; never use raw SQL, V1 transitions or recreated tasks to hide it. Any capability improvement requires separate authorization. |
| G-08 | Reviewed Human disable on verified main stops new admissions, preserves every row/report/checkpoint/Git artefact and requires explicit disposition for in-progress V2; no silent V2-to-V1 translation. Re-enable does not refresh stale evidence. |
| G-09 | This adoption grants no Phase H/AI-CONV, product/Claims/provider/paid runtime/confidential-data/authenticated-identity/adapter/routing/production/legal or budget/quota authority. Existing product contracts and stop conditions remain. |

Sections 4–24, Phase E decisions E-01–E-06 and historical V1 evidence remain.
After accepted G adoption, V2 is the preferred process for eligible future tasks
only through explicit authorization/enrollment; an authorized unenrolled task
continues under V1. Invalid/disabled prerequisites for existing V2 history require
Human disposition, never silent fallback. No migration or automatic enrollment runs.
The governance change is prospective; product/API/schema/template and MCP core stay
compatible. A separately authorized reviewed revert may restore future V1 preference,
preserving V2 history and the existing reviewed-disable procedure in §24.6.

## 26. GOV-ROLE-REVERSAL-001 — controlled early transition

Version 0.1.0, 2026-12-01. Formal role reversal: NOT_ACTIVATED.
Authority: current Human “HUMAN AUTHORIZATION — GOV-ROLE-REVERSAL-001 / CONTROLLED
EARLY ROLE REVERSAL & QUOTA-EFFICIENT MULTI-AGENT WORKFLOW”; original retained locally,
SHA-256 `625a36765cf00411be8665f7778847f9151bae47ce38aff396d74c75fd1c1dc3`.
Hash binds original bytes, not authenticated Human identity or future approval.
[Task/inventory and acceptance record](docs/tasks/GOV-ROLE-REVERSAL-001.md).

| Policy field | Required value |
|---|---|
| Transition | CONTROLLED_EARLY_TRANSITION |
| Formal effectivity | ACCEPTED_GOVERNANCE_MERGE_POSTMERGE_ONLY |
| Technical Review | MANDATORY_BEFORE_INDEPENDENT_REVIEW |
| Independent streams | SECURITY_AND_QUALITY |
| Builder/reviewer sessions | DISTINCT |
| Human merge approval | EXACT_CANDIDATE_REQUIRED |
| Current task Security | Gemini 4 Neon Medium |
| Current task Quality | Gemini 4 Hydrogen Medium |
| Dispatch fallback | MANUAL_COPY_READY |
| Product acceptance waiver | NONE |
| API budget | USD0 |
| Claims runtime | OFF |
| Production | NOT_APPROVED |
| MCP runtime changes | OUT_OF_SCOPE |

### Effectivity and product boundaries

Human authorizes preparation/implementation/validation of THIS governance candidate
before PR172 acceptance/C1–C8, superseding only the previous preparation-order limit.
No product acceptance is waived. Codex authorship is the explicit transition exception,
not general builder fallback or independent approval.

Before EACH use of the general allocation, verify current main contains the actual
reviewed governance merge and accepted closeout/ancestry: exact-head dual PASS/CI,
separate exact-candidate Human merge approval, normal merge and successful exact-main
postmerge CI/security/deployment safety. Record actual immutable merge SHA/TREE,
parents and accepted receipt externally at closeout; do not invent a future SHA or
embed it in its own premerge tree. Missing/unverifiable/failed acceptance means
NOT_ACTIVATED. Scope approval, branch, local checks, Draft PR or any review alone is
not effectivity. Keep the existing V2 activation marker; no task migration/enrollment.

PR178 remains MERGED / POSTMERGE_ACCEPTANCE_BLOCKED on recorded product baseline
`e01886e6b6702e3da27899483bbaa0fb52b2c676`, TREE
`5a801b91846118f8aefe62f5ba291b0a602e2bd5`. CI46594896087 attempts1/2 FAILURE
remain; attempt1 timeout INFERENCE/native exit NOT_OBSERVED; attempt2 HTTP503 confirmed.
No additional or historical CI retry. DEP-001 NOT_PRODUCED; PR172 superseding baseline
NOT_READY. Governance merge is not product acceptance. If governance advances main,
prove product/runtime identity and reconcile exact CI/security/acceptance attribution.

Preserve product order: official snapshot recovery -> separately authorized exact-main
CI -> PR178 postmerge verification -> PR172 superseding package -> explicit Human
PR172 acceptance -> ALL_FOUR_DEPENDENCIES_MERGED_VERIFIED -> C1–C8 and11 probes ->
COMBINED_DEPENDENCY_COMPATIBILITY_VERIFIED -> verify formal governance effectivity ->
separately authorized P0-WEB-PRECOMMIT-001. Architecture
`23d847f3a441c2db8c7f6a9eced75868aefbbb87`, SL-D04/SL-D05/TTL A, Contract C,
allowlist D and A01–A16 remain; this is no runtime scope freeze/implementation grant.
PR171/173 excluded; API USD0, Claims OFF, provider NOT_RUN, synthetic only, production
NOT_APPROVED, Render auto-deploy OFF. No deployment, Computer Use, codex-chatgpt-web,
cache implementation, package/snapshot/mirror/timeouts/retry-policy or runtime changes.

### Actual coordination and communication

Inspect exposed tools/contracts before use. Existing registration, assignment,
spec/freeze, lease, evidence and completion permissions stay unchanged. Agent/model
labels do not authorize Human/admin operations. Technical Review is an external
engineering gate, not a fifth MCP role or independent-review row. Record only actual
observed task/lease/state; unsupported operations are BLOCKED BY TOOL CAPABILITY.
No invented enrollment/lease/approval/completion, raw SQL, recreated task or new server,
database, dispatch service or background mechanism.

Use supported dispatch only if genuinely available, preserving actual operation,
session/model provenance. Otherwise Codex prepares copy-ready prompts, Human transfers
and returns concise execution evidence, and Codex reconciles candidate/reports.
Generic Codex collaborators do not establish Antigravity/Gemini execution. No silent
model substitution, fabricated communication or quota-saving measurement. Protocols,
roles and skills are procedures; AGENTS.md is the single client/model authority.

### Evidence-preserving rollback

Separate Human-authorized, independently reviewed normal governance revert/disable
with CI, exact-candidate merge approval and postmerge may restore predecessor allocation
for NEW assignments. Preserve all authorizations, models, commits, reports, failures,
MCP rows and checkpoints. Human decides in-progress completion under original authority
or explicit stop/reassignment. No history deletion/reset, silent V1/V2 migration,
stale PASS reuse or automatic model/task reactivation. Section24.6 V2 rollback stays
independent; this change does not toggle its marker.
