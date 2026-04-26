# VaultBox 🔐

A minimal encrypted file vault with built-in password-protected notes, daily rotating access keys, and email-based recovery.

---

## Features

- **File Vault** — store any files or folders, encrypted on disk
- **Encrypted Notes** — each note has its own separate password
- **Daily Rotating Key** — a new access key is emailed to you every 24 hours
- **Note Password Reset** — forgot your note password? get a 6-char reset code via email (note content is cleared on reset for security)
- **Email Change (2-step)** — change your recovery email with verification
- **Minimal dark UI** — clean, no bloat

---

## Requirements

- Python 3.9+
- Windows / macOS / Linux

---

## Install & Run

```bash
# 1. Clone the repo
git clone https://github.com/yourname/vaultbox.git
cd vaultbox

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run
python app.py
```

---

## First-Time Setup

On first launch you will be asked for:

| Field | Example |
|---|---|
| Email address | you@gmail.com |
| Master password | (your choice) |
| SMTP host | smtp.gmail.com |
| SMTP port | 465 |
| SMTP user | your.sender@gmail.com |
| SMTP password | (Gmail app password) |

> **Gmail users:** Go to [myaccount.google.com](https://myaccount.google.com) → Security → App passwords → generate one for "Mail". Use that as your SMTP password, not your real Gmail password.

---

## How It Works

### Vault unlock
Every time you open the app you need:
1. Your **master password**
2. The **daily key** from your email

The daily key changes every 24 hours automatically.

### Notes
- Each note is encrypted with its own password, independent of the vault
- If you forget a note's password, click **Forgot PW** — a 6-character code is emailed to you
- **Warning:** resetting a note password clears the note's content (the old content cannot be decrypted without the original password)

### File encryption
Files are encrypted using AES-256 via Fernet (from the `cryptography` library), with keys derived from your master password using PBKDF2-HMAC-SHA256 (480,000 iterations).

---

## Security Notes

- Your master password is never stored in plain text
- All files in `vault_data/` are encrypted and unreadable without your password
- All notes in `notes_data/` are independently encrypted
- `config.json` stores hashed passwords and salts only — never plain text

---

## License

MIT
