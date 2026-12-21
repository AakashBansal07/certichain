// Tiny DOM helpers. User-supplied text always goes through textContent, never innerHTML.
export const $ = (sel, root = document) => root.querySelector(sel);

export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  const add = (kid) => {
    if (kid == null || kid === false) return;
    if (Array.isArray(kid)) kid.forEach(add);
    else el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  };
  kids.forEach(add);
  return el;
}

export const pause = (ms) => new Promise((r) => setTimeout(r, ms));

export function shorten(s, head = 8, tail = 6) {
  return s && s.length > head + tail + 1 ? `${s.slice(0, head)}…${s.slice(-tail)}` : s;
}

export function fmtDate(unixSeconds) {
  return new Date(unixSeconds * 1000).toLocaleString(undefined, {
    dateStyle: "long", timeStyle: "short",
  });
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = h("textarea", { class: "sr" });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

export function copyButton(text, label = "Copy") {
  const btn = h("button", { type: "button", class: "copy", "aria-label": `${label} to clipboard` }, label);
  btn.addEventListener("click", async () => {
    if (await copyText(text)) {
      btn.textContent = "Copied";
      setTimeout(() => (btn.textContent = label), 1500);
    }
  });
  return btn;
}

export function download(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const a = h("a", { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Drag-and-drop + click + keyboard wiring shared by both pages.
export function wireTray(tray, input, onFile) {
  const over = (on) => tray.classList.toggle("is-over", on);
  ["dragenter", "dragover"].forEach((t) =>
    tray.addEventListener(t, (e) => { e.preventDefault(); over(true); }));
  ["dragleave", "drop"].forEach((t) =>
    tray.addEventListener(t, (e) => { e.preventDefault(); over(false); }));
  tray.addEventListener("drop", (e) => {
    const f = e.dataTransfer?.files?.[0];
    if (f) onFile(f);
  });
  input.addEventListener("change", () => {
    if (input.files[0]) onFile(input.files[0]);
    input.value = "";
  });
  tray.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); }
  });
  // A file dropped beside the tray should not make the browser navigate to it.
  ["dragover", "drop"].forEach((t) => window.addEventListener(t, (e) => e.preventDefault()));
}
