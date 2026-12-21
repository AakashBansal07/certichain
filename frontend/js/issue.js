import { api, ApiError } from "./api.js";
import { readPdf, sha256Hex, FileProblem } from "./hash.js";
import { $, h, pause, shorten, copyButton, download, wireTray, fmtDate } from "./ui.js";

const SESSION = "certichain.session";
let session = null; // { token, name, address }

const views = { login: $("#view-login"), console: $("#view-console") };
const show = (which) => {
  views.login.classList.toggle("hidden", which !== "login");
  views.console.classList.toggle("hidden", which !== "console");
};

function saveSession(s) { session = s; try { sessionStorage.setItem(SESSION, JSON.stringify(s)); } catch { /* private mode */ } }
function loadSession() { try { return JSON.parse(sessionStorage.getItem(SESSION)); } catch { return null; } }
function signOut(message = "") {
  session = null;
  try { sessionStorage.removeItem(SESSION); } catch { /* ignore */ }
  $("#login-err").textContent = message;
  $("#receipt").replaceChildren();
  show("login");
}

// Any call that comes back 401 sends the person to the sign-in form.
async function authed(fn) {
  try { return await fn(session.token); }
  catch (err) {
    if (err instanceof ApiError && err.status === 401) { signOut("Your session ended. Sign in again."); }
    throw err;
  }
}

// ── sign in ──
$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#login-err"), btn = $("#login-btn");
  err.textContent = "";
  const email = $("#email").value.trim(), password = $("#password").value;
  if (!email || !password) { err.textContent = "Enter your email and password."; return; }
  btn.disabled = true; btn.textContent = "Signing in…";
  try {
    const r = await api.login(email, password);
    saveSession({ token: r.token, name: r.university.name, address: r.university.address });
    $("#password").value = "";
    enterConsole();
  } catch (ex) {
    err.textContent = ex.message;
  } finally {
    btn.disabled = false; btn.textContent = "Sign in";
  }
});

$("#logout").addEventListener("click", () => signOut());

function enterConsole() {
  $("#uni-name").textContent = session.name;
  const addr = $("#uni-addr");
  addr.replaceChildren(shorten(session.address, 8, 6), copyButton(session.address, "Copy"));
  show("console");
  api.health().then((hl) => {
    $("#privacy-line").textContent = hl.ipfsMode === "mock" ? "Demo storage is on: files stay on this server." : "";
  }).catch(() => {});
  selectTab("issue");
}

// ── tabs ──
function selectTab(name) {
  for (const t of ["issue", "list"]) {
    const on = t === name;
    $(`#tab-${t}`).setAttribute("aria-selected", String(on));
    $(`#tab-${t}`).tabIndex = on ? 0 : -1;
    $(`#pane-${t}`).classList.toggle("hidden", !on);
  }
  if (name === "list") loadList();
}
$("#tab-issue").addEventListener("click", () => selectTab("issue"));
$("#tab-list").addEventListener("click", () => selectTab("list"));
$(".tabs").addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    const next = $("#tab-issue").getAttribute("aria-selected") === "true" ? "list" : "issue";
    selectTab(next); $(`#tab-${next}`).focus();
  }
});

// ── issue ──
let chosen = null;
const tray = $("#issue-tray");
function setChosen(file) {
  chosen = file;
  tray.classList.add("has-file");
  $("#issue-tray-title").textContent = file.name;
  $("#issue-tray-hint").textContent = `${(file.size / 1024).toFixed(0)} KB. Drop another file to replace it.`;
}
wireTray(tray, $("#issue-file"), setChosen);

const issueSteps = [...document.querySelectorAll("#issue-steps li")];
const setIssueStep = (n, s) => issueSteps[n - 1].setAttribute("data-state", s);

$("#issue-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#issue-err"), btn = $("#issue-btn");
  err.textContent = "";
  $("#receipt").replaceChildren();

  const student = $("#studentName").value.trim(), degree = $("#degree").value.trim(), year = $("#year").value.trim();
  if (!student || !degree || !year) { err.textContent = "Fill in the student's name, the degree and the year."; return; }
  if (!chosen) { err.textContent = "Add the certificate PDF."; return; }

  btn.disabled = true;
  $("#issue-steps").classList.remove("hidden");
  issueSteps.forEach((_, i) => setIssueStep(i + 1, "idle"));
  let step = 1;
  try {
    setIssueStep(1, "active");
    const buf = await readPdf(chosen);
    const local = await sha256Hex(buf);
    await pause(300);
    setIssueStep(1, "done");

    step = 2; setIssueStep(2, "active");
    const r = await authed((token) =>
      api.issue(token, chosen, { studentName: student, degree, graduationYear: year, studentEmail: $("#studentEmail").value.trim() }));
    if (local && local !== r.document_hash) throw new ApiError("MISMATCH", "The recorded fingerprint does not match your file. Do not use this certificate; contact support.");
    setIssueStep(2, "done");

    step = 3; setIssueStep(3, "done");
    renderReceipt(r, { student, degree, year });
    $("#issue-form").reset();
    chosen = null; tray.classList.remove("has-file");
    $("#issue-tray-title").textContent = "Drop the PDF here";
    $("#issue-tray-hint").replaceChildren("or ", h("u", {}, "choose a file"), ". Up to 10 MB.");
  } catch (ex) {
    setIssueStep(step, "error");
    err.textContent = ex instanceof FileProblem || ex instanceof ApiError ? ex.message : "Unexpected error. Try again.";
  } finally {
    btn.disabled = false;
  }
});

function renderReceipt(r, meta) {
  const line = (label, value) => [h("dt", {}, label), h("dd", {}, value)];
  const txValue = r.tx_url
    ? h("a", { class: "mono", href: r.tx_url, target: "_blank", rel: "noopener noreferrer" }, shorten(r.tx_hash, 12, 8))
    : h("span", { class: "mono" }, shorten(r.tx_hash, 12, 8));

  const text = [
    "CertiChain receipt",
    `Student:       ${meta.student}`,
    `Credential:    ${meta.degree} (${meta.year})`,
    `Institution:   ${session.name}`,
    `Fingerprint:   ${r.document_hash}`,
    `Transaction:   ${r.tx_hash}`,
    `Block:         ${r.block_number}`,
    `PDF CID:       ${r.pdf_cid}`,
    `Details CID:   ${r.metadata_cid}`,
    r.student_salt ? `Student code:  ${r.student_salt}` : "",
  ].filter(Boolean).join("\n") + "\n";

  const card = h("div", { class: "receipt" },
    h("h3", { tabindex: "-1" }, "Recorded on the registry"),
    h("dl", {},
      ...line("Student", meta.student),
      ...line("Fingerprint", [h("span", { class: "mono" }, shorten(r.document_hash, 12, 8)), copyButton(r.document_hash)]),
      ...line("Transaction", txValue),
      ...line("Block", String(r.block_number)),
      ...line("Details", h("span", { class: "mono" }, shorten(r.metadata_cid, 10, 6)))),
    r.student_salt ? h("div", { class: "salt-note" },
      h("strong", {}, "Student code: "), h("span", { class: "mono" }, r.student_salt), copyButton(r.student_salt),
      h("p", {}, "Give this code to the student. Together with their name it proves the hashed name in the public record is theirs. We do not store it, so keep a copy.")) : null,
    h("div", { class: "form-actions" },
      h("button", { type: "button", class: "btn quiet", onclick: () => download(`certichain-receipt-${r.document_hash.slice(0, 8)}.txt`, text) }, "Download receipt"),
      h("a", { href: `/?hash=${r.document_hash}` }, "Open the public check")));
  $("#receipt").replaceChildren(card);
  card.querySelector("h3").focus();
}

// ── issued list + revoke ──
async function loadList() {
  const body = $("#list-body");
  body.replaceChildren(h("p", { class: "muted" }, "Loading…"));
  try {
    const { certificates } = await authed((t) => api.certificates(t));
    if (!certificates.length) {
      body.replaceChildren(h("div", { class: "table-wrap" }, h("p", { class: "empty" }, "Nothing issued yet. Record your first certificate on the other tab.")));
      return;
    }
    const rows = certificates.map((c) => h("tr", {},
      h("td", {}, c.student_name),
      h("td", {}, c.degree, h("div", { class: "muted" }, String(c.graduation_year))),
      h("td", {}, h("span", { class: `status ${c.status}` }, c.status === "valid" ? "Valid" : c.status === "revoked" ? "Revoked" : "Not found")),
      h("td", {}, c.issued_at ? fmtDate(Date.parse(c.issued_at) / 1000) : ""),
      h("td", {}, h("span", { class: "mono" }, shorten(c.document_hash, 6, 6))),
      h("td", {}, c.status === "valid"
        ? h("button", { type: "button", class: "linkish", onclick: () => openRevoke(c) }, "Revoke") : "")));
    body.replaceChildren(h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, ...["Student", "Credential", "Status", "Issued", "Fingerprint", ""].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, rows))));
  } catch (ex) {
    body.replaceChildren(h("p", { class: "err" }, ex.message));
  }
}

const dlg = $("#revoke-dialog");
let revoking = null;
function openRevoke(c) {
  revoking = c;
  $("#revoke-what").textContent = `${c.student_name}: ${c.degree} (${c.graduation_year})`;
  $("#revoke-confirm").value = "";
  $("#revoke-err").textContent = "";
  $("#revoke-go").disabled = true;
  dlg.showModal();
  $("#revoke-confirm").focus();
}
$("#revoke-confirm").addEventListener("input", (e) => {
  $("#revoke-go").disabled = e.target.value.trim().toLowerCase() !== revoking.document_hash.slice(-6);
});
$("#revoke-cancel").addEventListener("click", () => dlg.close());
$("#revoke-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const go = $("#revoke-go");
  go.disabled = true; go.textContent = "Revoking…";
  try {
    await authed((t) => api.revoke(t, revoking.document_hash));
    dlg.close();
    loadList();
  } catch (ex) {
    $("#revoke-err").textContent = ex.message;
  } finally {
    go.textContent = "Revoke certificate";
    go.disabled = false;
  }
});

// ── start ──
(async function init() {
  const saved = loadSession();
  if (!saved) return show("login");
  session = saved;
  try { await api.me(saved.token); enterConsole(); }
  catch { signOut(); }
})();
