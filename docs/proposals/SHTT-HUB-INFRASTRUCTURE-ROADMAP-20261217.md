# SHTT Hub — Architecture, Infrastructure, Backup and Delivery Roadmap

**Version:** proposal 0.1.0 · **Date:** 2026-12-17 · **Status:** PROPOSED / HUMAN & IT DECISION REQUIRED. No production, paid API, real data, security policy or provider authorization.

## 1. Source and scope

This proposal reflects the user-provided 15-page Vietnamese brief **Brief nền tảng quản lý tài sản trí tuệ**, the user-provided multi-device **SHTT Hub Sand & Slate** standalone HTML prototype, and the accepted AI-IP repository baseline `61896c01bb0767e9164b56e5c4a34b7c7bd55167`. Both attached source artifacts are reference materials, **not tracked in this PR**. No assertion is made that the HTML provides a backend, secure file storage, or real multi-user synchronization.

**Target platform:** one website with **IP Portfolio Management** plus existing **AI Patent Draft**, sharing approved identity, navigation, user/unit metadata and audit policies while separating source-confidentiality and provider permissions.

## 2. Business model / requirements

- Manage inventions, utility solutions, industrial designs, trademarks and copyright. One asset record follows its legal life cycle from pending application to grant/expiry/removal; future data model must allow one technology to multiple applications.
- Exactly four legal statuses: `Đang theo đuổi`, `Đã được bảo hộ`, `Hết hiệu lực`, `Loại bỏ`. Urgency and completeness are separate indicators.
- Creation must tolerate incomplete handover data; minimum user-entered fields: asset name, asset type, managing unit. Missing fields are enumerated by stage and asset type.
- Applications, authors, legal owner(s), documents (five statuses), historical events, deadlines, fees, TRL/CRL, PCT national phases, intake batches, and removal approvals are separate records. No hard deletion; disposal decisions need approver, reason, evidence, and recoverability.
- Dashboard: upcoming/overdue deadlines, legal status, backlog processing, units, records not reconciled with the IP authority, documents awaiting verification. The demo's `155` backlog denominator is **not verified production data**.
- Backend RBAC roles: Admin, IP Specialist, Leadership, Unit Liaison. Liaison receives tenant/unit-scoped read access only in v1. Authentication/SSO is not yet built; domain-matching alone is not an authorization control.
- Deadline rules are configurable and **must be legally validated** by the responsible IP professionals before production usage; email notifications require a background worker and documented failure handling.
- Future disclosure intake, commercialization/licensing, public catalog, or automatic national IP database synchronization are NOT v1 scope.

## 3. UX direction

Sand & Slate user palette: `#F4F6F8` page, `#FFFFFF` surface, `#E6EBF0` subtle, `#CBD4DE` border, `#243447` primary, `#526071` secondary text, `#354A63` hover, `#9C7E61` accent, `#82664B` dark accent, `#F0E9E1` tint. Tiny shadows. Responsive dashboard with grouped navigation, KPI, deadline list, charts, asset detail, role actions, AI tool link. Animation respects reduced motion, data refresh and accurate values. Use React/Next.js components and backend DTOs; do not paste the single-file demo as production architecture.

## 4. Deployment choices

| Option | Primary use | Conditions |
|---|---|---|
| A: Campus/authorized IT-managed VMs | Preferred for real IP portfolio and unpublished files | Named owner/on-call, segregated app/DB/storage, TLS, secrets, monitoring, restore drills, security review |
| B: Contracted managed/private cloud | Alternative when campus ops capacity is inadequate | Data-location and legal review, export/exit plan, backups independent of vendor, SLA and recurring budget |
| C: Static/synthetic demo | Immediate stakeholder demonstration | No real personal/unpublished IP data; localStorage/JSON export is NOT shared database, backup, or RBAC |

**Reference topology:** Browser → HTTPS reverse proxy → Next.js → FastAPI → private PostgreSQL and private object storage; asynchronous jobs for reminders, audit/metrics/alerts; identity through an approved institutional IdP using OIDC/SAML if offered. AI draft service logically separated; no automatic egress of unpublished source materials.

**Initial sizing assumptions to validate:** app 2 vCPU/4–8GB; DB 2–4 vCPU/8–16GB; file storage 0.5–1TB provisional. Baseline concurrency, actual document sizes, uptime and staffing unknown; do not purchase or promise SLA on these hypotheses.

## 5. Data, backup and recovery

- **Relational records:** PostgreSQL, private network, transaction integrity, migrations, indexes, change logs, logical/file references. Base backup daily; WAL archival / PITR if provisioned and tested. Include schema, jobs and operational configuration recovery.
- **Files:** private S3-compatible / MinIO or approved equivalent; object versioning, checksum and encryption in transit/at rest; immutable/offsite copies under separate admin credentials; signed downloads only for authorized requests. Backup file objects and relational manifests consistently.
- **3-2-1-inspired resilience:** separate principal data from ≥1 independent encrypted offsite backup; ensure backup identities cannot be used by an attacker in the app environment to delete backups. Prevent overwrite where available, monitor success, alert on backup failure.
- **Starting policy for approval:** daily backups, 30 daily + 12 weekly + 12 monthly restore points, quarterly restore drills. Final retention depends on organizational records/security policy.
- **RPO/RTO proposals (NOT SLA):** basic RPO <=24h, RTO <=8h; target PITR RPO <=15min and RTO <=4h only once instrumentation + restore tests prove it. File-object recovery and relational consistency are part of any drill.
- **Restrictions:** no production use of Render Free ephemeral filesystem or Free PostgreSQL as authoritative storage/backup. Offsite data transfers and contracts need legal/privacy review, including Vietnam PDPL Law 91/2025/QH15 and Decree 356/2025/ND-CP where applicable.

**Reference documentation:** PostgreSQL PITR https://www.postgresql.org/docs/current/continuous-archiving.html ; Render Free https://render.com/docs/free and DB backup https://render.com/docs/postgresql-backups ; S3 Object Lock https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html .

## 6. Preserve and reuse AI-IP Phase A

- **A1–A4 4/7 (57.1%) complete:** PR182 and PR183 MERGED_VERIFIED, exact-main CI on `61896c01bb0767e9164b56e5c4a34b7c7bd55167`. Reuse Next.js, FastAPI, DOCX/PDF, synthetic tests, CI gates, custody/source validation and existing offline draft functionality. This status is not a claim of live semantic or production acceptance.
- **A5 Draft PR184:** candidate `00533e2b8d00e6c1960b8829daeef479d4939842` is OPEN/unmerged. Local AC1–AC8, 235 tests and hosted CI PASS reported; Security `REQUEST_CHANGES` for `SEC-A5-01/02/03` (3 blocking Medium) plus 2 nonblocking Low. Fix, independent re-review and exact final-head CI before eligibility. Do not bundle UI work into PR184.
- **A6–A7 pending;** Claims OFF, Provider NOT_RUN, USD 0, Production NOT APPROVED, Render auto-deploy OFF; manual visual QA, BLK-003, EVAL-001 PRODUCT_RUNTIME remain open.

## 7. Phased delivery proposal (new workstream)

1. **P0 decisions & dataset contract:** owner and IT operator; validate asset fields, Excel templates, lifecycle/deadline rules, user scopes, SSO, sample backlog `155`, storage/backup location, budget, RPO/RTO.
2. **P1 Synthetic dashboard integration:** isolated Next.js screens and design tokens, accessible animated KPIs, assets/detail/deadlines, role-aware navigation mock and link to existing AI workspace. Use synthetic fixtures only, independent PR/tests.
3. **P2 Durable storage & RBAC:** schema, APIs, import/validation, RBAC and unit isolation, audit, server-side checks; synthetic integration tests and migration/rollback.
4. **P3 IP operations:** document upload/download, versioning, deadlines configured by IP specialists, reminders, removal approval and restoration; object-storage and backup/restore proof.
5. **P4 UAT + production readiness:** cross-unit/privacy/security tests, signed approval from leadership, operations checklist, backup recovery drill and cost contract. Production launch separately authorized.
6. **P5 Controlled AI integration:** optional link from eligible asset to AI draft; confidentiality/consent and guard before every permitted action, no paid provider without separate budget/authorization.

Each phase needs explicit scope, acceptance criteria and review. Nothing here authorizes A5 waiver, production, new paid service, source admission, Claims enablement, or governance modifications.

## 8. Human decisions required

1. Approve **one hub / two subsystems** product direction and prioritize portfolio MVP.
2. Assign data controller/owner, IP business lead, IT ops, security/legal reviewers, retention authority and on-call.
3. Choose hosting A/B/C and offsite backup site; approve budget only after measured BOM/quotation.
4. Confirm SSO and 4-role matrix, unit scoping and approval/discard workflow.
5. Validate initial dataset, 155-backlog KPI, scan size/growth and Excel source.
6. Validate legal deadlines and document classifications before automated reminders.
7. Approve staged acceptance and separate production gate.

**Deliverable status:** a documentation-only proposal and decision input. No tracked runtime changes, authorization to use real data, or deployment.
