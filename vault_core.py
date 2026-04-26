"""
vault_core.py
Core logic: encryption, key rotation, email, file vault, notes vault
"""

import os, json, time, hashlib, smtplib, secrets, string, threading, base64
from pathlib import Path
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent
CONFIG_F  = BASE_DIR / "config.json"
VAULT_DIR = BASE_DIR / "vault_data"
NOTES_DIR = BASE_DIR / "notes_data"
VAULT_DIR.mkdir(exist_ok=True)
NOTES_DIR.mkdir(exist_ok=True)

# ── Crypto helpers ─────────────────────────────────────────────────────────

def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32,
        salt=salt, iterations=480_000,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode()))

def _fernet(password: str, salt_b64: str) -> Fernet:
    return Fernet(_derive_key(password, base64.b64decode(salt_b64)))

def hash_pw(password: str, salt: str = None):
    if not salt:
        salt = secrets.token_hex(16)
    return hashlib.sha256((salt + password).encode()).hexdigest(), salt

def gen_code(length=6) -> str:
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(length))

# ── Config ─────────────────────────────────────────────────────────────────

def load_cfg() -> dict:
    if CONFIG_F.exists():
        with open(CONFIG_F) as f:
            return json.load(f)
    return {}

def save_cfg(data: dict):
    with open(CONFIG_F, "w") as f:
        json.dump(data, f, indent=2)

def is_setup_done() -> bool:
    c = load_cfg()
    return bool(c.get("email") and c.get("pw_hash"))

# ── Setup ──────────────────────────────────────────────────────────────────

def setup_account(email: str, master_pw: str, smtp: dict) -> bool:
    pw_hash, pw_salt = hash_pw(master_pw)
    fernet_salt      = base64.b64encode(secrets.token_bytes(16)).decode()
    daily_key        = gen_code(12)
    expires          = (datetime.now() + timedelta(hours=24)).isoformat()
    save_cfg({
        "email":       email,
        "pw_hash":     pw_hash,
        "pw_salt":     pw_salt,
        "fernet_salt": fernet_salt,
        "key_hash":    hashlib.sha256(daily_key.encode()).hexdigest(),
        "key_expires": expires,
        "smtp":        smtp,
    })
    return send_key_email(email, daily_key, smtp)

# ── Auth ───────────────────────────────────────────────────────────────────

def verify_master(pw: str) -> bool:
    c = load_cfg()
    h, _ = hash_pw(pw, c["pw_salt"])
    return h == c["pw_hash"]

def verify_daily_key(key: str) -> bool:
    c = load_cfg()
    if datetime.fromisoformat(c["key_expires"]) < datetime.now():
        rotate_key()
        c = load_cfg()
    return hashlib.sha256(key.encode()).hexdigest() == c["key_hash"]

def rotate_key():
    c   = load_cfg()
    key = gen_code(12)
    c["key_hash"]    = hashlib.sha256(key.encode()).hexdigest()
    c["key_expires"] = (datetime.now() + timedelta(hours=24)).isoformat()
    save_cfg(c)
    send_key_email(c["email"], key, c["smtp"])

def key_expires_in() -> str:
    c = load_cfg()
    if not c.get("key_expires"):
        return "unknown"
    delta = datetime.fromisoformat(c["key_expires"]) - datetime.now()
    if delta.total_seconds() <= 0:
        return "expired"
    h, m = divmod(int(delta.total_seconds()), 3600)
    m = m // 60
    return f"{h}h {m}m"

# ── Email ──────────────────────────────────────────────────────────────────

def _card(accent: str, icon: str, heading: str, body_html: str) -> str:
    return f"""<div style="font-family:Consolas,monospace;background:#0f0f0f;color:#e8e8e8;padding:36px;border-radius:14px;max-width:440px">
  <p style="color:{accent};font-size:20px;margin:0 0 14px">{icon} VaultBox</p>
  <p style="color:#888;font-size:13px;margin:0 0 10px">{heading}</p>
  {body_html}
  <p style="color:#444;font-size:11px;margin:20px 0 0">VaultBox &mdash; keep it locked.</p>
</div>"""

def _code_block(code: str) -> str:
    return f'<div style="background:#1a1a1a;border:1px solid #2e2e2e;border-radius:8px;padding:20px;font-size:28px;letter-spacing:6px;text-align:center;color:#fff">{code}</div>'

def _send(to: str, subject: str, plain: str, html: str, smtp: dict) -> bool:
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = smtp["user"]
        msg["To"]      = to
        msg.attach(MIMEText(plain, "plain"))
        msg.attach(MIMEText(html,  "html"))
        with smtplib.SMTP_SSL(smtp["host"], smtp["port"]) as s:
            s.login(smtp["user"], smtp["password"])
            s.sendmail(smtp["user"], to, msg.as_string())
        return True
    except Exception as e:
        print(f"[Email] {e}")
        return False

def send_key_email(to: str, key: str, smtp: dict) -> bool:
    return _send(to, "🔑 Your VaultBox Daily Key",
        f"Today's vault key: {key}\nExpires in 24 hours.",
        _card("#7DF9C4", "🔑", "Your daily access key:", _code_block(key) +
              '<p style="color:#555;font-size:11px;margin:12px 0 0">Expires in 24 hours. Do not share.</p>'),
        smtp)

def send_verification_email(to: str, code: str, smtp: dict) -> bool:
    return _send(to, "🔐 VaultBox — Email Change Code",
        f"Email change code: {code}\nExpires in 10 minutes.",
        _card("#F97D7D", "🔐", "Email change verification code:", _code_block(code) +
              '<p style="color:#555;font-size:11px;margin:12px 0 0">Expires in 10 min. Ignore if you didn\'t request this.</p>'),
        smtp)

def send_notes_reset_email(to: str, code: str, smtp: dict) -> bool:
    return _send(to, "📝 VaultBox — Note Password Reset",
        f"Note reset code: {code}\nExpires in 10 minutes.",
        _card("#F9D97D", "📝", "Note password reset code:", _code_block(code) +
              '<p style="color:#555;font-size:11px;margin:12px 0 0">Expires in 10 min. Note content will be cleared on reset.</p>'),
        smtp)

# ── Change email (2-step) ──────────────────────────────────────────────────
_pending_email = {}

def request_email_change(new_email: str) -> bool:
    global _pending_email
    c    = load_cfg()
    code = gen_code(6)
    _pending_email = {
        "code_hash": hashlib.sha256(code.encode()).hexdigest(),
        "new_email": new_email,
        "expires":   (datetime.now() + timedelta(minutes=10)).isoformat(),
    }
    return send_verification_email(c["email"], code, c["smtp"])

def confirm_email_change(code: str) -> bool:
    global _pending_email
    if not _pending_email:
        return False
    if datetime.fromisoformat(_pending_email["expires"]) < datetime.now():
        _pending_email = {}
        return False
    if hashlib.sha256(code.encode()).hexdigest() != _pending_email["code_hash"]:
        return False
    c          = load_cfg()
    c["email"] = _pending_email["new_email"]
    save_cfg(c)
    _pending_email = {}
    return True

# ── File Vault ─────────────────────────────────────────────────────────────

def add_file(src: str, master_pw: str, subfolder: str = "") -> bool:
    try:
        c       = load_cfg()
        fer     = _fernet(master_pw, c["fernet_salt"])
        src     = Path(src)
        dst_dir = VAULT_DIR / subfolder if subfolder else VAULT_DIR
        dst_dir.mkdir(parents=True, exist_ok=True)
        (dst_dir / (src.name + ".enc")).write_bytes(fer.encrypt(src.read_bytes()))
        return True
    except Exception as e:
        print(f"[add_file] {e}")
        return False

def add_folder(folder: str, master_pw: str) -> bool:
    try:
        folder = Path(folder)
        for item in folder.rglob("*"):
            if item.is_file():
                rel = item.relative_to(folder.parent)
                sub = str(Path(*list(rel.parts)[:-1])) if len(rel.parts) > 1 else ""
                add_file(str(item), master_pw, sub)
        return True
    except Exception as e:
        print(f"[add_folder] {e}")
        return False

def list_vault() -> list:
    items = []
    for p in VAULT_DIR.rglob("*.enc"):
        rel = p.relative_to(VAULT_DIR)
        items.append({
            "name":      rel.with_suffix("").name,
            "rel_path":  str(rel),
            "full_path": str(p),
            "size_kb":   round(p.stat().st_size / 1024, 1),
            "modified":  datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
        })
    return sorted(items, key=lambda x: x["modified"], reverse=True)

def export_file(enc_path: str, dest_dir: str, master_pw: str) -> bool:
    try:
        c   = load_cfg()
        fer = _fernet(master_pw, c["fernet_salt"])
        enc = Path(enc_path)
        (Path(dest_dir) / enc.stem).write_bytes(fer.decrypt(enc.read_bytes()))
        return True
    except (InvalidToken, Exception) as e:
        print(f"[export_file] {e}")
        return False

def delete_vault_file(enc_path: str) -> bool:
    try:
        Path(enc_path).unlink()
        return True
    except Exception as e:
        print(f"[delete] {e}")
        return False

# ── Notes ──────────────────────────────────────────────────────────────────
# Each note stored as notes_data/<safe_title>.json
# { title, pw_hash, pw_salt, note_salt, content_enc }

def list_notes() -> list:
    notes = []
    for p in NOTES_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text())
            notes.append({
                "title":    d.get("title", p.stem),
                "file":     str(p),
                "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
        except:
            pass
    return sorted(notes, key=lambda x: x["modified"], reverse=True)

def _safe_name(title: str) -> str:
    return "".join(c for c in title if c.isalnum() or c in " _-")[:40].strip()

def note_exists(title: str) -> bool:
    return (NOTES_DIR / f"{_safe_name(title)}.json").exists()

def create_note(title: str, content: str, note_pw: str) -> bool:
    try:
        pw_hash, pw_salt = hash_pw(note_pw)
        note_salt        = base64.b64encode(secrets.token_bytes(16)).decode()
        fer              = _fernet(note_pw, note_salt)
        enc              = base64.b64encode(fer.encrypt(content.encode())).decode()
        path             = NOTES_DIR / f"{_safe_name(title)}.json"
        path.write_text(json.dumps({
            "title":       title,
            "pw_hash":     pw_hash,
            "pw_salt":     pw_salt,
            "note_salt":   note_salt,
            "content_enc": enc,
        }, indent=2))
        return True
    except Exception as e:
        print(f"[create_note] {e}")
        return False

def read_note(note_file: str, note_pw: str):
    """Returns content string, or None if wrong password."""
    try:
        d = json.loads(Path(note_file).read_text())
        h, _ = hash_pw(note_pw, d["pw_salt"])
        if h != d["pw_hash"]:
            return None
        return _fernet(note_pw, d["note_salt"]).decrypt(base64.b64decode(d["content_enc"])).decode()
    except (InvalidToken, Exception):
        return None

def save_note(note_file: str, content: str, note_pw: str) -> bool:
    """Save updated content. Requires correct password."""
    try:
        p = Path(note_file)
        d = json.loads(p.read_text())
        h, _ = hash_pw(note_pw, d["pw_salt"])
        if h != d["pw_hash"]:
            return False
        fer              = _fernet(note_pw, d["note_salt"])
        d["content_enc"] = base64.b64encode(fer.encrypt(content.encode())).decode()
        p.write_text(json.dumps(d, indent=2))
        return True
    except Exception as e:
        print(f"[save_note] {e}")
        return False

def change_note_password(note_file: str, old_pw: str, new_pw: str) -> bool:
    """Change note password — requires old password and re-encrypts content."""
    try:
        p = Path(note_file)
        d = json.loads(p.read_text())
        h, _ = hash_pw(old_pw, d["pw_salt"])
        if h != d["pw_hash"]:
            return False
        # decrypt with old
        content   = _fernet(old_pw, d["note_salt"]).decrypt(base64.b64decode(d["content_enc"])).decode()
        # re-encrypt with new
        pw_hash, pw_salt = hash_pw(new_pw)
        note_salt        = base64.b64encode(secrets.token_bytes(16)).decode()
        d["pw_hash"]     = pw_hash
        d["pw_salt"]     = pw_salt
        d["note_salt"]   = note_salt
        d["content_enc"] = base64.b64encode(_fernet(new_pw, note_salt).encrypt(content.encode())).decode()
        p.write_text(json.dumps(d, indent=2))
        return True
    except Exception as e:
        print(f"[change_note_pw] {e}")
        return False

def delete_note(note_file: str) -> bool:
    try:
        Path(note_file).unlink()
        return True
    except Exception as e:
        print(f"[delete_note] {e}")
        return False

# ── Note password reset via email ─────────────────────────────────────────
_pending_note_reset = {}

def request_note_reset(note_file: str) -> bool:
    global _pending_note_reset
    c    = load_cfg()
    code = gen_code(6)
    _pending_note_reset = {
        "code_hash": hashlib.sha256(code.encode()).hexdigest(),
        "note_file": note_file,
        "expires":   (datetime.now() + timedelta(minutes=10)).isoformat(),
    }
    return send_notes_reset_email(c["email"], code, c["smtp"])

def confirm_note_reset(code: str, new_pw: str) -> bool:
    """
    Resets note password. WARNING: old content cannot be decrypted,
    so content is replaced with a reset notice.
    """
    global _pending_note_reset
    if not _pending_note_reset:
        return False
    if datetime.fromisoformat(_pending_note_reset["expires"]) < datetime.now():
        _pending_note_reset = {}
        return False
    if hashlib.sha256(code.encode()).hexdigest() != _pending_note_reset["code_hash"]:
        return False
    note_file = _pending_note_reset["note_file"]
    try:
        p = Path(note_file)
        d = json.loads(p.read_text())
        pw_hash, pw_salt = hash_pw(new_pw)
        note_salt        = base64.b64encode(secrets.token_bytes(16)).decode()
        notice           = "[This note's content was cleared after a password reset.]"
        d["pw_hash"]     = pw_hash
        d["pw_salt"]     = pw_salt
        d["note_salt"]   = note_salt
        d["content_enc"] = base64.b64encode(_fernet(new_pw, note_salt).encrypt(notice.encode())).decode()
        p.write_text(json.dumps(d, indent=2))
        _pending_note_reset = {}
        return True
    except Exception as e:
        print(f"[note_reset] {e}")
        return False

# ── Key rotation daemon ────────────────────────────────────────────────────

def start_rotation_daemon():
    def _loop():
        while True:
            time.sleep(60)
            try:
                c = load_cfg()
                if c and datetime.fromisoformat(c.get("key_expires", datetime.now().isoformat())) <= datetime.now():
                    rotate_key()
            except Exception as e:
                print(f"[daemon] {e}")
    threading.Thread(target=_loop, daemon=True).start()
