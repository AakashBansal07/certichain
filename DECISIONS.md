# Decisions and assumptions

Where the blueprint was silent or contradictory, this is what was chosen and why.

| Topic | Decision | Reason |
|---|---|---|
| Student privacy | Public IPFS metadata stores `studentNameHash = sha256(name + salt)`, not the name. Set `PUBLIC_STUDENT_NAME=true` to store the plain name. | The brief says "no PII on-chain" but also put the name in public IPFS JSON. IPFS content is effectively permanent. |
| Student salt | Returned once in the issue response and **not stored**. The university gives it to the student. | If the server kept it, the server could always re-derive the name. |
| Revocation | Added `revokeCertificate`. A revoked hash can never be re-issued. | Registries need a way to correct mistakes without silent edits. |
| `blockNumber` | Stored in the `Certificate` struct. | The verify UI shows it; this avoids scanning logs. |
| Removing a university | Blocks **new** issuing only. Old certificates stay valid and it can still revoke its own. | A de-listed university should not invalidate every graduate it ever certified. |
| Admin handover | Two-step transfer (`beginSuperAdminTransfer` / `acceptSuperAdmin`). | Prevents locking the registry by mistyping an address. |
| Protected route | Email + password (bcrypt) -> 30-minute JWT in the `Authorization` header. The wallet key is stored encrypted (Fernet) and decrypted only in memory to sign. | The brief did not define auth. A header token (not a cookie) avoids CSRF. |
| Key custody | Custodial signing is a demo trade-off. Production: universities sign with their own wallet (MetaMask) and the server never holds keys. | Honest limitation, stated in the README. |
| Duplicate check | Backend asks the contract before pinning to IPFS or spending gas. | Fail early and cheaply. |
| IPFS failure cleanup | If the transaction fails, both pins are removed (best effort). | Avoids orphaned files. |
| Mock IPFS | `IPFS_MODE=mock` stores files in `backend/data/mock_ipfs`. Default in `.env.example`. | Lets the whole project run without a Pinata account. Not decentralised; the footer says so. |
| Styling | Hand-written CSS instead of Tailwind CDN. | The page needs custom drawing (stamps, perforation, crop marks); a CDN would also need a looser Content-Security-Policy. |
| Page thumbnails | No pdf.js preview in the issue form. | Extra dependency and CSP surface for a small gain. |
| "My Certificates" | Read from a local SQLite log, with live status from the chain. | Shows student/degree without publishing them; the chain stays the source of truth for validity. |
