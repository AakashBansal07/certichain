"""Populate a running LOCAL Hardhat registry with fictional demo credentials."""
import sys
import subprocess
from pathlib import Path
from urllib.parse import urlparse
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app import create_app
from config import load_config
from routes.portal import generate_pdf
from routes.issue import issue_document
from routes.verify import _respond
import bcrypt

RECORDS = [
 ('Aarav Sharma','B.Tech Computer Science',2026),
 ('Ananya Gupta','B.Tech Mathematics and Computing',2026),
 ('Rohan Mehta','B.Tech Electronics and Communication',2025),
 ('Diya Verma','B.Tech Information Technology',2025),
 ('Kabir Singh','B.Tech Mechanical Engineering',2024),
 ('Ishita Jain','B.Sc Mathematics',2026),
 ('Arjun Malhotra','B.Tech Artificial Intelligence',2026),
 ('Meera Kapoor','M.Sc Data Science',2025),
 ('Vivaan Joshi','B.Tech Civil Engineering',2024),
 ('Sanya Agarwal','MBA',2026),
]

def main():
    cfg = load_config()
    if cfg.chain_id != 31337 or cfg.ipfs_mode != 'mock' or urlparse(cfg.rpc_url).hostname not in ('localhost','127.0.0.1','::1'):
        sys.exit('Demo seeding is restricted to local Hardhat with mock IPFS.')
    app = create_app(cfg)
    svc = app.extensions['svc']
    if not svc.chain.w3.is_connected(): sys.exit('Start Hardhat first.')
    institutions = [('Northfield Institute','registrar@northfield.edu'),('Westbridge College','registrar@westbridge.example.com')]
    for name,email in institutions:
        if not svc.db.university_by_email(email):
            subprocess.run([sys.executable,str(ROOT/'scripts'/'seed_university.py'),'--name',name,'--email',email,'--password','demo1234'],check=True)
        uni=svc.db.university_by_email(email)
        if not svc.chain.is_authorized(uni['wallet_address']):
            sys.exit('Existing university is not authorized on this chain. Use your original running chain or a fresh demo folder.')
    out=ROOT/'demo-certificates'; out.mkdir(exist_ok=True)
    with app.app_context():
        for i,(name,degree,year) in enumerate(RECORDS):
            email=name.lower().replace(' ','.')+'@example.com'
            uni=svc.db.university_by_email(institutions[0 if i<8 else 1][1])
            with svc.db._conn() as c:
                c.execute('INSERT OR IGNORE INTO students VALUES (?,?,?)',(email,name,bcrypt.hashpw(b'DemoStudent@123',bcrypt.gensalt()).decode()))
                old=c.execute('SELECT * FROM issued WHERE student_email=? AND wallet_address=? AND degree=? AND graduation_year=? ORDER BY id LIMIT 1',(email,uni['wallet_address'],degree,year)).fetchone()
            if old:
                digest=old['document_hash']; live=svc.chain.lookup(digest)
                if not live['exists']: sys.exit('Old demo records are missing on chain. Use a fresh demo folder, or restore the original chain.')
                raw=svc.ipfs.read_certificate(old['pdf_cid'])
            else:
                fields=dict(studentName=name,degree=degree,graduationYear=year,studentEmail=email)
                pdf=generate_pdf(fields,uni['name']); raw=pdf.getvalue()
                result=issue_document(uni,fields,pdf); digest=result['document_hash']
                if i in (4,9): svc.chain.revoke(svc.db.decrypt_key(uni['encrypted_key']),digest)
                for _ in range(i%3+1): _respond(digest)
            import hashlib
            if hashlib.sha256(raw).hexdigest()!=digest: sys.exit('Stored PDF failed integrity check.')
            (out/(name.replace(' ','_')+'.pdf')).write_bytes(raw)
            print(f'{name}: {digest[:12]}... ({"existing" if old else "issued"})',flush=True)
    print('Demo ready: 10 students, 2 universities, 10 certificates (2 revoked on a fresh run). PDFs in demo-certificates/.')

if __name__=='__main__': main()
