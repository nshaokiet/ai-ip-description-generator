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

const businessArtifacts = [
  "PATENT_DRAFT.pdf",
  "PATENT_DRAFT.docx",
  "ANNOTATED_DRAFT.pdf",
  "ANNOTATED_DRAFT.docx",
  "ANALYSIS_REPORT.pdf",
  "ANALYSIS_REPORT.docx",
] as const;

let root: string;
let host: ChildProcess;
let stateDir: string;
let configPath: string;
let config: { proxy: string; port: number; control_key: string };
let unexpectedBrowserEgress = 0;
let hostLogs = "";
let hostLogOverflow = false;
const syntheticCredential = "S2B_SYNTHETIC_PARENT_CREDENTIAL";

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
  host = spawn(python, ["tests/e2e/product_web_host.py", "--root", root, "--synthetic", "--precommit"], {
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
      NODE_OPTIONS: "--s2b-forbidden-option",
      NODE_ENV: "production",
    },
  });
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

function listS2Directories(): string[] {
  const s2Dir = path.join(stateDir, "s2");
  if (!fs.existsSync(s2Dir)) return [];
  return fs.readdirSync(s2Dir);
}

function listRawUploads(docSelector: string): string[] {
  const uploadsDir = path.join(stateDir, "s2", docSelector, "uploads");
  if (!fs.existsSync(uploadsDir)) return [];
  return fs.readdirSync(uploadsDir);
}

test.describe.serial("S2-B Expanded Offline Website E2E (Admission Guards, Negative Uploads, Cross-Session Isolation)", () => {
  test.beforeAll(async () => {
    test.setTimeout(120_000);
    root = fs.mkdtempSync(path.join(os.tmpdir(), "aiip-s2b-browser-"));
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
        path.join(evidenceDir, "product-web-s2b-security.json"),
        JSON.stringify(
          {
            platform: process.platform,
            ...counts,
            unexpected_browser_egress: unexpectedBrowserEgress,
            owned_state_cleanup: true,
            private_values_absent_from_logs: true,
          },
          null,
          2,
        ),
      );
      const resolved = path.resolve(root);
      expect(path.dirname(resolved)).toBe(path.resolve(os.tmpdir()));
      expect(path.basename(resolved).startsWith("aiip-s2b-browser-")).toBe(true);
      fs.rmSync(resolved, { recursive: true, force: true });
    }
  });

  const rejectedFixtures = [
    {
      label: "unadmitted positive synthetic fixture outside S2-local PINS",
      name: "controller.docx",
      relativePath: "tests/fixtures/product-synthetic/v1.0.0/controller.docx",
    },
    {
      label: "negative empty PDF fixture",
      name: "empty.pdf",
      relativePath: "tests/fixtures/product-synthetic/v1.0.0/empty.pdf",
    },
    {
      label: "negative unsupported PDF fixture",
      name: "unsupported.pdf",
      relativePath: "tests/fixtures/product-synthetic/v1.0.0/unsupported.pdf",
    },
  ] as const;

  for (const fixture of rejectedFixtures) {
    test(`S2-B Fail-closed upload rejection (${fixture.name} — ${fixture.label})`, async ({ browser }) => {
      test.setTimeout(120_000);
      const ctx = await createPinnedContext(browser);
      try {
        const page = await pairWorkspace(ctx);
        const fixtureAbsPath = path.join(repo, fixture.relativePath);
        expect(fs.existsSync(fixtureAbsPath)).toBe(true);

        const uploadRespPromise = page.waitForResponse(
          (res) => res.url().endsWith(`${docsBase}/precommit`) && res.request().method() === "POST",
        );
        await page.getByTestId("source-file-input").setInputFiles(fixtureAbsPath);
        await page.getByTestId("btn-upload").click();
        const uploadResp = await uploadRespPromise;

        // Current approved S2-local admission contract rejects non-pinned bytes with 415 source_not_admitted.
        expect(uploadResp.status()).toBe(415);
        expect(await uploadResp.json()).toEqual({ error: { code: "source_not_admitted" } });

        // User-facing error banner must surface the exact rejection code cleanly.
        await expect(page.getByTestId("error-banner")).toBeVisible();
        await expect(page.getByTestId("error-banner")).toContainText("415: source_not_admitted");

        // No precommit state, custody review package, or business outputs may exist.
        await expect(page.getByTestId("source-metadata")).toHaveCount(0);
        await expect(page.getByTestId("custody-review-section")).toHaveCount(0);
        await expect(page.getByTestId("business-artifact-list")).toHaveCount(0);
        await expect(page.getByTestId("artifact-list")).toHaveCount(0);

        // No retained unauthorized raw source directories or files on disk.
        expect(listS2Directories()).toEqual([]);

        // Authenticated session remains clean and can log out normally.
        await page.getByTestId("btn-logout").click();
        await expect(page.getByTestId("session-state")).toContainText("anonymous");
      } finally {
        await ctx.close();
      }
    });
  }

  test("S2-B Cross-session isolation: Session B denied Session A review/outputs while Session A stays functional", async ({
    browser,
  }) => {
    test.setTimeout(240_000);
    const ctxA = await createPinnedContext(browser);
    const ctxB = await createPinnedContext(browser);
    const sessHeaders = { Origin: origin, "Sec-Fetch-Site": "same-origin" };
    try {
      // Session A pairs, uploads controller.pdf, completes precommit -> C1 -> EN business outputs.
      const pageA = await pairWorkspace(ctxA);
      const fixtureAbsPath = path.join(repo, "tests/fixtures/product-synthetic/v1.0.0/controller.pdf");
      const uploadRespPromise = pageA.waitForResponse(
        (res) => res.url().endsWith(`${docsBase}/precommit`) && res.request().method() === "POST",
      );
      await pageA.getByTestId("source-file-input").setInputFiles(fixtureAbsPath);
      await pageA.getByTestId("btn-upload").click();
      const uploadResp = await uploadRespPromise;
      expect(uploadResp.status()).toBe(201);
      const docSelectorA = (await uploadResp.json()).document as string;
      expect(docSelectorA).toMatch(/^[0-9a-f]{32}$/);

      await pageA.getByTestId("classification-select").selectOption("CONFIDENTIAL");
      await pageA.getByTestId("btn-classify").click();
      await expect(pageA.getByTestId("current-classification")).toContainText("CONFIDENTIAL");

      await pageA.getByTestId("btn-save-prior").click();
      await expect(pageA.getByTestId("dossier-rev")).toContainText("Dossier revision: 1");

      await pageA.getByTestId("chk-unverified").check();
      await pageA.getByTestId("chk-incomplete").check();
      await pageA.getByTestId("btn-continue").click();
      await expect(pageA.getByTestId("decision-state")).toContainText("Latest decision: CONTINUE");

      await pageA.getByTestId("btn-commit").click();
      await expect(pageA.getByTestId("custody-review-section")).toBeVisible({ timeout: 120_000 });
      expect(listRawUploads(docSelectorA)).toEqual([]);

      await pageA.getByTestId("btn-ack-content").click();
      await pageA.getByTestId("btn-ack-claims").click();
      await expect(pageA.getByTestId("btn-render-business")).toBeEnabled();

      // Render EN business outputs only (leaving VI unrendered).
      await pageA.getByTestId("business-lang-select").selectOption("en");
      const bizRespPromise = pageA.waitForResponse(
        (res) => res.url().endsWith(`${docsBase}/${docSelectorA}/render-business`) && res.request().method() === "POST",
      );
      await pageA.getByTestId("btn-render-business").click();
      const bizResp = await bizRespPromise;
      expect(bizResp.status()).toBe(200);
      const bizPayload = await bizResp.json();
      expect(bizPayload.artifacts.map((a: { filename: string }) => a.filename)).toEqual([...businessArtifacts]);
      const patentDraftMeta = (bizPayload.artifacts as Array<{ filename: string; sha256: string; size_bytes: number }>).find(
        (a) => a.filename === "PATENT_DRAFT.pdf",
      )!;
      expect(patentDraftMeta).toBeTruthy();

      // Also render canonical 4 outputs for Session A.
      const canonicalRespPromise = pageA.waitForResponse(
        (res) => res.url().endsWith(`${docsBase}/${docSelectorA}/render`) && res.request().method() === "POST",
      );
      await pageA.getByTestId("btn-render").click();
      expect((await canonicalRespPromise).status()).toBe(200);

      // Pair a second independent authenticated browser session (Session B).
      const pageB = await pairWorkspace(ctxB);
      const csrfB = (await (await ctxB.request.get(sessionEndpoint, { headers: sessHeaders })).json()).csrf as string;
      expect(csrfB.length).toBeGreaterThan(0);

      // Session B must NOT read Session A's precommit or custody review artifacts.
      for (const readPath of [
        `${docsBase}/${docSelectorA}/precommit`,
        `${docsBase}/${docSelectorA}/precommit-status`,
        `${docsBase}/${docSelectorA}/review`,
      ]) {
        const res = await ctxB.request.get(readPath, { headers: sessHeaders });
        expect(res.status()).toBe(404);
        const bodyText = await res.text();
        expect(JSON.parse(bodyText)).toEqual({ error: { code: "document_unavailable" } });
        expect(bodyText).not.toContain("calibration");
        expect(bodyText).not.toContain("controller.pdf");
      }

      // Session B must NOT download Session A's business or canonical outputs; zero protected bytes disclosed.
      for (const dlPath of [
        `${docsBase}/${docSelectorA}/revisions/1/business/en/artifacts/PATENT_DRAFT.pdf`,
        `${docsBase}/${docSelectorA}/revisions/1/business/en/artifacts/ANALYSIS_REPORT.docx`,
        `${docsBase}/${docSelectorA}/revisions/1/artifacts/USPTO_APPLICATION_DRAFT.pdf`,
      ]) {
        const res = await ctxB.request.get(dlPath, { headers: sessHeaders });
        expect(res.status()).toBe(404);
        const rawBytes = await res.body();
        expect(rawBytes.subarray(0, 5).toString("ascii")).not.toBe("%PDF-");
        expect(rawBytes.subarray(0, 4).equals(Buffer.from([0x50, 0x4b, 0x03, 0x04]))).toBe(false);
        expect(JSON.parse(rawBytes.toString("utf8"))).toEqual({ error: { code: "document_unavailable" } });
      }

      // Session B must NOT mutate or cancel Session A's document.
      const mutateHeaders = { ...sessHeaders, "X-AIIP-CSRF": csrfB, "Content-Type": "application/json" };
      const crossDelete = await ctxB.request.delete(`${docsBase}/${docSelectorA}`, {
        headers: mutateHeaders,
        data: "{}",
      });
      expect(crossDelete.status()).toBe(404);
      expect(await crossDelete.json()).toEqual({ error: { code: "document_unavailable" } });

      const crossRender = await ctxB.request.post(`${docsBase}/${docSelectorA}/render-business`, {
        headers: mutateHeaders,
        data: JSON.stringify({ revision: 1, view_id: "0".repeat(32), template_language: "en" }),
      });
      expect(crossRender.status()).toBe(404);
      expect(await crossRender.json()).toEqual({ error: { code: "document_unavailable" } });

      // Session A requesting unrendered VI language must fail closed with 409.
      const unrenderedVi = await ctxA.request.get(
        `${docsBase}/${docSelectorA}/revisions/1/business/vi/artifacts/PATENT_DRAFT.pdf`,
        { headers: sessHeaders },
      );
      expect(unrenderedVi.status()).toBe(409);

      // Authorized Session A behavior must remain 100% functional after Session B's denied probes.
      const reviewA = await ctxA.request.get(`${docsBase}/${docSelectorA}/review`, { headers: sessHeaders });
      expect(reviewA.status()).toBe(200);
      const reviewAJson = await reviewA.json();
      expect(reviewAJson.document).toBe(docSelectorA);
      expect(reviewAJson.revision).toBe(1);

      const [downloadA] = await Promise.all([
        pageA.waitForEvent("download"),
        pageA.getByTestId("download-business-PATENT_DRAFT.pdf").click(),
      ]);
      expect(downloadA.suggestedFilename()).toBe("PATENT_DRAFT.pdf");
      const downloadedPathA = await downloadA.path();
      expect(downloadedPathA).toBeTruthy();
      const downloadedBytesA = fs.readFileSync(downloadedPathA!);
      expect(downloadedBytesA.length).toBe(patentDraftMeta.size_bytes);
      expect(createHash("sha256").update(downloadedBytesA).digest("hex")).toBe(patentDraftMeta.sha256);
      expect(downloadedBytesA.subarray(0, 5).toString("ascii")).toBe("%PDF-");

      // Clean logout for both sessions.
      await pageB.getByTestId("btn-logout").click();
      await expect(pageB.getByTestId("session-state")).toContainText("anonymous");

      await pageA.getByTestId("btn-logout").click();
      await expect(pageA.getByTestId("session-state")).toContainText("anonymous");
    } finally {
      await ctxB.close();
      await ctxA.close();
    }
  });
});
