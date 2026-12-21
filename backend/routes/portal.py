"""Role-separated portals and authenticated certificate downloads."""
import csv
import datetime as dt
import functools
import hashlib
import hmac
import io
import os
import re
import secrets
from collections import Counter

import bcrypt
import jwt
import qrcode
from eth_account import Account
from web3 import Web3
from flask import Blueprint, current_app, g, jsonify, request, send_file
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import landscape, A4
from extensions import limiter
from routes.auth import require_auth
from routes.issue import issue_document
from utils.errors import ApiError, forbidden, not_found, unauthenticated
from utils.validators import clean_hash, clean_text, clean_year

bp = Blueprint('portal', __name__)

def svc():
    return current_app.extensions['svc']

def validate_email(email):
    if len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ApiError('EMAIL', 'Enter a valid email address.')
    return email

def student_exists(email):
    with svc().db._conn() as c:
        return c.execute('SELECT 1 FROM students WHERE email=?', (email,)).fetchone() is not None

def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError('INPUT', 'Expected JSON object.')
    return data

def password_hash(password):
    if not 12 <= len(password.encode()) <= 72:
        raise ApiError('PASSWORD', 'Password must be 12–72 UTF-8 bytes.')
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def role_required(role):
    def deco(fn):
        @functools.wraps(fn)
        def wrapped(*a, **kw):
            header = request.headers.get('Authorization', '')
            try:
                if not header.startswith('Bearer '): raise ValueError()
                claims = jwt.decode(header[7:], svc().cfg.jwt_secret, algorithms=['HS256'], options={'require':['sub','exp','role']})
                if claims['role'] != role: raise ValueError()
            except (ValueError, jwt.InvalidTokenError):
                raise unauthenticated()
            g.portal_user = claims['sub']
            return fn(*a, **kw)
        return wrapped
    return deco

@bp.post('/portal/login/<role>')
@limiter.limit('5 per minute')
def login(role):
    data = body(); email = str(data.get('email','')).strip().lower(); pw = str(data.get('password',''))
    ok = False
    if role == 'admin':
        configured = os.getenv('ADMIN_PASSWORD','')
        ok = len(configured.encode()) >= 12 and email == os.getenv('ADMIN_EMAIL','').lower() and hmac.compare_digest(pw.encode(), configured.encode())
    elif role == 'student':
        with svc().db._conn() as c:
            row = c.execute('SELECT password_hash FROM students WHERE email=?',(email,)).fetchone()
        ok = bool(row and len(pw.encode()) <= 72 and bcrypt.checkpw(pw.encode(),row[0].encode()))
    if not ok: raise unauthenticated('Email or password incorrect.')
    now = dt.datetime.now(dt.timezone.utc)
    return jsonify(token=jwt.encode({'sub':email,'role':role,'iat':now,'exp':now+dt.timedelta(minutes=30)},svc().cfg.jwt_secret,algorithm='HS256'))

@bp.get('/portal/admin/universities')
@role_required('admin')
def universities():
    with svc().db._conn() as c:
        rows = c.execute('SELECT name,email,wallet_address FROM universities').fetchall()
    return jsonify(items=[dict(r, authorized=svc().chain.is_authorized(r['wallet_address'])) for r in rows])

def admin_key():
    key = os.getenv('DEPLOYER_PRIVATE_KEY','')
    if not key or Account.from_key(key).address.lower() != svc().chain.contract.functions.superAdmin().call().lower():
        raise forbidden('Configured wallet is not the contract administrator.')
    return key

@bp.post('/portal/admin/universities')
@role_required('admin')
@limiter.limit('5 per minute')
def add_uni():
    data = body(); email = validate_email(str(data.get('email','')).strip().lower()); name = clean_text(data.get('name'),'name'); pw = password_hash(str(data.get('password','')))
    if svc().db.university_by_email(email): raise ApiError('DUPLICATE','University exists.',409)
    key = admin_key(); wallet = Account.create(); chain = svc().chain
    result = chain._send(key,chain.contract.functions.addUniversity(wallet.address))
    svc().db.create_university(name,email,pw,wallet.address,wallet.key.hex())
    message = 'Approved. Fund this wallet with test ETH before issuing.'
    if svc().cfg.chain_id == 31337:
        try:
            admin = Account.from_key(key); w3 = chain.w3
            with chain._locks[admin.address]:
                tx = {"from":admin.address,"to":wallet.address,"value":Web3.to_wei(1,"ether"),"nonce":w3.eth.get_transaction_count(admin.address,"pending"),"chainId":31337,"gas":21000,"gasPrice":w3.eth.gas_price}
                signed=admin.sign_transaction(tx)
                receipt=w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(signed.raw_transaction),timeout=120)
                if receipt['status']==1: message='Approved and funded with 1 local test ETH.'
        except Exception: current_app.logger.exception('Local wallet funding failed')
    return jsonify(wallet=wallet.address,tx_hash=result['tx_hash'],message=message)

@bp.post('/portal/admin/universities/<wallet>/authorization')
@role_required('admin')
@limiter.limit('5 per minute')
def toggle_uni(wallet):
    row = svc().db.university_by_wallet(wallet)
    if not row: raise not_found()
    enabled = body().get('enabled')
    if not isinstance(enabled,bool): raise ApiError('INPUT','Expected boolean enabled.')
    address = svc().chain.w3.to_checksum_address(row['wallet_address'])
    fn = svc().chain.contract.functions.addUniversity if enabled else svc().chain.contract.functions.removeUniversity
    return jsonify(svc().chain._send(admin_key(),fn(address)))

@bp.post('/portal/admin/students')
@role_required('admin')
@limiter.limit('10 per minute')
def add_student():
    data = body(); email = validate_email(str(data.get('email','')).strip().lower()); name = clean_text(data.get('name'),'name'); pw = password_hash(str(data.get('password','')))
    with svc().db._conn() as c:
        if c.execute('SELECT 1 FROM students WHERE email=?',(email,)).fetchone(): raise ApiError('DUPLICATE','Student exists.',409)
        c.execute('INSERT INTO students VALUES (?,?,?)',(email,name,pw))
    return jsonify(status='success'),201

def rows_for(role, identity):
    column = 'wallet_address' if role == 'university' else 'student_email'
    with svc().db._conn() as c:
        rows = c.execute(f'SELECT issued.*, COALESCE(v.count,0) AS verifications FROM issued LEFT JOIN verification_counts v USING(document_hash) WHERE lower({column})=lower(?) ORDER BY id DESC',(identity,)).fetchall()
    items=[]
    for r in rows:
        live=svc().chain.lookup(r['document_hash'])
        item={k:r[k] for k in ('document_hash','student_name','degree','graduation_year','created_at','tx_hash','verifications','student_email')}
        item.update(status='valid' if live['is_valid'] else ('revoked' if live['exists'] else 'not_found'),block_number=live['block_number'],issuer=live['issuer'],tx_url=svc().cfg.explorer_tx_url+r['tx_hash'] if svc().cfg.explorer_tx_url else None)
        items.append(item)
    return items

@bp.get('/portal/university/dashboard')
@require_auth
def dashboard():
    items=rows_for('university',g.university['wallet_address'])
    return jsonify(items=items, counts=dict(Counter(x['status'] for x in items)),monthly=dict(Counter(x['created_at'][:7] for x in items)),total=len(items),verifications=sum(x['verifications'] for x in items))

@bp.get('/portal/student/certificates')
@role_required('student')
def student_certs():
    return jsonify(items=rows_for('student',g.portal_user))

@bp.get('/portal/<role>/download/<digest>')
@limiter.limit('30 per minute')
def download(role,digest):
    if role == 'university':
        return require_auth(lambda: download_owned(digest,'wallet_address',g.university['wallet_address']))()
    if role == 'student':
        return role_required('student')(lambda: download_owned(digest,'student_email',g.portal_user))()
    raise not_found()

def download_owned(digest,column,identity):
    digest=clean_hash(digest)
    with svc().db._conn() as c:
        row=c.execute(f'SELECT pdf_cid FROM issued WHERE document_hash=? AND lower({column})=lower(?)',(digest,identity)).fetchone()
    if not row: raise not_found()
    raw=svc().ipfs.read_certificate(row['pdf_cid'])
    if hashlib.sha256(raw).hexdigest()!=digest: raise ApiError('INTEGRITY','Stored PDF does not match the issued fingerprint.',502)
    response=send_file(io.BytesIO(raw),mimetype='application/pdf',as_attachment=True,download_name='certificate.pdf'); response.headers['Cache-Control']='no-store'; return response

@bp.get('/portal/qr/<digest>')
@limiter.limit('60 per minute')
def qr(digest):
    digest=clean_hash(digest)
    if not svc().chain.lookup(digest)['exists']: raise not_found()
    url=os.getenv('PUBLIC_BASE_URL','http://localhost:5000').rstrip('/')+'/?hash='+digest
    image=qrcode.make(url); out=io.BytesIO(); image.save(out,format='PNG'); out.seek(0)
    return send_file(out,mimetype='image/png',download_name='verification-qr.png')

def generate_pdf(fields, institution):
    name=clean_text(fields.get('studentName'),'studentName'); degree=clean_text(fields.get('degree'),'degree'); year=clean_year(fields.get('graduationYear'))
    out=io.BytesIO(); doc=canvas.Canvas(out,pagesize=landscape(A4)); w,h=landscape(A4)
    doc.setStrokeColorRGB(.12,.25,.4); doc.setLineWidth(4); doc.rect(32,32,w-64,h-64); doc.setLineWidth(1); doc.rect(42,42,w-84,h-84)
    for y,size,line in [(h-100,24,institution),(h-160,32,'CERTIFICATE OF ACHIEVEMENT'),(h-218,14,'This certifies that'),(h-275,28,name),(h-320,15,'has been awarded'),(h-362,22,degree),(h-404,16,f'Graduation year: {year}'),(75,10,'Credential reference: '+secrets.token_hex(12))]:
        from reportlab.pdfbase.pdfmetrics import stringWidth
        while stringWidth(line,'Helvetica',size)>w-120 and size>6: size-=1
        doc.setFont('Helvetica',size); doc.drawCentredString(w/2,y,line)
    doc.showPage(); doc.save(); out.seek(0); return out

@bp.post('/portal/university/generate')
@require_auth
@limiter.limit('10 per minute')
def generate():
    fields=body(); return jsonify(issue_document(g.university,fields,generate_pdf(fields,g.university['name']))),201

@bp.post('/portal/university/bulk')
@require_auth
@limiter.limit('2 per minute')
def bulk():
    upload=request.files.get('csv')
    if not upload: raise ApiError('CSV','Attach CSV.')
    try: reader=csv.DictReader(io.StringIO(upload.read(65537).decode('utf-8-sig'))); rows=list(reader)
    except (UnicodeError,csv.Error): raise ApiError('CSV','Invalid UTF-8 CSV.')
    if not reader.fieldnames or not {'studentName','degree','graduationYear'}.issubset(reader.fieldnames) or not 1<=len(rows)<=10: raise ApiError('CSV','Use required headers and 1–10 rows.')
    results=[]
    for i,fields in enumerate(rows,2):
        try: results.append(dict(row=i,**issue_document(g.university,fields,generate_pdf(fields,g.university['name']))))
        except ApiError as exc: results.append(dict(row=i,status='error',message=exc.message))
        except Exception: current_app.logger.exception('Bulk row failed'); results.append(dict(row=i,status='error',message='Unexpected error; check registry before retrying.'))
    return jsonify(items=results)

@bp.get('/portal/transaction/<tx>')
@limiter.limit('30 per minute')
def transaction(tx):
    tx='0x'+clean_hash(tx)
    from web3.exceptions import TransactionNotFound
    try:
        chain=svc().chain; receipt=chain.w3.eth.get_transaction_receipt(tx); transaction=chain.w3.eth.get_transaction(tx)
    except TransactionNotFound: raise not_found('Transaction not found.')
    if not receipt['to'] or receipt['to'].lower()!=chain.contract.address.lower(): raise not_found('Not a CertiChain transaction.')
    return jsonify(tx_hash=tx,block_number=receipt['blockNumber'],status='success' if receipt['status']==1 else 'reverted',sender=transaction['from'],contract=receipt['to'],gas_used=receipt['gasUsed'],chain_id=chain.cfg.chain_id,tx_url=chain.cfg.explorer_tx_url+tx if chain.cfg.explorer_tx_url else None)
