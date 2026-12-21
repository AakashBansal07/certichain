// Client-side fingerprinting. Same SHA-256 the server uses, so the two can be compared.
export const MAX_BYTES = 10 * 1024 * 1024;

export class FileProblem extends Error {}

export async function readPdf(file) {
  if (file.size === 0) throw new FileProblem("That file is empty.");
  if (file.size > MAX_BYTES) throw new FileProblem("That file is larger than 10 MB.");
  const buf = await file.arrayBuffer();
  const magic = new TextDecoder().decode(new Uint8Array(buf, 0, 5));
  if (magic !== "%PDF-") throw new FileProblem("That file is not a PDF.");
  return buf;
}

export async function sha256Hex(buf) {
  if (!globalThis.crypto?.subtle) return null; // needs https or localhost
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
