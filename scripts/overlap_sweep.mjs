#!/usr/bin/env node
/**
 * Sweep viewport widths and report interactive controls that overlap, escape
 * the viewport, or are too small to tap.
 *
 * Layout bugs hide between breakpoints. A header looks right at 1440 and right
 * at 390, and collides at 900 where nobody opened it. This walks a range of
 * widths and measures every visible link and button inside a container:
 *
 *   overlap      two controls' boxes intersect — you can see it
 *   off-viewport a control's box lies outside the viewport and no scrollable
 *                ancestor can reach it (skill dimension 13). This is the case
 *                a document-overflow check MISSES: an `overflow: hidden`
 *                somewhere up the tree crops the control silently, with no
 *                scrollbar and no error, so the page looks fine and the button
 *                is simply not there.
 *   small-target a control under the 44x44 minimum (dimension 17). Reported at
 *                every width, counted as a failure only at touch widths.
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
 *   --min-tap    minimum hit area in px (default 44; 0 disables the check)
 *   --touch-max  widths at or below this count tap failures (default 640)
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
const minTap = Number(arg("min-tap", "44"));
// Above this width a 30px button is a mouse target, not a bug. Below it, a
// finger has to hit the same box.
const touchMax = Number(arg("touch-max", "640"));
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

  const result = await page.evaluate(({ sel, minTap }) => {
    const root = document.querySelector(sel);
    if (!root) return { error: `no element matches ${sel}` };

    const visible = (el) => {
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      return cs.display !== "none" && cs.visibility !== "hidden" &&
             cs.opacity !== "0" && r.width > 0 && r.height > 0;
    };

    // A control outside the viewport is only a bug if the user cannot get to
    // it. Inside a horizontal rail — the correct fix for dimension 8 — being
    // off-screen is the design, so walk up and let any scrollable ancestor
    // vouch for it. Without this the sweep would flag every rail it sees.
    const reachable = (el) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const ox = getComputedStyle(p).overflowX;
        if (ox === "auto" || ox === "scroll") return true;
      }
      return false;
    };

    // The sharper case, and the one a viewport check alone misses: an ancestor
    // hides its overflow, so the control is laid out, painted nowhere, and
    // silently unhittable. No scrollbar, no console error. A toolbar that
    // fixes its height while its contents wrap produces exactly this, and the
    // control that disappears is the last one in DOM order — conventionally
    // the primary. Half-cut counts too: a button sliced down the middle is not
    // a button you can read.
    // Per-axis, and a scrollable ancestor seen on the way up cancels the check
    // for that axis. Without that cancellation this fires on every control
    // below the fold of a scroll container — a scroll pane almost always sits
    // inside an `overflow: hidden` shell, so the element IS outside the
    // shell's box and IS perfectly reachable. Measured against a real app,
    // the uncancelled version reported 156 false positives on one page.
    const clipped = (el, r) => {
      let scrollX = false, scrollY = false;
      for (let p = el.parentElement; p && p !== document.documentElement; p = p.parentElement) {
        const cs = getComputedStyle(p);
        const ox = cs.overflowX, oy = cs.overflowY;
        if (ox === "auto" || ox === "scroll") scrollX = true;
        if (oy === "auto" || oy === "scroll") scrollY = true;
        const hx = !scrollX && (ox === "hidden" || ox === "clip");
        const hy = !scrollY && (oy === "hidden" || oy === "clip");
        if (!hx && !hy) continue;
        const pr = p.getBoundingClientRect();
        if (hx && (r.left >= pr.right - 1 || r.right <= pr.left + 1)) return true;
        if (hy && (r.top >= pr.bottom - 1 || r.bottom <= pr.top + 1)) return true;
        if (hx && r.right > pr.right + 1 && pr.right - r.left < r.width / 2) return true;
        if (hy && r.bottom > pr.bottom + 1 && pr.bottom - r.top < r.height / 2) return true;
      }
      return false;
    };

    const items = Array.from(root.querySelectorAll("a, button, [role='button'], input, select"))
      .filter(visible)
      // A control nested inside another is not an overlap, it is composition.
      .filter((el, _, all) => !all.some((o) => o !== el && o.contains(el)))
      .map((el) => {
        const r = el.getBoundingClientRect();
        return {
          el,
          label: (el.getAttribute("aria-label") || el.textContent || el.tagName).trim().slice(0, 28),
          r,
          reachable: reachable(el),
          clipped: clipped(el, r),
        };
      })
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

    const vw = window.innerWidth;
    const offscreen = items
      .filter((x) => x.clipped ||
                     (!x.reachable && (x.r.right > vw + 1 || x.r.left < -1)))
      .map((x) => `${x.label} @ ${Math.round(x.r.left)}..${Math.round(x.r.right)}` +
                  `${x.clipped ? " [clipped by ancestor]" : ` [past vw ${vw}]`}`);

    // Component libraries wrap a bare <input> in a padded control root and
    // wire clicks on the padding through to it — MUI, Mantine, Chakra all do.
    // Measuring the <input> alone reports a 22px target for a control the
    // finger hits at 44px. Measured against a real app, that was ~90 false
    // positives on one page. So for an input, credit the nearest ancestor
    // that is taller and still tight around it.
    const tapBox = (el, r) => {
      if (el.tagName !== "INPUT" && el.tagName !== "SELECT") return r;
      for (let p = el.parentElement, hops = 0; p && hops < 3; p = p.parentElement, hops++) {
        const pr = p.getBoundingClientRect();
        if (pr.height > r.height && pr.height <= r.height + 40 && pr.width <= r.width + 40) return pr;
      }
      return r;
    };

    const small = minTap <= 0 ? [] : items
      .map((x) => ({ ...x, t: tapBox(x.el, x.r) }))
      .filter((x) => x.t.width < minTap || x.t.height < minTap)
      .map((x) => `${x.label} ${Math.round(x.t.width)}×${Math.round(x.t.height)}`);

    return {
      overlaps,
      offscreen,
      small,
      controls: items.length,
      // A rail must scroll inside itself; widening the document is the bug.
      docOverflow: document.documentElement.scrollWidth > window.innerWidth + 1,
    };
  }, { sel: selector, minTap });

  if (result.error) {
    console.log(`${String(width).padStart(5)}px  ${result.error}`);
    problems.push(`${width}px: ${result.error}`);
  } else {
    const isTouch = width <= touchMax;
    const flags = [];
    if (result.overlaps.length) flags.push(`overlaps=${result.overlaps.length}`);
    if (result.offscreen.length) flags.push(`off-viewport=${result.offscreen.length}`);
    if (result.small.length) flags.push(`small-targets=${result.small.length}${isTouch ? "" : " (mouse width, not counted)"}`);
    if (result.docOverflow) flags.push("document-overflow");
    if (pageErrors.length) flags.push(`pageerrors=${pageErrors.length}`);
    const detail = [...result.overlaps, ...result.offscreen,
                    ...(isTouch ? result.small : [])].join(", ");
    console.log(
      `${String(width).padStart(5)}px  controls=${String(result.controls).padStart(3)}  ` +
      (flags.length ? `${flags.join(" ")}${detail ? `  → ${detail}` : ""}` : "clean"),
    );
    if (result.overlaps.length) problems.push(`${width}px: ${result.overlaps.join(", ")}`);
    if (result.offscreen.length) {
      problems.push(`${width}px: unreachable off-viewport control(s): ${result.offscreen.join(", ")}`);
    }
    // Only a failure where a finger is doing the tapping. At desktop widths
    // these are reported so you can see them and left out of the exit code.
    if (isTouch && result.small.length) {
      problems.push(`${width}px: hit area under ${minTap}px: ${result.small.join(", ")}`);
    }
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
