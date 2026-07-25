#!/usr/bin/env node
/**
 * Sweep viewport widths and report overlapping interactive controls.
 *
 * Layout bugs hide between breakpoints. A header looks right at 1440 and right
 * at 390, and collides at 900 where nobody opened it. This walks a range of
 * widths, takes every visible link and button inside a container, and
 * intersects their bounding boxes — any intersection is a bug you can see.
 *
 *   node overlap_sweep.mjs --url http://localhost:4321/ --selector "header"
 *
 * Options:
 *   --url        page to load (required)
 *   --selector   container to check; defaults to "body"
 *   --widths     comma-separated; defaults to a spread across common breakpoints
 *   --shots      directory to write one screenshot per width
 *   --chrome     explicit Chromium binary (when Playwright's bundled one is absent)
 *   --wait       ms to settle after load (default 600)
 *
 * Exits non-zero when it finds something, so it works as a check in a script.
 *
 * Run it against the BASE BRANCH first. A sweep that passes on both branches
 * proved nothing, and you will not notice unless you look.
 */

import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

/**
 * This script usually lives outside the project it is testing (it ships with a
 * skill), so a bare `import "playwright"` resolves against the script's own
 * directory and fails. Try the project's node_modules — i.e. the working
 * directory — before giving up.
 */
async function loadChromium() {
  try {
    return (await import("playwright")).chromium;
  } catch {
    try {
      const req = createRequire(pathToFileURL(`${process.cwd()}/`));
      const mod = await import(pathToFileURL(req.resolve("playwright")).href);
      // Playwright's entry is CommonJS, so importing it by path lands the
      // exports under `default` rather than as named bindings.
      return mod.chromium ?? mod.default?.chromium;
    } catch {
      console.error(
        "playwright not found. Install it in the project you are testing:\n" +
        "  npm i -D playwright\n" +
        "and run this script from that project's directory.",
      );
      process.exit(2);
    }
  }
}

const chromium = await loadChromium();
if (!chromium) {
  console.error("resolved playwright but found no chromium export — check the install");
  process.exit(2);
}

const arg = (name, fallback = null) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
};

const url = arg("url");
if (!url) {
  console.error("--url is required");
  process.exit(2);
}
const selector = arg("selector", "body");
const shotsDir = arg("shots");
const waitMs = Number(arg("wait", "600"));
const executablePath = arg("chrome");
// A spread across the widths where these bugs actually live: either side of the
// common breakpoints, plus the awkward middle nobody tests.
const widths = (arg("widths", "1440,1280,1180,1130,1024,1023,900,820,768,767,600,390"))
  .split(",").map((w) => Number(w.trim())).filter(Boolean);

const browser = await chromium.launch(executablePath ? { executablePath } : {});
const problems = [];

for (const width of widths) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 } });
  const page = await ctx.newPage();
  const pageErrors = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));

  await page.goto(url, { waitUntil: "networkidle", timeout: 45000 }).catch(() => {});
  await page.waitForTimeout(waitMs);

  const result = await page.evaluate((sel) => {
    const root = document.querySelector(sel);
    if (!root) return { error: `no element matches ${sel}` };

    const visible = (el) => {
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      return cs.display !== "none" && cs.visibility !== "hidden" &&
             cs.opacity !== "0" && r.width > 0 && r.height > 0;
    };

    const items = Array.from(root.querySelectorAll("a, button, [role='button'], input, select"))
      .filter(visible)
      // A control nested inside another is not an overlap, it is composition.
      .filter((el, _, all) => !all.some((o) => o !== el && o.contains(el)))
      .map((el) => ({
        label: (el.getAttribute("aria-label") || el.textContent || el.tagName).trim().slice(0, 28),
        r: el.getBoundingClientRect(),
      }))
      .filter((x) => x.label);

    const overlaps = [];
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        const a = items[i].r, b = items[j].r;
        // 1px of tolerance so shared borders do not read as collisions.
        if (a.left < b.right - 1 && b.left < a.right - 1 &&
            a.top < b.bottom - 1 && b.top < a.bottom - 1) {
          overlaps.push(`${items[i].label} ✕ ${items[j].label}`);
        }
      }
    }
    return {
      overlaps,
      controls: items.length,
      // A rail must scroll inside itself; widening the document is the bug.
      docOverflow: document.documentElement.scrollWidth > window.innerWidth + 1,
    };
  }, selector);

  if (result.error) {
    console.log(`${String(width).padStart(5)}px  ${result.error}`);
    problems.push(`${width}px: ${result.error}`);
  } else {
    const flags = [];
    if (result.overlaps.length) flags.push(`overlaps=${result.overlaps.length}`);
    if (result.docOverflow) flags.push("document-overflow");
    if (pageErrors.length) flags.push(`pageerrors=${pageErrors.length}`);
    console.log(
      `${String(width).padStart(5)}px  controls=${String(result.controls).padStart(3)}  ` +
      (flags.length ? `${flags.join(" ")}  → ${result.overlaps.join(", ")}` : "clean"),
    );
    if (result.overlaps.length) problems.push(`${width}px: ${result.overlaps.join(", ")}`);
    if (result.docOverflow) problems.push(`${width}px: horizontal document overflow`);
    for (const e of pageErrors) problems.push(`${width}px pageerror: ${e}`);
  }

  if (shotsDir) {
    await page.locator(selector).screenshot({ path: `${shotsDir}/sweep-${width}.png` })
      .catch(() => page.screenshot({ path: `${shotsDir}/sweep-${width}.png` }).catch(() => {}));
  }
  await ctx.close();
}

await browser.close();

if (problems.length) {
  console.log(`\n${problems.length} problem(s):\n` + problems.map((p) => `  ${p}`).join("\n"));
  process.exit(1);
}
console.log("\nclean at every width swept");
