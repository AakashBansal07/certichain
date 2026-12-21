# CertiChain

CertiChain is a full-stack academic certificate issuance and verification system backed by an Ethereum smart contract (`CertiChain.sol`), IPFS storage (real via Pinata or local mock mode), a Flask REST API, and a vanilla HTML/CSS/JS web interface.

Only whitelisted universities can anchor or revoke certificate hashes on-chain, while anyone can verify a certificate's authenticity by uploading its PDF, entering its SHA-256 hash, or scanning its QR code. No personally identifiable information (PII) is stored on-chain.

> **Prototype notice:** University and admin wallet private keys are server-managed (encrypted at rest with Fernet in SQLite) for convenience. In a production deployment, universities should sign transactions client-side with their own wallets (e.g., MetaMask), and secrets should be managed outside `.env` files behind HTTPS.

---

## Features

- **Tamper-evident on-chain registry (`contracts/CertiChain.sol`)**
  - Stores only `isValid`, `ipfsCID`, `timestamp`, `issuer`, and `blockNumber` keyed by the PDF's SHA-256 hash.
  - Role-based access control: `superAdmin` manages the university whitelist; authorized universities issue and revoke certificates.
  - Two-step admin ownership handover (`beginSuperAdminTransfer` / `acceptSuperAdmin`).
  - Revoked certificate hashes can never be re-issued; removing a university only blocks *new* issuances while keeping past certificates valid and revocable by their original issuer.
- **Privacy-preserving IPFS storage**
  - Uploaded and generated PDFs are Fernet-encrypted before being pinned to IPFS.
  - Public metadata JSON stores a salted hash (`studentNameHash = sha256(name + salt)`) by default (`PUBLIC_STUDENT_NAME=false`). The salt is returned once on issuance and never stored by the server.
  - Supports **Pinata** (`IPFS_MODE=pinata`) with retry/backoff and best-effort unpinning on failed transactions, or offline **mock mode** (`IPFS_MODE=mock`).
- **Role-separated web portals**
  - **Public Verifier (`/`)** — Upload a PDF (stream-hashed, never stored) or look up a SHA-256 hash / QR link (`/?hash=<digest>`).
  - **University Portal (`/portal.html?role=university` & `/issue.html`)** — Upload & issue PDFs, generate styled PDF certificates via ReportLab, bulk-issue 1–10 certificates from CSV (`frontend/bulk-sample.csv`), view status/monthly/verification analytics, download PDFs, generate QR codes, inspect transactions, and revoke certificates.
  - **Student Portal (`/portal.html?role=student`)** — View assigned certificates, download integrity-checked PDFs, and display verification QR codes.
  - **Admin Portal (`/portal.html?role=admin`)** — Approve, suspend, and re-authorize university wallets (auto-funded with 1 test ETH on local Hardhat) and create student accounts.
- **Security & reliability**
  - Short-lived (30-minute) HS256 JWTs passed in the `Authorization: Bearer` header (no cookie CSRF surface).
  - bcrypt password hashing, per-route rate limiting (`Flask-Limiter`), strict Content-Security-Policy, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`.
  - Dark mode toggle across all pages and zero external JS/CSS framework dependencies.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Smart Contract | Solidity `0.8.24`, Hardhat `2.22`, `@nomicfoundation/hardhat-toolbox` |
| Backend | Python 3.11/3.12, Flask `3.0.3`, Web3.py `7.4.0`, SQLite, PyJWT, bcrypt, Fernet (`cryptography`), ReportLab, `qrcode[pil]`, Flask-Limiter |
| Storage | IPFS via Pinata API or local mock directory (`backend/data/mock_ipfs`) |
| Frontend | Vanilla HTML, hand-written CSS, ES JavaScript served directly by Flask |

---

## Project Structure

```text
certichain/
├── contracts/
│   └── CertiChain.sol          # Smart contract registry
├── test/
│   └── CertiChain.test.js      # Hardhat smart contract tests
├── scripts/
│   ├── deploy.js               # Deploys contract & writes ABI + deployment.json
│   ├── setup_env.py            # Generates .env with fresh secrets (never overwrites)
│   ├── seed_university.py      # Creates & whitelists a single university account
│   ├── seed_demo.py            # Populates demo universities, students & certificates
│   └── dev.sh                  # One-command local dev script (Bash / Linux / macOS)
├── backend/
│   ├── app.py                  # Flask app factory (serves API + frontend on :5000)
│   ├── config.py               # Environment config loader
│   ├── extensions.py           # Flask-Limiter setup
│   ├── requirements.txt        # Python dependencies
│   ├── contract/               # Generated CertiChain.json ABI & deployment.json
│   ├── data/                   # SQLite DB & mock_ipfs storage
│   ├── routes/
│   │   ├── auth.py             # University JWT login & /auth/me
│   │   ├── issue.py            # Issue, list & revoke endpoints
│   │   ├── verify.py           # Public verify, health & mock IPFS endpoints
│   │   └── portal.py           # Admin, university & student portal routes, QR, bulk CSV
│   ├── services/
│   │   ├── chain.py            # Web3 contract interaction service
│   │   ├── db.py               # SQLite layer & Fernet wallet key encryption
│   │   ├── hashing.py          # PDF magic-byte check & SHA-256 hashing
│   │   └── ipfs.py             # Pinata / mock IPFS + Fernet PDF encryption
│   ├── utils/                  # Error handlers & input validators
│   └── tests/                  # pytest unit & API tests
├── frontend/
│   ├── index.html              # Public certificate verifier
│   ├── issue.html              # Dedicated university issuance page
│   ├── portal.html             # Role-based Admin / University / Student portal
│   ├── bulk-sample.csv         # Sample CSV for bulk issuance
│   ├── css/                    # app.css, dashboard.css, upgrade.css
│   └── js/                     # api.js, hash.js, issue.js, portal.js, stamps.js, theme.js, ui.js, verify.js
├── demo-certificates/          # Sample PDFs exported by seed_demo.py
├── .env.example                # Environment variable template
├── hardhat.config.js           # Hardhat & network configuration
├── package.json                # Node scripts & dev dependencies
├── DECISIONS.md                # Design decisions & trade-offs
├── DEMO_SETUP.md               # Populated demo setup instructions
└── WINDOWS_SETUP.md            # Detailed Windows PowerShell setup guide
```

---

## Quick Start

### Prerequisites

- **Node.js** (22 LTS recommended) & npm
- **Python** 3.11 or 3.12

### Option A: One-command setup (Linux / macOS / Git Bash)

```bash
npm ci
python3 -m pip install -r backend/requirements.txt
bash scripts/dev.sh
```

This creates `.env` with fresh secrets (if missing), starts a local Hardhat node, deploys the contract, seeds a demo university, and launches Flask at `http://localhost:5000`.

### Option B: Windows (PowerShell)

1. **Install dependencies and generate `.env` (once):**

```powershell
npm ci
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\venv\Scripts\python.exe scripts/setup_env.py
```

2. **Terminal 1 — start the local blockchain (keep running):**

```powershell
npm run node
```

3. **Terminal 2 — deploy, seed, and start Flask:**

```powershell
npm run deploy:local
.\venv\Scripts\python.exe scripts/seed_university.py --name "Northfield Institute" --email registrar@northfield.edu --password demo1234
.\venv\Scripts\python.exe backend/app.py
```

> To load the full populated demo dataset instead (2 universities, 10 students, and 10 on-chain certificates — 8 valid and 2 revoked), replace `seed_university.py` with:
> ```powershell
> .\venv\Scripts\python.exe scripts/seed_demo.py
> ```

4. Open **http://localhost:5000**.

### Default Local Credentials (Never use in production)

| Role | URL | Email | Password |
| --- | --- | --- | --- |
| Admin | `/portal.html?role=admin` | `admin@certichain.local` | Generated `ADMIN_PASSWORD` in `.env` |
| University (Northfield) | `/portal.html?role=university` | `registrar@northfield.edu` | `demo1234` |
| University (Westbridge, `seed_demo.py`) | `/portal.html?role=university` | `registrar@westbridge.example.com` | `demo1234` |
| Student (`seed_demo.py`) | `/portal.html?role=student` | `aarav.sharma@example.com` | `DemoStudent@123` |

---

## Configuration (`.env`)

Copy `.env.example` to `.env` (or run `python scripts/setup_env.py`).

| Variable | Description | Default |
| --- | --- | --- |
| `RPC_URL` | Ethereum JSON-RPC URL | `http://127.0.0.1:8545` |
| `CHAIN_ID` | Network chain ID (`31337` for local Hardhat, `11155111` for Sepolia) | `31337` |
| `CONTRACT_ADDRESS` | Optional override; normally read from `backend/contract/deployment.json` | *(auto)* |
| `DEPLOYER_PRIVATE_KEY` | SuperAdmin wallet private key (used for deploy & whitelisting) | Hardhat account #0 |
| `SEPOLIA_RPC_URL` | RPC URL for Sepolia deployment | *(empty)* |
| `EXPLORER_TX_URL` | Base URL prepended to tx hashes (e.g., `https://sepolia.etherscan.io/tx/`) | *(empty)* |
| `JWT_SECRET` | **Required.** Secret for signing 30-minute JWTs | *(generated)* |
| `KEY_ENCRYPTION_SECRET` | **Required.** Passphrase used to derive Fernet keys for wallets & PDFs | *(generated)* |
| `FRONTEND_ORIGIN` | Allowed CORS origin for `/api/*` | `http://localhost:5000` |
| `MAX_UPLOAD_MB` | Maximum PDF upload size | `10` |
| `RATE_LIMIT_ENABLED` | Enable Flask-Limiter rate limits | `true` |
| `PUBLIC_STUDENT_NAME` | `false` stores salted SHA-256 hash on IPFS; `true` stores plaintext name | `false` |
| `IPFS_MODE` | `mock` (local disk) or `pinata` (real IPFS) | `mock` |
| `PINATA_JWT` | Required when `IPFS_MODE=pinata` | *(empty)* |
| `IPFS_GATEWAY` | Gateway prefix for IPFS links | `https://gateway.pinata.cloud/ipfs/` |
| `ADMIN_EMAIL` | Portal administrator email | `admin@certichain.local` |
| `ADMIN_PASSWORD` | Portal administrator password (min 12 bytes; empty disables login) | *(generated)* |
| `PUBLIC_BASE_URL` | Base URL encoded into verification QR codes | `http://localhost:5000` |
| `DB_PATH` | Optional override for SQLite database path | `backend/data/certichain.db` |

> **Warning:** Hardhat's config explicitly rejects using Hardhat's public demo private key with `SEPOLIA_RPC_URL`. Always use a dedicated testnet wallet on Sepolia.

---

## Deploying to Sepolia & Pinata

Update `.env` with a dedicated Sepolia wallet, RPC URL, and Pinata JWT:

```dotenv
SEPOLIA_RPC_URL=https://YOUR_SEPOLIA_RPC
RPC_URL=https://YOUR_SEPOLIA_RPC
CHAIN_ID=11155111
DEPLOYER_PRIVATE_KEY=YOUR_DEDICATED_TESTNET_PRIVATE_KEY
CONTRACT_ADDRESS=
EXPLORER_TX_URL=https://sepolia.etherscan.io/tx/
IPFS_MODE=pinata
PINATA_JWT=YOUR_PINATA_JWT
IPFS_GATEWAY=https://gateway.pinata.cloud/ipfs/
DB_PATH=backend/data/sepolia.db
PUBLIC_STUDENT_NAME=false
```

Then deploy, seed a university, fund its printed wallet address with Sepolia ETH, and start the backend:

```bash
npm run deploy:sepolia
python scripts/seed_university.py --name "Your University" --email registrar@example.edu --password "a-strong-password"
python backend/app.py
```

---

## API Overview (`/api/v1`)

### Public
| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/verify` | Upload a PDF (`multipart/form-data`) to verify its hash on-chain |
| `GET` | `/verify/<doc_hash>` | Verify a certificate by its 64-char hex SHA-256 hash |
| `GET` | `/health` | Chain connectivity status and active `ipfsMode` |
| `GET` | `/ipfs/<cid>` | Serves mock IPFS metadata JSON (when `IPFS_MODE=mock`) |
| `GET` | `/portal/qr/<digest>` | Returns a PNG QR code linking to `PUBLIC_BASE_URL/?hash=<digest>` |
| `GET` | `/portal/transaction/<tx>` | Fetches receipt metadata for a CertiChain transaction |

### Authentication
| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/auth/login` | University login; returns JWT + profile |
| `GET` | `/auth/me` | Returns authenticated university details |
| `POST` | `/portal/login/<role>` | Login for `admin` or `student` roles; returns JWT |

### University (Bearer JWT — `university`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/issue` | Upload PDF + metadata (`studentName`, `degree`, `graduationYear`, optional `studentEmail`) and anchor on-chain |
| `GET` | `/certificates` | List certificates issued by this university with live on-chain status |
| `POST` | `/certificates/<doc_hash>/revoke` | Revoke a certificate issued by this university |
| `GET` | `/portal/university/dashboard` | Full dashboard data (items, status counts, monthly counts, total verifications) |
| `POST` | `/portal/university/generate` | Generate a PDF certificate and issue it on-chain |
| `POST` | `/portal/university/bulk` | Bulk-issue 1–10 certificates from a CSV upload |
| `GET` | `/portal/university/download/<digest>` | Decrypt, verify SHA-256, and download an issued PDF |

### Student (Bearer JWT — `student`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/portal/student/certificates` | List certificates assigned to the signed-in student |
| `GET` | `/portal/student/download/<digest>` | Decrypt, verify SHA-256, and download an assigned PDF |

### Admin (Bearer JWT — `admin`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/portal/admin/universities` | List registered universities and live on-chain authorization status |
| `POST` | `/portal/admin/universities` | Create & whitelist a new university wallet (auto-funds 1 ETH on chain `31337`) |
| `POST` | `/portal/admin/universities/<wallet>/authorization` | Authorize or suspend a university (`{"enabled": true/false}`) |
| `POST` | `/portal/admin/students` | Create a student portal account (12–72 byte password required) |

---

## npm Scripts

| Command | Description |
| --- | --- |
| `npm run node` | Start local Hardhat node at `http://127.0.0.1:8545` |
| `npm run compile` | Compile `contracts/CertiChain.sol` |
| `npm test` | Run Hardhat smart contract tests |
| `npm run coverage` | Run Solidity test coverage |
| `npm run deploy:local` | Deploy contract to `localhost` and update `backend/contract/` |
| `npm run deploy:sepolia` | Deploy contract to Sepolia and update `backend/contract/` |

*(Tip: set `USE_SOLCJS=1` if the native solc binary cannot be downloaded on restricted networks.)*

---

## Running Tests

```powershell
# Smart contract tests
npm test

# Backend unit & API tests (with local contract deployed & configured)
.\venv\Scripts\python.exe -m pytest backend/tests -q
```

---

## Design Decisions & Limitations

See [DECISIONS.md](DECISIONS.md) for the full list of architecture choices. Key highlights:

- **Custodial signing** is a demo trade-off; university private keys are Fernet-encrypted in SQLite and decrypted only in memory when signing. Losing `KEY_ENCRYPTION_SECRET` prevents recovering wallets or encrypted PDFs.
- **Hardhat state is ephemeral**; restarting `npm run node` clears the chain. Back up or reset `backend/data/certichain.db` before redeploying and re-seeding locally.
- **Not found ≠ tampered**; modifying a PDF changes its SHA-256 hash so verification reports `not_found`. A QR code verifies the registered fingerprint, not the physical paper document.
- **IPFS pinning is not a deletion guarantee**; keep `PUBLIC_STUDENT_NAME=false` for student privacy.

---

## Additional Docs

- [DECISIONS.md](DECISIONS.md) — design decisions and assumptions
- [WINDOWS_SETUP.md](WINDOWS_SETUP.md) — step-by-step Windows setup and demo walkthrough
- [DEMO_SETUP.md](DEMO_SETUP.md) — populated demo dataset instructions

---

## License

This project is licensed under the [MIT License](LICENSE) — Copyright © 2026 Aakash Bansal.