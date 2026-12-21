import { api, ApiError } from "./api.js";
import { readPdf, sha256Hex, FileProblem } from "./hash.js";
import { stamp } from "./stamps.js";
import { $, h, pause, fmtDate, shorten, copyText, wireTray } from "./ui.js";

const stage = $("#stage");
const trayNode = $("#tray");
const fpEl = $("#fp");
const steps = [...document.querySelectorAll("#steps li")];

const setStep = (n, state) => steps[n - 1].setAttribute("data-state", state);
function resetSteps() {
  steps.forEach((_, i) => setStep(i + 1, "idle"));
  fpEl.textContent = "";
}

// Show the fingerprint in groups of 8 characters, quickly, so the step feels like work happening.
async function revealHash(hash) {
  const groups = hash.match(/.{1,8}/g);
  let out = "";
  for (const g of groups) {
    out += (out ? " " : "") + g;
    fpEl.textContent = out;
    await pause(35);
  }
}

function showTray() {
  stage.replaceChildren(trayNode);
  resetSteps();
  history.replaceState(null, "", "/");
}

// ── result rendering ──
const row = (label, value) => [h("dt", {}, label), h("dd", {}, value)];

function addressLine(addr) { return h("span", { class: "mono addr" }, addr); }

function actions(hash) {
  const copy = h("button", { type: "button", class: "btn quiet" }, "Copy shareable link");
  copy.addEventListener("click", async () => {
    if (await copyText(`${location.origin}/?hash=${hash}`)) {
      copy.textContent = "Link copied";
      setTimeout(() => (copy.textContent = "Copy shareable link"), 1800);
    }
  });
  return h("div", { class: "actions" },
    h("button", { type: "button", class: "btn", onclick: showTray }, "Check another certificate"), copy);
}

function renderVerified(res, fromLink) {
  const d = res.data;
  const card = h("article", { class: "cert good is-new" },
    stamp("verified"),
    h("h2", { tabindex: "-1" }, fromLink ? "Registered certificate fingerprint" : "Authentic Certificate"),
    h("p", { class: "verdict-text" },
      fromLink ? "This fingerprint is registered. Upload the actual PDF to check that its bytes match. A QR code can be copied." : `${d.issuer_name || "An authorised university"} recorded this exact file on the registry. Its fingerprint matches.`),
    h("dl", {},
      row("Issued by", [d.issuer_name ? h("div", {}, d.issuer_name) : null, addressLine(d.issuer)]),
      row("Issued on", fmtDate(d.timestamp)),
      row("Block number", String(d.block_number)),
      row("File fingerprint", h("span", { class: "mono" }, d.document_hash)),
      d.tx_hash ? row("Transaction", d.tx_url
        ? h("a", { class: "mono", href: d.tx_url, target: "_blank", rel: "noopener noreferrer" }, shorten(d.tx_hash, 12, 8))
        : h("span", { class: "mono" }, shorten(d.tx_hash, 12, 8))) : null,
      row("Certificate details", h("a", { href: d.ipfs_url, target: "_blank", rel: "noopener noreferrer" }, "View metadata on IPFS"))),
    actions(d.document_hash));
  return card;
}

function renderRevoked(res) {
  const d = res.data;
  return h("article", { class: "cert warn is-new" },
    stamp("revoked"),
    h("h2", { tabindex: "-1" }, "Certificate revoked"),
    h("p", { class: "verdict-text" },
      `${d.issuer_name || "The issuing university"} recorded this file and later withdrew it. Do not accept it as valid. Ask the student or the university what happened.`),
    h("dl", {},
      row("Issued by", [d.issuer_name ? h("div", {}, d.issuer_name) : null, addressLine(d.issuer)]),
      row("Issued on", fmtDate(d.timestamp)),
      row("Block number", String(d.block_number)),
      row("File fingerprint", h("span", { class: "mono" }, d.document_hash))),
    actions(d.document_hash));
}

function renderTampered(res, fromLink) {
  return h("article", { class: "cert bad is-new" },
    h("h2", { tabindex: "-1" }, "Certificate not found"),
    h("p", { class: "verdict-text" },
      fromLink
        ? "No certificate on the registry matches this fingerprint."
        : "No certificate on the registry matches this exact file. It may have been edited, even by one pixel, or it was never issued through CertiChain."),
    h("dl", {},
      row(fromLink ? "Fingerprint" : "Your file's fingerprint", h("span", { class: "mono" }, res.document_hash))),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "btn", onclick: showTray }, "Check another certificate")));
}

function renderProblem(message) {
  return h("div", { class: "notice", role: "alert" },
    h("h2", {}, "That didn't work"),
    h("p", {}, message),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "btn", onclick: showTray }, "Try again")));
}

function present(node) {
  stage.replaceChildren(node);
  node.querySelector("h2")?.focus({ preventScroll: false });
}

function showResult(res, fromLink = false) {
  if (res.status === "verified") present(renderVerified(res, fromLink));
  else if (res.status === "revoked") present(renderRevoked(res));
  else present(renderTampered(res, fromLink));
}

// ── flows ──
async function handleFile(file) {
  resetSteps();
  let step = 1;
  try {
    setStep(1, "active");
    stage.replaceChildren(h("div", { class: "tray working" },
      h("span", { class: "tray-title" }, file.name),
      h("span", { class: "tray-hint" }, `${(file.size / 1024).toFixed(0)} KB. Checking it against the registry.`)));
    const buf = await readPdf(file);
    await pause(350);
    setStep(1, "done");

    step = 2; setStep(2, "active");
    const local = await sha256Hex(buf);
    if (local) await revealHash(local);
    await pause(250);
    setStep(2, "done");

    step = 3; setStep(3, "active");
    const [res] = await Promise.all([api.verifyFile(file), pause(500)]);
    if (local && res.document_hash && res.document_hash !== local) {
      throw new ApiError("MISMATCH", "The fingerprint computed in your browser and on the server differ. Try the file again.");
    }
    if (!local && res.document_hash) await revealHash(res.document_hash);
    setStep(3, "done");

    step = 4; setStep(4, "active");
    await pause(250);
    setStep(4, "done");
    showResult(res);
    history.replaceState(null, "", "/");
  } catch (err) {
    setStep(step, "error");
    present(renderProblem(err instanceof FileProblem || err instanceof ApiError ? err.message : "Unexpected error. Try again."));
  }
}

async function handleHash(hash) {
  resetSteps();
  try {
    setStep(1, "done"); setStep(2, "done");
    await revealHash(hash);
    setStep(3, "active");
    const [res] = await Promise.all([api.verifyHash(hash), pause(500)]);
    setStep(3, "done"); setStep(4, "done");
    showResult(res, true);
  } catch (err) {
    setStep(3, "error");
    present(renderProblem(err instanceof ApiError ? err.message : "Unexpected error. Try again."));
  }
}

// ── footer: registry details ──
async function loadFooter() {
  const foot = $("#foot");
  try {
    const hl = await api.health();
    foot.replaceChildren(
      h("span", {}, "Registry contract ", h("span", { class: "mono" }, shorten(hl.contract, 8, 6)), ` on chain ${hl.chainId}, block ${hl.blockNumber}`),
      hl.ipfsMode === "mock"
        ? h("span", {}, "Demo storage: files are kept on this server, not on IPFS.")
        : h("span", {}, "Files and details are stored on IPFS."));
  } catch {
    foot.replaceChildren(h("span", {}, "The registry is unreachable right now."));
  }
}

wireTray(trayNode, $("#file"), handleFile);
loadFooter();

const linked = new URLSearchParams(location.search).get("hash");
if (linked && /^[0-9a-fA-F]{64}$/.test(linked)) handleHash(linked.toLowerCase());
