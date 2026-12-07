/**
 * Typed client for the private P0-WEB-PRECOMMIT-001 namespace (/api/product-web/v1).
 * Uses paired same-origin session cookies and CSRF headers only; no second pipeline.
 */

const PREFIX = "/api/product-web/v1";

export type SessionState = {
  state: "anonymous" | "pending" | "authenticated";
  csrf?: string;
  selector?: string;
  expires_in?: number;
};

export type ClassificationLevel = "PUBLIC" | "CONFIDENTIAL" | "UNPUBLISHED";
export type PriorArtStatus = "INCOMPLETE" | "MANUAL_SEARCH_RECORDED";
export type DecisionChoice = "STOP" | "CONTINUE";

export type PriorArtReferenceInput = {
  reference_id: string;
  kind: "PATENT" | "NON_PATENT";
  citation: string;
  source: string;
  retrieved_on: string;
  source_url?: string;
  relevant_passage?: string;
  similarities?: string;
  differences?: string;
};

export type PrecommitAssetSummary = {
  contract_version: string;
  document_id: string;
  source_sha256: string;
  status: string;
  redraw_implemented: boolean;
  warnings: string[];
  asset_count: number;
  assets: Array<{
    media_member: string;
    sha256: string;
    format_hint: string;
    locator_count: number;
    status: string;
    byte_validation: string;
  }>;
  caption_count: number;
  text_reference_count: number;
  table_count: number;
};

export type PrecommitView = {
  contract_version: string;
  document: string;
  view_selector: string;
  presentation_revision: number;
  binding_digest: string;
  source: {
    filename: string;
    media_type: string;
    size_bytes: number;
    sha256: string;
    page_count: number | null;
    ttl_seconds: number;
  };
  classification: ClassificationLevel | null;
  egress_enabled: boolean;
  dossier: {
    revision: number;
    digest: string | null;
    content: Record<string, unknown> | null;
    latest_decision: DecisionChoice | null;
    latest_decision_sequence: number;
    required_warning_codes: string[];
    warnings: string[];
  };
  assets: PrecommitAssetSummary;
  decision: {
    selector: string;
    choice: DecisionChoice;
    consumed: boolean;
    acknowledged_warnings: string[];
  } | null;
  decision_selector?: string | null;
  commit_state: string;
  custody_revision?: number;
  synthetic_draft: boolean;
  filing_ready: boolean;
  claims_runtime_enabled: boolean;
};

export type CommitResult = {
  document: string;
  revision: number;
  state: string;
  commit_state: string;
  request_id: string;
  synthetic_draft: boolean;
  filing_ready: boolean;
  claims_runtime_enabled: boolean;
};

export type CustodyReviewView = {
  document: string;
  revision: number;
  state: string;
  view_id: string;
  originals: Record<string, unknown>;
  claims_review_required: boolean;
  synthetic_draft: boolean;
  filing_ready: boolean;
  claims_runtime_enabled: boolean;
};

export type RenderResult = {
  document: string;
  revision: number;
  state: string;
  artifacts: Array<{
    filename: string;
    media_type: string;
    size_bytes: number;
    sha256: string;
  }>;
  synthetic_draft: boolean;
  filing_ready: boolean;
  claims_runtime_enabled: boolean;
};

export type BusinessTemplateLanguage = "en" | "vi";

export type BusinessRenderResult = {
  document: string;
  revision: number;
  state: string;
  template_language: BusinessTemplateLanguage;
  translation_status: string;
  prior_art: string;
  prior_art_dossier_recorded: boolean;
  prior_art_dossier_revision: number;
  prior_art_limitation_notice: string;
  figure_fidelity: string;
  claims_review_required: boolean;
  missing_information_count: number;
  artifacts: Array<{
    filename: string;
    media_type: string;
    size_bytes: number;
    sha256: string;
  }>;
  synthetic_draft: boolean;
  filing_ready: boolean;
  claims_runtime_enabled: boolean;
};

export class ProductWebApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string) {
    super(code);
    this.status = status;
    this.code = code;
  }
}

async function parseResponse<T>(response: Response): Promise<T> {
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    throw new ProductWebApiError(response.status, "invalid_response");
  }
  if (!response.ok) {
    const err = (payload as { error?: { code?: string } } | null)?.error?.code ?? "request_rejected";
    throw new ProductWebApiError(response.status, err);
  }
  return payload as T;
}

export async function getSessionStatus(): Promise<SessionState> {
  const res = await fetch(`${PREFIX}/session`, {
    method: "GET",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<SessionState>(res);
}

export async function bootstrapSession(): Promise<SessionState> {
  const res = await fetch(`${PREFIX}/session/bootstrap`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-Bootstrap": "1" },
    body: "{}",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<SessionState>(res);
}

export async function completeLogin(csrf: string): Promise<SessionState> {
  const res = await fetch(`${PREFIX}/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: "{}",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<SessionState>(res);
}

export async function logoutSession(csrf: string): Promise<SessionState> {
  const res = await fetch(`${PREFIX}/session`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: "{}",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<SessionState>(res);
}

export async function uploadPrecommitSource(file: File, csrf: string): Promise<PrecommitView> {
  const bytes = await file.arrayBuffer();
  const mediaType =
    file.type ||
    (file.name.toLowerCase().endsWith(".pdf")
      ? "application/pdf"
      : "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
  const res = await fetch(`${PREFIX}/documents/precommit`, {
    method: "POST",
    headers: {
      "Content-Type": mediaType,
      "X-AIIP-Filename": file.name,
      "X-AIIP-CSRF": csrf,
    },
    body: bytes,
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<PrecommitView>(res);
}

export async function getPrecommitView(selector: string): Promise<PrecommitView> {
  const res = await fetch(`${PREFIX}/documents/${selector}/precommit`, {
    method: "GET",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<PrecommitView>(res);
}

export async function setClassification(
  selector: string,
  csrf: string,
  body: {
    expected_view_selector: string;
    expected_presentation_revision: number;
    classification: ClassificationLevel;
  },
): Promise<PrecommitView> {
  const res = await fetch(`${PREFIX}/documents/${selector}/classification`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<PrecommitView>(res);
}

export async function savePriorArt(
  selector: string,
  csrf: string,
  body: {
    expected_view_selector: string;
    expected_presentation_revision: number;
    expected_dossier_revision: number;
    search_scope: string;
    limitations: string;
    search_terms: string;
    status: PriorArtStatus;
    references: PriorArtReferenceInput[];
    reason: string;
  },
): Promise<PrecommitView> {
  const res = await fetch(`${PREFIX}/documents/${selector}/prior`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<PrecommitView>(res);
}

export async function recordDecision(
  selector: string,
  csrf: string,
  body: {
    expected_view_selector: string;
    expected_presentation_revision: number;
    expected_binding_digest: string;
    choice: DecisionChoice;
    acknowledged_warnings: string[];
    reason: string;
  },
): Promise<PrecommitView> {
  const res = await fetch(`${PREFIX}/documents/${selector}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<PrecommitView>(res);
}

export async function commitPrecommit(
  selector: string,
  csrf: string,
  body: {
    decision_selector: string;
    expected_view_selector: string;
    expected_presentation_revision: number;
    expected_binding_digest: string;
    request_id: string;
  },
): Promise<CommitResult> {
  const res = await fetch(`${PREFIX}/documents/${selector}/commit`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<CommitResult>(res);
}

export async function getCustodyReview(selector: string): Promise<CustodyReviewView> {
  const res = await fetch(`${PREFIX}/documents/${selector}/review`, {
    method: "GET",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<CustodyReviewView>(res);
}

export async function acknowledgeCustody(
  selector: string,
  csrf: string,
  action: "ack-content" | "ack-claims",
  body: { revision: number; view_id: string; acknowledge: true },
): Promise<{ document: string; revision: number; state: string }> {
  const res = await fetch(`${PREFIX}/documents/${selector}/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse(res);
}

export async function renderCustodyDraft(
  selector: string,
  csrf: string,
  body: { revision: number; view_id: string },
): Promise<RenderResult> {
  const res = await fetch(`${PREFIX}/documents/${selector}/render`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<RenderResult>(res);
}

export async function renderBusinessDocuments(
  selector: string,
  csrf: string,
  body: { revision: number; view_id: string; template_language: BusinessTemplateLanguage },
): Promise<BusinessRenderResult> {
  const res = await fetch(`${PREFIX}/documents/${selector}/render-business`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse<BusinessRenderResult>(res);
}

export async function deleteDocument(selector: string, csrf: string): Promise<{ state: string }> {
  const res = await fetch(`${PREFIX}/documents/${selector}`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json", "X-AIIP-CSRF": csrf },
    body: "{}",
    credentials: "same-origin",
    cache: "no-store",
  });
  return parseResponse(res);
}

export function artifactDownloadPath(selector: string, revision: number, filename: string): string {
  return `${PREFIX}/documents/${selector}/revisions/${revision}/artifacts/${filename}`;
}

export function businessArtifactDownloadPath(
  selector: string,
  revision: number,
  templateLanguage: BusinessTemplateLanguage,
  filename: string,
): string {
  return `${PREFIX}/documents/${selector}/revisions/${revision}/business/${templateLanguage}/artifacts/${filename}`;
}
