"use client";

import React, { useEffect, useState } from "react";
import {
  acknowledgeCustody,
  artifactDownloadPath,
  bootstrapSession,
  businessArtifactDownloadPath,
  BusinessRenderResult,
  BusinessTemplateLanguage,
  ClassificationLevel,
  commitPrecommit,
  completeLogin,
  CustodyReviewView,
  deleteDocument,
  getCustodyReview,
  getSessionStatus,
  logoutSession,
  PrecommitView,
  PriorArtStatus,
  ProductWebApiError,
  recordDecision,
  renderBusinessDocuments,
  renderCustodyDraft,
  RenderResult,
  savePriorArt,
  SessionState,
  setClassification,
  uploadPrecommitSource,
} from "@/lib/api/productWebPrecommit";

export function ProductWebPrecommitWorkspace() {
  const [session, setSession] = useState<SessionState>({ state: "anonymous" });
  const [view, setView] = useState<PrecommitView | null>(null);
  const [review, setReview] = useState<CustodyReviewView | null>(null);
  const [renderResult, setRenderResult] = useState<RenderResult | null>(null);
  const [businessLang, setBusinessLang] = useState<BusinessTemplateLanguage>("en");
  const [businessResult, setBusinessResult] = useState<BusinessRenderResult | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>("Ready.");
  const [errorMessage, setErrorMessage] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);

  // Form states
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [classification, setClassificationValue] = useState<ClassificationLevel>("CONFIDENTIAL");
  const [searchScope, setSearchScope] = useState<string>("Manual USPTO/Espacenet keyword review");
  const [limitations, setLimitations] = useState<string>("Offline synthetic precommit check; non-exhaustive");
  const [searchTerms, setSearchTerms] = useState<string>("optical calibration OR vibrating membrane");
  const [priorStatus, setPriorStatus] = useState<PriorArtStatus>("INCOMPLETE");
  const [priorReason, setPriorReason] = useState<string>("Initial manual prior-art dossier entry");
  const [decisionReason, setDecisionReason] = useState<string>("Human precommit gate decision");
  const [ackUnverified, setAckUnverified] = useState<boolean>(false);
  const [ackIncomplete, setAckIncomplete] = useState<boolean>(false);
  const [contentAcked, setContentAcked] = useState<boolean>(false);
  const [claimsAcked, setClaimsAcked] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    getSessionStatus()
      .then((next) => {
        if (active) setSession(next);
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMessage(
            err instanceof ProductWebApiError ? `${err.status}: ${err.code}` : "Session check failed",
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusy(true);
    setErrorMessage("");
    try {
      await fn();
      setStatusMessage(label);
    } catch (err) {
      if (err instanceof ProductWebApiError) {
        setErrorMessage(`${err.status}: ${err.code}`);
      } else {
        setErrorMessage("Operation failed");
      }
    } finally {
      setBusy(false);
    }
  };

  const csrf = session.csrf ?? "";

  const handleBootstrap = () =>
    runAction("Pairing requested.", async () => {
      setSession(await bootstrapSession());
    });

  const handleLogin = () =>
    runAction("Authenticated.", async () => {
      setSession(await completeLogin(csrf));
    });

  const handleLogout = () =>
    runAction("Logged out.", async () => {
      setSession(await logoutSession(csrf));
      setView(null);
      setReview(null);
      setRenderResult(null);
      setBusinessResult(null);
      setContentAcked(false);
      setClaimsAcked(false);
    });

  const handleUpload = (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedFile) return;
    void runAction("Source uploaded and prepared (zero C1 calls).", async () => {
      const prepared = await uploadPrecommitSource(selectedFile, csrf);
      setView(prepared);
      setReview(null);
      setRenderResult(null);
      setBusinessResult(null);
      setAckUnverified(false);
      setAckIncomplete(false);
      setContentAcked(false);
      setClaimsAcked(false);
    });
  };

  const handleClassify = (event: React.FormEvent) => {
    event.preventDefault();
    if (!view) return;
    void runAction(`Classification saved (${classification}).`, async () => {
      const updated = await setClassification(view.document, csrf, {
        expected_view_selector: view.view_selector,
        expected_presentation_revision: view.presentation_revision,
        classification,
      });
      setView(updated);
    });
  };

  const handleSavePrior = (event: React.FormEvent) => {
    event.preventDefault();
    if (!view) return;
    void runAction("Manual prior-art dossier saved.", async () => {
      const updated = await savePriorArt(view.document, csrf, {
        expected_view_selector: view.view_selector,
        expected_presentation_revision: view.presentation_revision,
        expected_dossier_revision: view.dossier.revision,
        search_scope: searchScope,
        limitations,
        search_terms: searchTerms,
        status: priorStatus,
        references: [],
        reason: priorReason,
      });
      setView(updated);
    });
  };

  const handleDecision = (choice: "STOP" | "CONTINUE") => {
    if (!view) return;
    const acks: string[] = [];
    if (ackUnverified) acks.push("MANUAL_REFERENCES_UNVERIFIED");
    if (ackIncomplete) acks.push("PRIOR_ART_INCOMPLETE");
    void runAction(`Human decision recorded: ${choice}.`, async () => {
      const updated = await recordDecision(view.document, csrf, {
        expected_view_selector: view.view_selector,
        expected_presentation_revision: view.presentation_revision,
        expected_binding_digest: view.binding_digest,
        choice,
        acknowledged_warnings: acks,
        reason: decisionReason,
      });
      setView(updated);
    });
  };

  const handleCommit = () => {
    if (!view || !view.decision?.selector) return;
    const reqId = `req-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    void runAction("Committed to C1 custody; raw source retired.", async () => {
      await commitPrecommit(view.document, csrf, {
        decision_selector: view.decision!.selector,
        expected_view_selector: view.view_selector,
        expected_presentation_revision: view.presentation_revision,
        expected_binding_digest: view.binding_digest,
        request_id: reqId,
      });
      const rev = await getCustodyReview(view.document);
      setReview(rev);
    });
  };

  const handleAckContent = () => {
    if (!review) return;
    void runAction("Content review acknowledged.", async () => {
      await acknowledgeCustody(review.document, csrf, "ack-content", {
        revision: review.revision,
        view_id: review.view_id,
        acknowledge: true,
      });
      setContentAcked(true);
    });
  };

  const handleAckClaims = () => {
    if (!review) return;
    void runAction("Incomplete Claims notice acknowledged.", async () => {
      await acknowledgeCustody(review.document, csrf, "ack-claims", {
        revision: review.revision,
        view_id: review.view_id,
        acknowledge: true,
      });
      setClaimsAcked(true);
    });
  };

  const handleRender = () => {
    if (!review) return;
    void runAction("Four canonical synthetic draft artifacts rendered.", async () => {
      const res = await renderCustodyDraft(review.document, csrf, {
        revision: review.revision,
        view_id: review.view_id,
      });
      setRenderResult(res);
    });
  };

  const handleRenderBusiness = () => {
    if (!review) return;
    void runAction(`Six business document outputs rendered (${businessLang.toUpperCase()} labels only).`, async () => {
      const res = await renderBusinessDocuments(review.document, csrf, {
        revision: review.revision,
        view_id: review.view_id,
        template_language: businessLang,
      });
      setBusinessResult(res);
    });
  };

  const handleDelete = () => {
    if (!view) return;
    void runAction("Document cancelled and cleaned up.", async () => {
      await deleteDocument(view.document, csrf);
      setView(null);
      setReview(null);
      setRenderResult(null);
      setBusinessResult(null);
      setContentAcked(false);
      setClaimsAcked(false);
    });
  };

  return (
    <main className="mx-auto max-w-4xl space-y-6 p-6 font-sans text-slate-900">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold">Private Precommit Workspace (Synthetic Local Only)</h1>
        <p className="mt-1 text-sm text-slate-600">
          Synthetic draft workflow only. Egress OFF. Claims runtime OFF. Not filing-ready or legal advice.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          <span data-testid="session-state">Session: <strong>{session.state}</strong></span>
          {session.selector && (
            <span data-testid="pairing-selector">Pairing selector: <code>{session.selector}</code></span>
          )}
          <button
            type="button"
            data-testid="btn-pair"
            disabled={busy || session.state === "authenticated"}
            onClick={handleBootstrap}
            className="rounded border border-slate-300 px-3 py-1 disabled:opacity-50"
          >
            Request pairing
          </button>
          <button
            type="button"
            data-testid="btn-login"
            disabled={busy || session.state !== "pending"}
            onClick={handleLogin}
            className="rounded border border-slate-300 px-3 py-1 disabled:opacity-50"
          >
            Complete login
          </button>
          <button
            type="button"
            data-testid="btn-logout"
            disabled={busy || session.state !== "authenticated"}
            onClick={handleLogout}
            className="rounded border border-slate-300 px-3 py-1 disabled:opacity-50"
          >
            Log out
          </button>
        </div>
      </header>

      <div role="status" data-testid="status-banner" className="rounded bg-slate-100 p-3 text-sm">
        {statusMessage}
      </div>
      {errorMessage && (
        <div role="alert" data-testid="error-banner" className="rounded bg-red-50 p-3 text-sm text-red-800">
          {errorMessage}
        </div>
      )}

      {session.state === "authenticated" && (
        <section className="space-y-4 rounded border border-slate-200 p-4">
          <h2 className="text-lg font-medium">1. Upload &amp; Prepare Pinned Source</h2>
          <form onSubmit={handleUpload} className="flex flex-wrap items-center gap-3">
            <input
              type="file"
              data-testid="source-file-input"
              accept=".pdf,.docx"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
            />
            <button
              type="submit"
              data-testid="btn-upload"
              disabled={busy || !selectedFile}
              className="rounded bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-50"
            >
              Upload &amp; Prepare
            </button>
            {view && (
              <button
                type="button"
                data-testid="btn-delete"
                disabled={busy}
                onClick={handleDelete}
                className="rounded border border-red-300 px-3 py-1.5 text-sm text-red-700"
              >
                Cancel &amp; Delete
              </button>
            )}
          </form>

          {view && (
            <div data-testid="source-metadata" className="rounded bg-slate-50 p-3 text-xs space-y-1">
              <div><strong>Filename:</strong> {view.source.filename} ({view.source.media_type}, {view.source.size_bytes} bytes)</div>
              <div><strong>SHA-256:</strong> <code>{view.source.sha256}</code></div>
              <div><strong>Asset Status:</strong> {view.assets.status} | Redraw implemented: {String(view.assets.redraw_implemented)}</div>
              <div><strong>Asset Limitations:</strong> {view.assets.warnings.join(", ") || "None"}</div>
              <div><strong>Commit State:</strong> <span data-testid="commit-state">{view.commit_state}</span> | Presentation rev: {view.presentation_revision}</div>
            </div>
          )}
        </section>
      )}

      {session.state === "authenticated" && view && !review && (
        <>
          <section className="space-y-3 rounded border border-slate-200 p-4">
            <h2 className="text-lg font-medium">2. Confidentiality Classification (Egress OFF)</h2>
            <form onSubmit={handleClassify} className="flex flex-wrap items-center gap-3">
              <select
                data-testid="classification-select"
                value={classification}
                onChange={(e) => setClassificationValue(e.target.value as ClassificationLevel)}
                className="rounded border border-slate-300 px-2 py-1 text-sm"
              >
                <option value="CONFIDENTIAL">CONFIDENTIAL</option>
                <option value="UNPUBLISHED">UNPUBLISHED</option>
                <option value="PUBLIC">PUBLIC</option>
              </select>
              <button
                type="submit"
                data-testid="btn-classify"
                disabled={busy}
                className="rounded bg-slate-900 px-3 py-1 text-sm text-white disabled:opacity-50"
              >
                Save Classification
              </button>
              <span data-testid="current-classification" className="text-sm">
                Current: <strong>{view.classification ?? "UNSET"}</strong>
              </span>
            </form>
          </section>

          <section className="space-y-3 rounded border border-slate-200 p-4">
            <h2 className="text-lg font-medium">3. Manual Prior-Art Dossier</h2>
            <form onSubmit={handleSavePrior} className="space-y-2 text-sm">
              <div>
                <label className="block font-medium">Search Scope</label>
                <input
                  data-testid="prior-scope"
                  value={searchScope}
                  onChange={(e) => setSearchScope(e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1"
                />
              </div>
              <div>
                <label className="block font-medium">Limitations</label>
                <input
                  data-testid="prior-limitations"
                  value={limitations}
                  onChange={(e) => setLimitations(e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1"
                />
              </div>
              <div>
                <label className="block font-medium">Search Terms</label>
                <input
                  data-testid="prior-terms"
                  value={searchTerms}
                  onChange={(e) => setSearchTerms(e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1"
                />
              </div>
              <div className="flex gap-3">
                <select
                  data-testid="prior-status"
                  value={priorStatus}
                  onChange={(e) => setPriorStatus(e.target.value as PriorArtStatus)}
                  className="rounded border border-slate-300 px-2 py-1"
                >
                  <option value="INCOMPLETE">INCOMPLETE</option>
                  <option value="MANUAL_SEARCH_RECORDED">MANUAL_SEARCH_RECORDED</option>
                </select>
                <input
                  data-testid="prior-reason"
                  value={priorReason}
                  onChange={(e) => setPriorReason(e.target.value)}
                  className="flex-1 rounded border border-slate-300 px-2 py-1"
                  placeholder="Reason"
                />
                <button
                  type="submit"
                  data-testid="btn-save-prior"
                  disabled={busy}
                  className="rounded bg-slate-900 px-3 py-1 text-white disabled:opacity-50"
                >
                  Save Dossier
                </button>
              </div>
              <div data-testid="dossier-rev" className="text-xs text-slate-600">
                Dossier revision: {view.dossier.revision} | Warnings: {view.dossier.warnings.join(" | ") || "None"}
              </div>
            </form>
          </section>

          <section className="space-y-3 rounded border border-slate-200 p-4">
            <h2 className="text-lg font-medium">4. Explicit Human Decision &amp; Commit Gate</h2>
            <div className="space-y-2 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  data-testid="chk-unverified"
                  checked={ackUnverified}
                  onChange={(e) => setAckUnverified(e.target.checked)}
                />
                Acknowledge manual references are unverified (no novelty/patentability assessment)
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  data-testid="chk-incomplete"
                  checked={ackIncomplete}
                  onChange={(e) => setAckIncomplete(e.target.checked)}
                />
                Acknowledge Prior Art Search Incomplete warning
              </label>
              <input
                data-testid="decision-reason"
                value={decisionReason}
                onChange={(e) => setDecisionReason(e.target.value)}
                className="w-full rounded border border-slate-300 px-2 py-1"
              />
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  data-testid="btn-stop"
                  disabled={busy}
                  onClick={() => handleDecision("STOP")}
                  className="rounded border border-red-400 px-3 py-1 text-red-700"
                >
                  STOP Drafting
                </button>
                <button
                  type="button"
                  data-testid="btn-continue"
                  disabled={busy}
                  onClick={() => handleDecision("CONTINUE")}
                  className="rounded bg-emerald-700 px-3 py-1 text-white disabled:opacity-50"
                >
                  Record CONTINUE Decision
                </button>
                <button
                  type="button"
                  data-testid="btn-commit"
                  disabled={busy || view.decision?.choice !== "CONTINUE"}
                  onClick={handleCommit}
                  className="rounded bg-blue-700 px-4 py-1 text-white disabled:opacity-50"
                >
                  Commit to C1 Custody
                </button>
              </div>
              <div data-testid="decision-state" className="text-xs text-slate-600">
                Latest decision: {view.dossier.latest_decision ?? "NONE"}
              </div>
            </div>
          </section>
        </>
      )}

      {session.state === "authenticated" && review && (
        <section data-testid="custody-review-section" className="space-y-3 rounded border border-slate-200 p-4">
          <h2 className="text-lg font-medium">5. Post-C1 Seven-Original Read-Only Review &amp; Export</h2>
          <p className="text-xs text-slate-600">
            Custody revision {review.revision} | Originals ({Object.keys(review.originals).length}):{" "}
            {Object.keys(review.originals).join(", ")} | Synthetic draft (NOT filing-ready; Claims incomplete).
          </p>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              data-testid="btn-ack-content"
              disabled={busy || contentAcked}
              onClick={handleAckContent}
              className="rounded bg-slate-900 px-3 py-1 text-sm text-white disabled:opacity-50"
            >
              Acknowledge Content Review
            </button>
            <button
              type="button"
              data-testid="btn-ack-claims"
              disabled={busy || !contentAcked || claimsAcked}
              onClick={handleAckClaims}
              className="rounded bg-slate-900 px-3 py-1 text-sm text-white disabled:opacity-50"
            >
              Acknowledge Claims Incomplete
            </button>
            <button
              type="button"
              data-testid="btn-render"
              disabled={busy || !contentAcked || !claimsAcked}
              onClick={handleRender}
              className="rounded bg-blue-700 px-3 py-1 text-sm text-white disabled:opacity-50"
            >
              Render 4 Canonical Artifacts
            </button>
          </div>
          {renderResult && (
            <ul data-testid="artifact-list" className="space-y-1 text-sm">
              {renderResult.artifacts.map((art) => (
                <li key={art.filename}>
                  <a
                    data-testid={`download-${art.filename}`}
                    href={artifactDownloadPath(renderResult.document, renderResult.revision, art.filename)}
                    download={art.filename}
                    className="text-blue-700 underline"
                  >
                    {art.filename}
                  </a>{" "}
                  ({art.media_type}, {art.size_bytes} bytes, sha256: <code>{art.sha256.slice(0, 12)}...</code>)
                </li>
              ))}
            </ul>
          )}

          <div className="mt-4 space-y-3 border-t border-slate-200 pt-4">
            <h3 className="text-base font-medium">Business Document Outputs (3 Types &times; DOCX/PDF)</h3>
            <p className="text-xs text-slate-600">
              EN/VI selects template labels only; source technical prose is unchanged and not automatically translated.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <select
                data-testid="business-lang-select"
                value={businessLang}
                onChange={(e) => {
                  setBusinessLang(e.target.value as BusinessTemplateLanguage);
                  setBusinessResult(null);
                }}
                className="rounded border border-slate-300 px-2 py-1 text-sm"
              >
                <option value="en">EN (English template labels only)</option>
                <option value="vi">VI (Vietnamese template labels only)</option>
              </select>
              <button
                type="button"
                data-testid="btn-render-business"
                disabled={busy || !contentAcked || (review.claims_review_required && !claimsAcked)}
                onClick={handleRenderBusiness}
                className="rounded bg-indigo-700 px-3 py-1 text-sm text-white disabled:opacity-50"
              >
                Render 6 Business Outputs
              </button>
            </div>
            {businessResult && businessResult.revision === review.revision && (
              <div className="space-y-2">
                <div data-testid="business-limitations" className="rounded bg-amber-50 p-3 text-xs text-amber-900 space-y-1">
                  <div><strong>Status:</strong> DRAFT — HUMAN REVIEW REQUIRED (Not filing-ready)</div>
                  <div><strong>Template Language:</strong> {businessResult.template_language.toUpperCase()} | <strong>Translation:</strong> {businessResult.translation_status}</div>
                  <div><strong>Missing Information Items:</strong> {businessResult.missing_information_count} | <strong>Claims:</strong> {businessResult.claims_review_required ? "INCOMPLETE (runtime OFF)" : "PRESENT"}</div>
                  <div>
                    <strong>Prior Art:</strong> {businessResult.prior_art} — {businessResult.prior_art_limitation_notice}
                    {businessResult.prior_art_dossier_recorded && (
                      <span> (Precommit manual dossier rev {businessResult.prior_art_dossier_revision} is recorded separately and not consumed by the business renderer.)</span>
                    )}
                  </div>
                  <div><strong>Figure Fidelity:</strong> {businessResult.figure_fidelity}</div>
                </div>
                <ul data-testid="business-artifact-list" className="space-y-1 text-sm">
                  {businessResult.artifacts.map((art) => (
                    <li key={art.filename}>
                      <a
                        data-testid={`download-business-${art.filename}`}
                        href={businessArtifactDownloadPath(
                          businessResult.document,
                          businessResult.revision,
                          businessResult.template_language,
                          art.filename,
                        )}
                        download={art.filename}
                        className="text-indigo-700 underline"
                      >
                        {art.filename}
                      </a>{" "}
                      ({art.media_type}, {art.size_bytes} bytes, sha256: <code>{art.sha256.slice(0, 12)}...</code>)
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>
      )}
    </main>
  );
}
