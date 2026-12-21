"""Create local settings once; never overwrite existing secrets."""
from pathlib import Path
import secrets
root=Path(__file__).resolve().parent.parent
path=root/'.env'
if path.exists():
    print('.env already exists; preserving it. Add ADMIN_EMAIL, ADMIN_PASSWORD and PUBLIC_BASE_URL from .env.example if missing.')
else:
    password=secrets.token_urlsafe(18)
    text=(root/'.env.example').read_text(encoding='utf-8')
    replacements={'JWT_SECRET':secrets.token_hex(32),'KEY_ENCRYPTION_SECRET':secrets.token_hex(32),'ADMIN_PASSWORD':password}
    lines=[f'{line.split("=",1)[0]}={replacements[line.split("=",1)[0]]}' if line.split('=',1)[0] in replacements else line for line in text.splitlines()]
    path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Created .env. Admin email: admin@certichain.local. Admin password is in .env (keep private).')
