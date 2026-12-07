import { test, expect, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import https from "node:https";
import os from "node:os";
import path from "node:path";

const repo = path.resolve(__dirname, "../..");
const python =
  process.env.PLAYWRIGHT_PYTHON ??
  path.join(repo, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const origin = "https://localhost:3443";
const sessionEndpoint = "/api/product-web/v1/session";
const docsBase = "/api/product-web/v1/documents";
const canonicalArtifacts = [
  "B2_REFERENCE_PREVIEW.pdf",
  "B2_REFERENCE_PREVIEW.docx",
  "USPTO_APPLICATION_DRAFT.pdf",
  "USPTO_APPLICATION_DRAFT.docx",
] as const;

const syntheticFixtures = [
  {
    name: "controller.pdf",
    relativePath: "tests/fixtures/product-synthetic/v1.0.0/controller.pdf",
    expectedLimitation: "PDF_IMAGE_EXTRACTION_NOT_IMPLEMENTED",
  },
  {
    name: "research-b.docx",
    relativePath: "tests/fixtures/api-ready/v1.0.0/research-b.docx",
    expectedLimitation: "REDRAW_NOT_IMPLEMENTED",
  },
] as const;

let root: string;
let host: ChildProcess;
let stateDir: string;
let configPath: string;
let config: { proxy: string; port: number; control_key: string };
let unexpectedBrowserEgress = 0;
let hostLogs = "";
let hostLogOverflow = false;
const syntheticCredential = "PRECOMMIT_SYNTHETIC_PARENT_CREDENTIAL";

function control(action: string, selector?: string) {
  return spawnSync(
    python,
    ["-m", "backend.app.services.product_web_host_control", action, "--", configPath, ...(selector ? [selector] : [])],
    {
      cwd: repo,
      encoding: "utf8",
      windowsHide: true,
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
    },
  );
}

function wire(tls: boolean, requestPath: string, headers: Record<string, string> = {}, method = "GET") {
  return new Promise<{ status: number; body: string }>((resolve, reject) => {
    const request = (tls ? https : http).request(
      {
        hostname: "127.0.0.1",
        port: tls ? 3443 : config.port,
        path: requestPath,
        headers,
        method,
        rejectUnauthorized: false,
        servername: "localhost",
      },
      (response) => {
        let body = "";
        response.on("data", (chunk) => {
          body += chunk;
        });
        response.on("end", () => resolve({ status: response.statusCode ?? 0, body }));
      },
    );
    request.setTimeout(3000, () => request.destroy(new Error("local deadline")));
    request.on("error", reject);
    request.end(method === "GET" ? undefined : "{}");
  });
}

async function createPinnedContext(browser: Browser): Promise<BrowserContext> {
  const ctx = await browser.newContext({
    baseURL: origin,
    ignoreHTTPSErrors: true,
    acceptDownloads: true,
  });
  await ctx.route("**/*", (route) => {
    if (new URL(route.request().url()).origin === origin) return route.continue();
    unexpectedBrowserEgress += 1;
    return route.abort();
  });
  return ctx;
}

async function startPrecommitHost() {
  host = spawn(
    python,
    ["tests/e2e/product_web_host.py", "--root", root, "--synthetic", "--precommit", "--publication-barrier"],
    {
      cwd: repo,
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
      env: {
        ...process.env,
        PYTHONDONTWRITEBYTECODE: "1",
        PYTHONUNBUFFERED: "1",
        AWS_SECRET_ACCESS_KEY: syntheticCredential,
        GITHUB_TOKEN: syntheticCredential,
        ANTHROPIC_API_KEY: syntheticCredential,
        NODE_OPTIONS: "--precommit-forbidden-option",
        NODE_ENV: "production",
      },
    },
  );
  for (const stream of [host.stdout, host.stderr]) {
    stream?.on("data", (part) => {
      hostLogs += part.toString();
      if (hostLogs.length > 65536) {
        hostLogOverflow = true;
        hostLogs = hostLogs.slice(-65536);
      }
    });
  }
  const deadline = Date.now() + 90_000;
  let ready = false;
  while (Date.now() < deadline && host.exitCode === null) {
    try {
      const res = await wire(true, "/product-web/workspace", { Host: "localhost:3443" });
      if (res.status === 200) {
        ready = true;
        break;
      }
    } catch {
      /* bounded wait for private TLS host */
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  expect(ready, "private local TLS precommit host must become available").toBe(true);
  const stateRoot = path.join(root, "state");
  const entries = fs.readdirSync(stateRoot).filter((name) => name.startsWith("s1-"));
  expect(entries).toHaveLength(1);
  stateDir = path.join(stateRoot, entries[0]);
  configPath = path.join(stateDir, "host.json");
  config = {
    ...JSON.parse(fs.readFileSync(configPath, "utf8")),
    ...JSON.parse(fs.readFileSync(path.join(stateDir, "proxy.json"), "utf8")),
  };
}

async function pairWorkspace(ctx: BrowserContext): Promise<Page> {
  const page = await ctx.newPage();
  await Promise.all([
    page.waitForResponse((res) => res.url().endsWith(sessionEndpoint) && res.request().method() === "GET"),
    page.goto("/product-web/workspace"),
  ]);
  await expect(page.getByRole("heading", { name: /Private Precommit Workspace/i })).toBeVisible();
  await expect(page.getByTestId("session-state")).toContainText("anonymous");
  await page.getByTestId("btn-pair").click();
  await expect(page.getByTestId("session-state")).toContainText("pending");
  const selector = (await page.getByTestId("pairing-selector").locator("code").innerText()).trim();
  expect(selector.length).toBeGreaterThan(0);
  expect(control("approve", selector).status).toBe(0);
  await page.getByTestId("btn-login").click();
  await expect(page.getByTestId("session-state")).toContainText("authenticated");
  return page;
}

function listRawUploads(docSelector: string): string[] {
  const uploadsDir = path.join(stateDir, "s2", docSelector, "uploads");
  if (!fs.existsSync(uploadsDir)) return [];
  return fs.readdirSync(uploadsDir);
}

test.describe.serial("P0-WEB-PRECOMMIT-001 Canonical Browser Acceptance (A10, A12, A13)", () => {
  test.beforeAll(async () => {
    test.setTimeout(120_000);
    root = fs.mkdtempSync(path.join(os.tmpdir(), "aiip-precommit-browser-"));
    await startPrecommitHost();
  });

  test.afterAll(async () => {
    if (configPath && host?.exitCode === null) {
      expect(control("shutdown").status).toBe(0);
    }
    if (host) {
      await expect.poll(() => host.exitCode, { timeout: 20_000 }).not.toBeNull();
      expect(host.exitCode).toBe(0);
    }
    expect(unexpectedBrowserEgress).toBe(0);
    expect(hostLogOverflow).toBe(false);
    expect(hostLogs.includes(syntheticCredential)).toBe(false);
    if (config) {
      expect(hostLogs.includes(config.proxy) || hostLogs.includes(config.control_key)).toBe(false);
    }
    if (root) {
      const providerPath = path.join(root, "provider.json");
      expect(fs.existsSync(providerPath)).toBe(true);
      const counts = JSON.parse(fs.readFileSync(providerPath, "utf8"));
      expect(counts.unexpected_provider_client_attempts).toBe(0);
      expect(counts.provider_api_requests).toBe(0);
      expect(counts.unexpected_egress_attempts).toBe(0);
      expect(counts.negative_tripwire_blocked_attempts).toBe(0);
      expect(fs.readdirSync(path.join(root, "state"))).toEqual([]);
      const evidenceDir = path.join(repo, "frontend/test-results");
      fs.mkdirSync(evidenceDir, { recursive: true });
      fs.writeFileSync(
        path.join(evidenceDir, "product-web-precommit-security.json"),
        JSON.stringify({
          platform: process.platform,
          ...counts,
          unexpected_browser_egress: unexpectedBrowserEgress,
          owned_state_cleanup: true,
          private_values_absent_from_logs: true,
        }),
      );
      const resolved = path.resolve(root);
      expect(path.dirname(resolved)).toBe(path.resolve(os.tmpdir()));
      expect(path.basename(resolved).startsWith("aiip-precommit-browser-")).toBe(true);
      fs.rmSync(resolved, { recursive: true, force: true });
    }
  });

  for (const fixture of syntheticFixtures) {
    test(`A12 + A13: full interactive precommit, C1 commit, 7-original review & 4 verified downloads (${fixture.name})`, async ({
      browser,
    }) => {
      test.setTimeout(240_000);
      const ctx = await createPinnedContext(browser);
      try {
        // Unauthorized route exposure must fail closed with 404.
        const unexposed = await wire(true, "/", { Host: "localhost:3443" });
        expect(unexposed.status).toBe(404);
        const unexposedSub = await wire(true, "/product-web/other", { Host: "localhost:3443" });
        expect(unexposedSub.status).toBe(404);

        const page = await pairWorkspace(ctx);

        // Legacy eager POST /documents must be denied with 409 precommit_required.
        const sessHeaders = { Origin: origin, "Sec-Fetch-Site": "same-origin" };
        const csrf = (await (await ctx.request.get(sessionEndpoint, { headers: sessHeaders })).json()).csrf as string;
        const fixtureAbsPath = path.join(repo, fixture.relativePath);
        const fixtureBytes = fs.readFileSync(fixtureAbsPath);
        const expectedSha256 = createHash("sha256").update(fixtureBytes).digest("hex");
        const eagerDenied = await ctx.request.post(docsBase, {
          data: fixtureBytes,
          headers: {
            ...sessHeaders,
            "X-AIIP-CSRF": csrf,
            "Content-Type": fixture.name.endsWith(".pdf")
              ? "application/pdf"
              : "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "X-AIIP-Filename": fixture.name,
          },
        });
        expect(eagerDenied.status()).toBe(409);
        expect(await eagerDenied.json()).toEqual({ error: { code: "precommit_required" } });

        // A12: Upload pinned source through visible browser form controls.
        const uploadRespPromise = page.waitForResponse(
          (res) => res.url().endsWith(`${docsBase}/precommit`) && res.request().method() === "POST",
        );
        await page.getByTestId("source-file-input").setInputFiles(fixtureAbsPath);
        await page.getByTestId("btn-upload").click();
        const uploadResp = await uploadRespPromise;
        expect(uploadResp.status()).toBe(201);
        const preparedView = await uploadResp.json();
        const docSelector = preparedView.document as string;
        expect(docSelector).toMatch(/^[0-9a-f]{32}$/);

        await expect(page.getByTestId("source-metadata")).toContainText(fixture.name);
        await expect(page.getByTestId("source-metadata")).toContainText(expectedSha256);
        await expect(page.getByTestId("source-metadata")).toContainText("Redraw implemented: false");
        await expect(page.getByTestId("source-metadata")).toContainText(fixture.expectedLimitation);
        await expect(page.getByTestId("commit-state")).toHaveText("PREPARED");
        expect(listRawUploads(docSelector).length).toBe(1);

        // Save classification via visible UI controls.
        await page.getByTestId("classification-select").selectOption("CONFIDENTIAL");
        await page.getByTestId("btn-classify").click();
        await expect(page.getByTestId("current-classification")).toContainText("CONFIDENTIAL");

        // Save manual prior-art dossier via visible UI controls.
        await page.getByTestId("prior-scope").fill("Manual USPTO/Espacenet keyword check");
        await page.getByTestId("prior-limitations").fill("Offline synthetic browser acceptance; non-exhaustive");
        await page.getByTestId("prior-terms").fill("optical calibration OR vibrating membrane");
        await page.getByTestId("prior-status").selectOption("INCOMPLETE");
        await page.getByTestId("prior-reason").fill(`Browser E2E dossier for ${fixture.name}`);
        await page.getByTestId("btn-save-prior").click();
        await expect(page.getByTestId("dossier-rev")).toContainText("Dossier revision: 1");

        // Record explicit CONTINUE decision with required warning acknowledgments.
        await page.getByTestId("chk-unverified").check();
        await page.getByTestId("chk-incomplete").check();
        await page.getByTestId("decision-reason").fill(`Explicit CONTINUE for ${fixture.name}`);
        await page.getByTestId("btn-continue").click();
        await expect(page.getByTestId("decision-state")).toContainText("Latest decision: CONTINUE");
        await expect(page.getByTestId("btn-commit")).toBeEnabled();

        // Commit to C1 custody via visible button.
        await page.getByTestId("btn-commit").click();

        // A13: Verify post-C1 seven-original review, raw source absence, separate acks, render & 4 downloads.
        await expect(page.getByTestId("custody-review-section")).toBeVisible({ timeout: 120_000 });
        await expect(page.getByTestId("custody-review-section")).toContainText("Custody revision 1");
        await expect(page.getByTestId("custody-review-section")).toContainText("Originals (7):");
        await expect(page.getByTestId("custody-review-section")).toContainText(
          "Synthetic draft (NOT filing-ready; Claims incomplete)",
        );

        // Raw source file must be retired and deleted on disk after C1 commit.
        expect(listRawUploads(docSelector)).toEqual([]);

        // Separate required acknowledgments before render.
        await expect(page.getByTestId("btn-ack-claims")).toBeDisabled();
        await expect(page.getByTestId("btn-render")).toBeDisabled();
        await page.getByTestId("btn-ack-content").click();
        await expect(page.getByTestId("btn-ack-claims")).toBeEnabled();
        await page.getByTestId("btn-ack-claims").click();
        await expect(page.getByTestId("btn-render")).toBeEnabled();

        // Render 4 canonical artifacts.
        const renderRespPromise = page.waitForResponse(
          (res) => res.url().endsWith(`${docsBase}/${docSelector}/render`) && res.request().method() === "POST",
        );
        await page.getByTestId("btn-render").click();
        const renderResp = await renderRespPromise;
        expect(renderResp.status()).toBe(200);
        const renderPayload = await renderResp.json();
        expect(renderPayload.artifacts.map((a: { filename: string }) => a.filename)).toEqual([...canonicalArtifacts]);
        await expect(page.getByTestId("artifact-list")).toBeVisible();

        // Download and verify all 4 canonical artifacts via actual browser download links.
        for (const artifact of renderPayload.artifacts as Array<{ filename: string; sha256: string; size_bytes: number }>) {
          const [download] = await Promise.all([
            page.waitForEvent("download"),
            page.getByTestId(`download-${artifact.filename}`).click(),
          ]);
          expect(download.suggestedFilename()).toBe(artifact.filename);
          const downloadedPath = await download.path();
          expect(downloadedPath).toBeTruthy();
          const downloadedBytes = fs.readFileSync(downloadedPath!);
          expect(downloadedBytes.length).toBe(artifact.size_bytes);
          expect(createHash("sha256").update(downloadedBytes).digest("hex")).toBe(artifact.sha256);
          if (artifact.filename.endsWith(".pdf")) {
            expect(downloadedBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
          } else {
            expect(downloadedBytes.subarray(0, 4).equals(Buffer.from([0x50, 0x4b, 0x03, 0x04]))).toBe(true);
          }
        }

        // Clean logout via visible button.
        await page.getByTestId("btn-logout").click();
        await expect(page.getByTestId("session-state")).toContainText("anonymous");
      } finally {
        await ctx.close();
      }
    });
  }

  test("A10: held Node transport handoff denies buffered precommit publication after reclassify, STOP, logout and expiry", async ({
    browser,
  }) => {
    test.setTimeout(240_000);
    const heldPath = path.join(root, "publication-held.json");
    const armPath = path.join(root, "publication-arm.json");
    const releasePath = path.join(root, "publication-release");
    const clockOffsetPath = path.join(root, "clock-offset");
    const cases: Array<Record<string, unknown>> = [];

    for (const mode of ["reclassify", "stop", "logout", "expiry"] as const) {
      const ctx = await createPinnedContext(browser);
      try {
        const page = await pairWorkspace(ctx);
        const fixtureAbsPath = path.join(repo, syntheticFixtures[0].relativePath);
        const uploadRespPromise = page.waitForResponse(
          (res) => res.url().endsWith(`${docsBase}/precommit`) && res.request().method() === "POST",
        );
        await page.getByTestId("source-file-input").setInputFiles(fixtureAbsPath);
        await page.getByTestId("btn-upload").click();
        const uploadResp = await uploadRespPromise;
        expect(uploadResp.status()).toBe(201);
        const docSelector = (await uploadResp.json()).document as string;

        await page.getByTestId("classification-select").selectOption("CONFIDENTIAL");
        await page.getByTestId("btn-classify").click();
        await expect(page.getByTestId("current-classification")).toContainText("CONFIDENTIAL");

        await page.getByTestId("btn-save-prior").click();
        await expect(page.getByTestId("dossier-rev")).toContainText("Dossier revision: 1");

        await page.getByTestId("chk-unverified").check();
        await page.getByTestId("chk-incomplete").check();
        await page.getByTestId("btn-continue").click();
        await expect(page.getByTestId("decision-state")).toContainText("Latest decision: CONTINUE");

        const target = `${docsBase}/${docSelector}/precommit`;
        if (fs.existsSync(heldPath)) fs.unlinkSync(heldPath);
        if (fs.existsSync(releasePath)) fs.unlinkSync(releasePath);
        fs.writeFileSync(armPath, JSON.stringify({ target }));

        let settled = false;
        const pending = page
          .evaluate(async (url) => {
            const response = await fetch(url, { credentials: "same-origin", cache: "no-store" });
            return {
              status: response.status,
              text: await response.text(),
              receipt: response.headers.get("x-aiip-publication"),
            };
          }, target)
          .then((result) => {
            settled = true;
            return result;
          });

        await expect.poll(() => fs.existsSync(heldPath), { timeout: 15_000 }).toBe(true);
        const heldMeta = JSON.parse(fs.readFileSync(heldPath, "utf8"));
        expect(heldMeta).toMatchObject({ status: 200, complete: true, has_receipt: true });
        expect(settled).toBe(false);

        // Execute invalidation and await completion BEFORE releasing the transport handoff barrier.
        if (mode === "reclassify") {
          const respPromise = page.waitForResponse(
            (res) => res.url().endsWith(`${docsBase}/${docSelector}/classification`) && res.request().method() === "POST",
          );
          await page.getByTestId("classification-select").selectOption("UNPUBLISHED");
          await page.getByTestId("btn-classify").click();
          expect((await respPromise).status()).toBe(200);
        } else if (mode === "stop") {
          const respPromise = page.waitForResponse(
            (res) => res.url().endsWith(`${docsBase}/${docSelector}/decision`) && res.request().method() === "POST",
          );
          await page.getByTestId("btn-stop").click();
          expect((await respPromise).status()).toBe(200);
        } else if (mode === "logout") {
          const respPromise = page.waitForResponse(
            (res) => res.url().endsWith(sessionEndpoint) && res.request().method() === "DELETE",
          );
          await page.getByTestId("btn-logout").click();
          expect((await respPromise).status()).toBe(200);
        } else {
          fs.writeFileSync(clockOffsetPath, "1801");
          const check = await ctx.request.get(sessionEndpoint, {
            headers: { Origin: origin, "Sec-Fetch-Site": "same-origin" },
          });
          expect((await check.json()).state).toBe("anonymous");
        }

        expect(settled).toBe(false);
        fs.writeFileSync(releasePath, "1");
        const denied = await pending;
        expect(denied.status).toBe(401);
        expect(JSON.parse(denied.text)).toEqual({ error: { code: "authority_revoked" } });
        expect(denied.receipt).toBeNull();

        cases.push({
          mode,
          upstream_complete: true,
          buffered_bytes: heldMeta.bytes,
          invalidation_completed_before_release: true,
          browser_status: denied.status,
          protected_bytes_published: 0,
        });

        if (mode === "reclassify" || mode === "stop") {
          await page.getByTestId("btn-logout").click();
          await expect(page.getByTestId("session-state")).toContainText("anonymous");
        }
        if (mode === "expiry" && fs.existsSync(clockOffsetPath)) {
          fs.unlinkSync(clockOffsetPath);
        }
      } finally {
        await ctx.close();
      }
    }

    const evidenceDir = path.join(repo, "frontend/test-results");
    fs.mkdirSync(evidenceDir, { recursive: true });
    fs.writeFileSync(
      path.join(evidenceDir, "product-web-precommit-a10.json"),
      JSON.stringify({ platform: process.platform, cases }),
    );
  });

  const businessArtifacts = [
    "PATENT_DRAFT.pdf",
    "PATENT_DRAFT.docx",
    "ANNOTATED_DRAFT.pdf",
    "ANNOTATED_DRAFT.docx",
    "ANALYSIS_REPORT.pdf",
    "ANALYSIS_REPORT.docx",
  ] as const;

  for (const fixture of syntheticFixtures) {
    test(`P0-OUTPUT: six business outputs (EN & VI), four canonical exports preserved, and negative authority checks (${fixture.name})`, async ({
      browser,
    }) => {
      test.setTimeout(240_000);
      const ctx = await createPinnedContext(browser);
      try {
        const page = await pairWorkspace(ctx);
        const fixtureAbsPath = path.join(repo, fixture.relativePath);
        const uploadRespPromise = page.waitForResponse(
          (res) => res.url().endsWith(`${docsBase}/precommit`) && res.request().method() === "POST",
        );
        await page.getByTestId("source-file-input").setInputFiles(fixtureAbsPath);
        await page.getByTestId("btn-upload").click();
        const uploadResp = await uploadRespPromise;
        expect(uploadResp.status()).toBe(201);
        const docSelector = (await uploadResp.json()).document as string;

        await page.getByTestId("classification-select").selectOption("CONFIDENTIAL");
        await page.getByTestId("btn-classify").click();
        await expect(page.getByTestId("current-classification")).toContainText("CONFIDENTIAL");

        await page.getByTestId("btn-save-prior").click();
        await expect(page.getByTestId("dossier-rev")).toContainText("Dossier revision: 1");

        await page.getByTestId("chk-unverified").check();
        await page.getByTestId("chk-incomplete").check();
        await page.getByTestId("btn-continue").click();
        await expect(page.getByTestId("decision-state")).toContainText("Latest decision: CONTINUE");

        await page.getByTestId("btn-commit").click();
        await expect(page.getByTestId("custody-review-section")).toBeVisible({ timeout: 120_000 });
        expect(listRawUploads(docSelector)).toEqual([]);

        // Business render button must stay disabled before ack-content & ack-claims.
        await expect(page.getByTestId("btn-render-business")).toBeDisabled();
        await page.getByTestId("btn-ack-content").click();
        await expect(page.getByTestId("btn-render-business")).toBeDisabled();
        await page.getByTestId("btn-ack-claims").click();
        await expect(page.getByTestId("btn-render-business")).toBeEnabled();

        // Render and verify all 6 business outputs in EN and VI.
        for (const lang of ["en", "vi"] as const) {
          await page.getByTestId("business-lang-select").selectOption(lang);
          const bizRespPromise = page.waitForResponse(
            (res) => res.url().endsWith(`${docsBase}/${docSelector}/render-business`) && res.request().method() === "POST",
          );
          await page.getByTestId("btn-render-business").click();
          const bizResp = await bizRespPromise;
          expect(bizResp.status()).toBe(200);
          const bizPayload = await bizResp.json();
          expect(bizPayload.template_language).toBe(lang);
          expect(bizPayload.translation_status).toBe("SOURCE_TECHNICAL_TEXT_UNCHANGED_NOT_VALIDATED");
          expect(bizPayload.prior_art).toBe("NOT_PROVIDED");
          expect(bizPayload.prior_art_dossier_recorded).toBe(true);
          expect(bizPayload.figure_fidelity).toBe("REVIEW_REQUIRED");
          expect(bizPayload.claims_runtime_enabled).toBe(false);
          expect(bizPayload.artifacts.map((a: { filename: string }) => a.filename)).toEqual([...businessArtifacts]);

          await expect(page.getByTestId("business-limitations")).toContainText("DRAFT");
          await expect(page.getByTestId("business-limitations")).toContainText("SOURCE_TECHNICAL_TEXT_UNCHANGED_NOT_VALIDATED");
          await expect(page.getByTestId("business-limitations")).toContainText("REVIEW_REQUIRED");
          await expect(page.getByTestId("business-limitations")).toContainText("INCOMPLETE");

          for (const artifact of bizPayload.artifacts as Array<{ filename: string; sha256: string; size_bytes: number }>) {
            const [download] = await Promise.all([
              page.waitForEvent("download"),
              page.getByTestId(`download-business-${artifact.filename}`).click(),
            ]);
            expect(download.suggestedFilename()).toBe(artifact.filename);
            const downloadedPath = await download.path();
            expect(downloadedPath).toBeTruthy();
            const downloadedBytes = fs.readFileSync(downloadedPath!);
            expect(downloadedBytes.length).toBe(artifact.size_bytes);
            expect(createHash("sha256").update(downloadedBytes).digest("hex")).toBe(artifact.sha256);
            if (artifact.filename.endsWith(".pdf")) {
              expect(downloadedBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
            } else {
              expect(downloadedBytes.subarray(0, 4).equals(Buffer.from([0x50, 0x4b, 0x03, 0x04]))).toBe(true);
            }
          }
        }

        // Verify original 4 canonical artifacts still render cleanly alongside business outputs.
        const renderRespPromise = page.waitForResponse(
          (res) => res.url().endsWith(`${docsBase}/${docSelector}/render`) && res.request().method() === "POST",
        );
        await page.getByTestId("btn-render").click();
        const renderResp = await renderRespPromise;
        expect(renderResp.status()).toBe(200);
        const renderPayload = await renderResp.json();
        expect(renderPayload.artifacts.map((a: { filename: string }) => a.filename)).toEqual([...canonicalArtifacts]);

        // Stale revision download must be denied with 409.
        const staleDl = await ctx.request.get(
          `${docsBase}/${docSelector}/revisions/2/business/en/artifacts/PATENT_DRAFT.pdf`,
          { headers: { Origin: origin, "Sec-Fetch-Site": "same-origin" } },
        );
        expect(staleDl.status()).toBe(409);

        // Held publication response on business download must fail closed with 401 after logout.
        if (fixture.name === "controller.pdf") {
          const heldPath = path.join(root, "publication-held.json");
          const armPath = path.join(root, "publication-arm.json");
          const releasePath = path.join(root, "publication-release");
          const target = `${docsBase}/${docSelector}/revisions/1/business/en/artifacts/PATENT_DRAFT.pdf`;
          if (fs.existsSync(heldPath)) fs.unlinkSync(heldPath);
          if (fs.existsSync(releasePath)) fs.unlinkSync(releasePath);
          fs.writeFileSync(armPath, JSON.stringify({ target }));

          let settled = false;
          const pending = page
            .evaluate(async (url) => {
              const response = await fetch(url, { credentials: "same-origin", cache: "no-store" });
              return { status: response.status, text: await response.text() };
            }, target)
            .then((result) => {
              settled = true;
              return result;
            });

          await expect.poll(() => fs.existsSync(heldPath), { timeout: 15_000 }).toBe(true);
          expect(settled).toBe(false);

          const logoutResp = page.waitForResponse(
            (res) => res.url().endsWith(sessionEndpoint) && res.request().method() === "DELETE",
          );
          await page.getByTestId("btn-logout").click();
          expect((await logoutResp).status()).toBe(200);
          expect(settled).toBe(false);

          fs.writeFileSync(releasePath, "1");
          const denied = await pending;
          expect(denied.status).toBe(401);
          expect(JSON.parse(denied.text)).toEqual({ error: { code: "authority_revoked" } });
        } else {
          await page.getByTestId("btn-logout").click();
        }
        await expect(page.getByTestId("session-state")).toContainText("anonymous");

        // Unauthenticated business download must fail closed with 401.
        const unauthDl = await ctx.request.get(
          `${docsBase}/${docSelector}/revisions/1/business/en/artifacts/PATENT_DRAFT.pdf`,
          { headers: { Origin: origin, "Sec-Fetch-Site": "same-origin" } },
        );
        expect(unauthDl.status()).toBe(401);
      } finally {
        await ctx.close();
      }
    });
  }
});
