"""
app.py — VaultBox GUI
Run: python app.py
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import vault_core as vc

# ── Palette ────────────────────────────────────────────────────────────────
BG      = "#0f0f0f"
BG2     = "#1a1a1a"
BG3     = "#242424"
BORDER  = "#2e2e2e"
FG      = "#e8e8e8"
FG2     = "#777777"
ACCENT  = "#7DF9C4"
WARN    = "#F9D97D"
DANGER  = "#F97D7D"
MONO    = "Consolas"

# ── Widget helpers ─────────────────────────────────────────────────────────

def frame(parent, bg=BG2, **kw):
    return tk.Frame(parent, bg=bg, **kw)

def lbl(parent, text, fg=FG, bg=BG2, size=10, bold=False, **kw):
    weight = "bold" if bold else "normal"
    return tk.Label(parent, text=text, fg=fg, bg=bg,
                    font=(MONO, size, weight), **kw)

def entry(parent, show=None, width=28):
    e = tk.Entry(parent, show=show, width=width,
                 bg=BG3, fg=FG, insertbackground=FG,
                 relief="flat", font=(MONO, 10),
                 highlightthickness=1, highlightbackground=BORDER,
                 highlightcolor=ACCENT)
    return e

def btn(parent, text, cmd, color=ACCENT, width=16, small=False):
    size = 9 if small else 10
    b = tk.Button(parent, text=text, command=cmd,
                  bg=BG3, fg=color, activebackground=BG2,
                  activeforeground=color, relief="flat",
                  font=(MONO, size), width=width,
                  cursor="hand2", pady=6)
    b.bind("<Enter>", lambda e: b.config(bg="#1e1e1e"))
    b.bind("<Leave>", lambda e: b.config(bg=BG3))
    return b

def sep(parent, bg=BORDER):
    return tk.Frame(parent, bg=bg, height=1)

def status_bar(parent, textvariable):
    return tk.Label(parent, textvariable=textvariable,
                    fg=FG2, bg="#0a0a0a", font=(MONO, 9),
                    anchor="w", padx=10, pady=4)

# ── Fade-in animation ──────────────────────────────────────────────────────

def fade_in(widget, steps=12, delay=18):
    try:
        for i in range(steps + 1):
            alpha = i / steps
            widget.after(i * delay, lambda a=alpha: widget.attributes("-alpha", a))
    except Exception:
        pass

# ── App ────────────────────────────────────────────────────────────────────

class VaultApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("VaultBox")
        self.geometry("680x520")
        self.minsize(600, 460)
        self.configure(bg=BG)
        self.resizable(True, True)
        self.attributes("-alpha", 0)

        self._master_pw   = None   # held in memory after login
        self._status_var  = tk.StringVar(value="")
        self._current_note_file = None
        self._current_note_pw   = None

        self._build_ui()
        fade_in(self)

        if vc.is_setup_done():
            self._show("login")
        else:
            self._show("setup")

        vc.start_rotation_daemon()

    # ── Page switcher ──────────────────────────────────────────────────────

    def _build_ui(self):
        self._pages = {}

        # top bar
        top = frame(self, bg="#0a0a0a")
        top.pack(fill="x")
        lbl(top, "  VaultBox", fg=ACCENT, bg="#0a0a0a", size=13, bold=True).pack(side="left", pady=10)
        self._top_btns = frame(top, bg="#0a0a0a")
        self._top_btns.pack(side="right", padx=10)

        sep(self, bg=BORDER).pack(fill="x")

        # page container
        self._container = frame(self, bg=BG)
        self._container.pack(fill="both", expand=True)

        # status bar
        sep(self, bg=BORDER).pack(fill="x", side="bottom")
        status_bar(self, self._status_var).pack(fill="x", side="bottom")

        self._build_setup()
        self._build_login()
        self._build_vault()
        self._build_notes()
        self._build_settings()

    def _show(self, name):
        for n, p in self._pages.items():
            p.pack_forget()
        self._pages[name].pack(fill="both", expand=True)

        # top nav buttons (only after login)
        for w in self._top_btns.winfo_children():
            w.destroy()
        if name in ("vault", "notes", "settings"):
            for label, page in [("Files", "vault"), ("Notes", "notes"), ("Settings", "settings")]:
                color = ACCENT if page == name else FG2
                b = tk.Button(self._top_btns, text=label, command=lambda p=page: self._show(p),
                              bg="#0a0a0a", fg=color, relief="flat",
                              font=(MONO, 9), cursor="hand2", padx=8)
                b.bind("<Enter>", lambda e, b=b: b.config(fg=FG))
                b.bind("<Leave>", lambda e, b=b, c=color: b.config(fg=c))
                b.pack(side="left")
            tk.Button(self._top_btns, text="Lock", command=self._lock,
                      bg="#0a0a0a", fg=DANGER, relief="flat",
                      font=(MONO, 9), cursor="hand2", padx=8).pack(side="left")

    def _lock(self):
        self._master_pw = None
        self._current_note_file = None
        self._current_note_pw   = None
        self._show("login")
        self._set_status("Vault locked.")

    def _set_status(self, msg, color=FG2):
        self._status_var.set(f"  {msg}")

    # ── Setup page ─────────────────────────────────────────────────────────

    def _build_setup(self):
        p = frame(self._container, bg=BG)
        self._pages["setup"] = p

        inner = frame(p, bg=BG)
        inner.place(relx=0.5, rely=0.5, anchor="center")

        lbl(inner, "Welcome to VaultBox", bg=BG, size=15, bold=True).pack(pady=(0, 4))
        lbl(inner, "First-time setup", bg=BG, fg=FG2, size=9).pack(pady=(0, 24))

        fields = {}
        for label, key, show in [
            ("Email address", "email", None),
            ("Master password", "master_pw", "●"),
            ("SMTP host (e.g. smtp.gmail.com)", "smtp_host", None),
            ("SMTP port (e.g. 465)", "smtp_port", None),
            ("SMTP user (sender email)", "smtp_user", None),
            ("SMTP password (app password)", "smtp_pass", "●"),
        ]:
            row = frame(inner, bg=BG)
            row.pack(fill="x", pady=3)
            lbl(row, label, bg=BG, fg=FG2, size=9).pack(anchor="w")
            e = entry(row, show=show, width=36)
            e.pack(fill="x")
            fields[key] = e

        lbl(inner, "Use an app password for Gmail/Outlook, not your real password.", bg=BG, fg=FG2, size=8).pack(pady=(8, 0))

        self._setup_err = lbl(inner, "", bg=BG, fg=DANGER, size=9)
        self._setup_err.pack(pady=(6, 0))

        def do_setup():
            smtp = {
                "host":     fields["smtp_host"].get().strip(),
                "port":     int(fields["smtp_port"].get().strip() or 465),
                "user":     fields["smtp_user"].get().strip(),
                "password": fields["smtp_pass"].get(),
            }
            self._setup_err.config(text="Sending key to email...")
            self.update()
            ok = vc.setup_account(fields["email"].get().strip(),
                                  fields["master_pw"].get(), smtp)
            if ok:
                self._set_status("Setup complete. Check your email for today's key.")
                self._show("login")
            else:
                self._setup_err.config(text="Failed to send email. Check SMTP settings.")

        btn(inner, "Create Vault", do_setup, width=20).pack(pady=(16, 0))

    # ── Login page ─────────────────────────────────────────────────────────

    def _build_login(self):
        p = frame(self._container, bg=BG)
        self._pages["login"] = p

        inner = frame(p, bg=BG)
        inner.place(relx=0.5, rely=0.5, anchor="center")

        lbl(inner, "VaultBox", bg=BG, size=20, bold=True, fg=ACCENT).pack(pady=(0, 4))
        lbl(inner, "Enter your credentials to unlock", bg=BG, fg=FG2, size=9).pack(pady=(0, 28))

        for label, attr, show in [
            ("Master Password", "_login_pw", "●"),
            ("Daily Key", "_login_key", None),
        ]:
            row = frame(inner, bg=BG)
            row.pack(fill="x", pady=5)
            lbl(row, label, bg=BG, fg=FG2, size=9).pack(anchor="w")
            e = entry(row, show=show, width=30)
            e.pack(fill="x")
            setattr(self, attr, e)

        self._login_err = lbl(inner, "", bg=BG, fg=DANGER, size=9)
        self._login_err.pack(pady=(8, 0))

        def do_login():
            pw  = self._login_pw.get()
            key = self._login_key.get().strip()
            if not vc.verify_master(pw):
                self._login_err.config(text="Wrong master password.")
                return
            if not vc.verify_daily_key(key):
                self._login_err.config(text="Wrong or expired daily key.")
                return
            self._master_pw = pw
            self._login_pw.delete(0, "end")
            self._login_key.delete(0, "end")
            self._login_err.config(text="")
            self._refresh_vault()
            self._show("vault")
            self._set_status(f"Unlocked  ·  Key expires in {vc.key_expires_in()}")

        self._login_pw.bind("<Return>", lambda e: self._login_key.focus())
        self._login_key.bind("<Return>", lambda e: do_login())
        btn(inner, "Unlock", do_login, width=18).pack(pady=(18, 0))

    # ── File Vault page ────────────────────────────────────────────────────

    def _build_vault(self):
        p = frame(self._container, bg=BG)
        self._pages["vault"] = p

        # toolbar
        bar = frame(p, bg=BG)
        bar.pack(fill="x", padx=16, pady=(14, 6))
        lbl(bar, "File Vault", bg=BG, size=12, bold=True).pack(side="left")
        btn(bar, "+ Add Files", self._add_files, width=12, small=True).pack(side="right", padx=4)
        btn(bar, "+ Add Folder", self._add_folder, width=12, small=True).pack(side="right", padx=4)

        sep(p).pack(fill="x", padx=16)

        # header row
        header = frame(p, bg=BG)
        header.pack(fill="x", padx=16, pady=(6, 2))
        lbl(header, "Name", bg=BG, fg=FG2, size=9).pack(side="left")
        lbl(header, "Modified", bg=BG, fg=FG2, size=9).pack(side="right", padx=(0, 80))

        # file list
        list_outer = frame(p, bg=BG)
        list_outer.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        scrollbar = tk.Scrollbar(list_outer, bg=BG2, troughcolor=BG, relief="flat", width=6)
        scrollbar.pack(side="right", fill="y")

        self._vault_listbox = tk.Listbox(
            list_outer, bg=BG2, fg=FG, selectbackground=BG3,
            selectforeground=ACCENT, relief="flat",
            font=(MONO, 10), borderwidth=0, highlightthickness=0,
            activestyle="none", yscrollcommand=scrollbar.set,
        )
        self._vault_listbox.pack(fill="both", expand=True)
        scrollbar.config(command=self._vault_listbox.yview)

        # action row
        act = frame(p, bg=BG)
        act.pack(fill="x", padx=16, pady=(0, 14))
        btn(act, "Export Selected", self._export_file, width=16, small=True).pack(side="left", padx=(0, 6))
        btn(act, "Delete Selected", self._delete_file, color=DANGER, width=16, small=True).pack(side="left")

        self._vault_items = []  # parallel list to listbox

    def _refresh_vault(self):
        self._vault_items = vc.list_vault()
        lb = self._vault_listbox
        lb.delete(0, "end")
        for item in self._vault_items:
            lb.insert("end", f"  {item['name']}  ({item['size_kb']} KB)   {item['modified']}")

    def _add_files(self):
        paths = filedialog.askopenfilenames(title="Select files to add")
        if not paths:
            return
        ok = 0
        for p in paths:
            if vc.add_file(p, self._master_pw):
                ok += 1
        self._refresh_vault()
        self._set_status(f"Added {ok}/{len(paths)} file(s).")

    def _add_folder(self):
        path = filedialog.askdirectory(title="Select folder to add")
        if not path:
            return
        ok = vc.add_folder(path, self._master_pw)
        self._refresh_vault()
        self._set_status("Folder added." if ok else "Failed to add folder.")

    def _export_file(self):
        sel = self._vault_listbox.curselection()
        if not sel:
            self._set_status("Select a file first.")
            return
        item = self._vault_items[sel[0]]
        dest = filedialog.askdirectory(title="Export to folder")
        if not dest:
            return
        ok = vc.export_file(item["full_path"], dest, self._master_pw)
        self._set_status(f"Exported to {dest}" if ok else "Export failed (wrong password?).")

    def _delete_file(self):
        sel = self._vault_listbox.curselection()
        if not sel:
            self._set_status("Select a file first.")
            return
        item = self._vault_items[sel[0]]
        if not messagebox.askyesno("Delete", f"Delete '{item['name']}' from vault?\nThis cannot be undone."):
            return
        ok = vc.delete_vault_file(item["full_path"])
        self._refresh_vault()
        self._set_status("File deleted." if ok else "Delete failed.")

    # ── Notes page ─────────────────────────────────────────────────────────

    def _build_notes(self):
        p = frame(self._container, bg=BG)
        self._pages["notes"] = p

        left = frame(p, bg=BG, width=200)
        left.pack(side="left", fill="y", padx=(16, 0), pady=14)
        left.pack_propagate(False)

        lbl(left, "Notes", bg=BG, size=12, bold=True).pack(anchor="w")
        sep(left, bg=BORDER).pack(fill="x", pady=8)

        self._notes_listbox = tk.Listbox(
            left, bg=BG2, fg=FG, selectbackground=BG3,
            selectforeground=ACCENT, relief="flat",
            font=(MONO, 9), borderwidth=0, highlightthickness=0,
            activestyle="none",
        )
        self._notes_listbox.pack(fill="both", expand=True)
        self._notes_listbox.bind("<<ListboxSelect>>", self._on_note_select)
        self._notes_items = []

        btn(left, "+ New Note", self._new_note_dialog, width=16, small=True).pack(pady=(8, 0), fill="x")
        btn(left, "Delete Note", self._delete_note, color=DANGER, width=16, small=True).pack(pady=(4, 0), fill="x")

        # right panel — note editor
        right = frame(p, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=16, pady=14)

        note_top = frame(right, bg=BG)
        note_top.pack(fill="x")
        self._note_title_lbl = lbl(note_top, "Select a note", bg=BG, size=11, bold=True)
        self._note_title_lbl.pack(side="left")
        btn(note_top, "Save", self._save_note, width=8, small=True).pack(side="right", padx=(4, 0))
        btn(note_top, "Change PW", self._change_note_pw_dialog, width=10, small=True).pack(side="right", padx=(4, 0))
        btn(note_top, "Forgot PW", self._forgot_note_pw_dialog, color=WARN, width=10, small=True).pack(side="right")

        sep(right, bg=BORDER).pack(fill="x", pady=8)

        self._note_locked_frame = frame(right, bg=BG)
        self._note_locked_frame.pack(fill="both", expand=True)
        lbl(self._note_locked_frame, "🔒 Note is locked", bg=BG, fg=FG2, size=11).pack(pady=(60, 8))
        lbl(self._note_locked_frame, "Enter note password:", bg=BG, fg=FG2, size=9).pack()
        self._note_unlock_entry = entry(self._note_locked_frame, show="●", width=24)
        self._note_unlock_entry.pack(pady=6)
        btn(self._note_locked_frame, "Unlock Note", self._unlock_note, width=14).pack()
        self._note_unlock_err = lbl(self._note_locked_frame, "", bg=BG, fg=DANGER, size=9)
        self._note_unlock_err.pack(pady=(4, 0))

        self._note_editor_frame = frame(right, bg=BG)
        self._note_text = tk.Text(
            self._note_editor_frame, bg=BG2, fg=FG, insertbackground=FG,
            relief="flat", font=(MONO, 10), wrap="word",
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT, padx=10, pady=10,
        )
        self._note_text.pack(fill="both", expand=True)

    def _refresh_notes(self):
        self._notes_items = vc.list_notes()
        lb = self._notes_listbox
        lb.delete(0, "end")
        for n in self._notes_items:
            lb.insert("end", f"  {n['title']}")

    def _on_note_select(self, event):
        sel = self._notes_listbox.curselection()
        if not sel:
            return
        note = self._notes_items[sel[0]]
        self._current_note_file = note["file"]
        self._current_note_pw   = None
        self._note_title_lbl.config(text=note["title"])
        self._note_editor_frame.pack_forget()
        self._note_locked_frame.pack(fill="both", expand=True)
        self._note_unlock_entry.delete(0, "end")
        self._note_unlock_err.config(text="")

    def _unlock_note(self):
        pw = self._note_unlock_entry.get()
        content = vc.read_note(self._current_note_file, pw)
        if content is None:
            self._note_unlock_err.config(text="Wrong password.")
            return
        self._current_note_pw = pw
        self._note_locked_frame.pack_forget()
        self._note_editor_frame.pack(fill="both", expand=True)
        self._note_text.delete("1.0", "end")
        self._note_text.insert("1.0", content)
        self._note_unlock_entry.delete(0, "end")
        self._note_unlock_err.config(text="")
        self._set_status("Note unlocked.")

    def _save_note(self):
        if not self._current_note_file or not self._current_note_pw:
            self._set_status("No note unlocked.")
            return
        content = self._note_text.get("1.0", "end-1c")
        ok = vc.save_note(self._current_note_file, content, self._current_note_pw)
        self._set_status("Note saved." if ok else "Save failed.")

    def _new_note_dialog(self):
        d = _Dialog(self, "New Note", [
            ("Title", False),
            ("Note Password", True),
            ("Confirm Password", True),
        ])
        self.wait_window(d)
        if not d.result:
            return
        title, pw, pw2 = d.result
        if not title or not pw:
            return
        if pw != pw2:
            messagebox.showerror("Error", "Passwords do not match.")
            return
        if vc.note_exists(title):
            messagebox.showerror("Error", "A note with that title already exists.")
            return
        ok = vc.create_note(title, "", pw)
        if ok:
            self._refresh_notes()
            self._set_status(f"Note '{title}' created.")
        else:
            messagebox.showerror("Error", "Failed to create note.")

    def _delete_note(self):
        sel = self._notes_listbox.curselection()
        if not sel:
            self._set_status("Select a note first.")
            return
        note = self._notes_items[sel[0]]
        if not messagebox.askyesno("Delete", f"Delete note '{note['title']}'?\nThis cannot be undone."):
            return
        ok = vc.delete_note(note["file"])
        if ok:
            self._current_note_file = None
            self._current_note_pw   = None
            self._note_title_lbl.config(text="Select a note")
            self._note_editor_frame.pack_forget()
            self._note_locked_frame.pack_forget()
            self._refresh_notes()
            self._set_status("Note deleted.")

    def _change_note_pw_dialog(self):
        if not self._current_note_file or not self._current_note_pw:
            self._set_status("Unlock a note first.")
            return
        d = _Dialog(self, "Change Note Password", [
            ("New Password", True),
            ("Confirm New Password", True),
        ])
        self.wait_window(d)
        if not d.result:
            return
        new_pw, confirm = d.result
        if new_pw != confirm:
            messagebox.showerror("Error", "Passwords do not match.")
            return
        ok = vc.change_note_password(self._current_note_file, self._current_note_pw, new_pw)
        if ok:
            self._current_note_pw = new_pw
            self._set_status("Note password changed.")
        else:
            messagebox.showerror("Error", "Failed to change password.")

    def _forgot_note_pw_dialog(self):
        if not self._current_note_file:
            self._set_status("Select a note first.")
            return
        if not messagebox.askyesno("Reset Note Password",
            "This will send a reset code to your email.\n"
            "WARNING: Note content will be cleared after reset.\n\nContinue?"):
            return
        ok = vc.request_note_reset(self._current_note_file)
        if not ok:
            messagebox.showerror("Error", "Failed to send reset email. Check SMTP settings.")
            return
        d = _Dialog(self, "Enter Reset Code", [
            ("6-character code from email", False),
            ("New Note Password", True),
            ("Confirm Password", True),
        ])
        self.wait_window(d)
        if not d.result:
            return
        code, new_pw, confirm = d.result
        if new_pw != confirm:
            messagebox.showerror("Error", "Passwords do not match.")
            return
        ok = vc.confirm_note_reset(code.strip(), new_pw)
        if ok:
            self._current_note_pw = None
            self._note_editor_frame.pack_forget()
            self._note_locked_frame.pack(fill="both", expand=True)
            self._set_status("Note password reset. Content was cleared.")
        else:
            messagebox.showerror("Error", "Wrong or expired code.")

    # ── Settings page ──────────────────────────────────────────────────────

    def _build_settings(self):
        p = frame(self._container, bg=BG)
        self._pages["settings"] = p

        inner = frame(p, bg=BG)
        inner.place(relx=0.5, rely=0.5, anchor="center")

        lbl(inner, "Settings", bg=BG, size=13, bold=True).pack(pady=(0, 24))

        # key info
        info = frame(inner, bg=BG2)
        info.pack(fill="x", pady=4, ipadx=14, ipady=10)
        c = vc.load_cfg()
        lbl(info, f"Email:   {c.get('email', '—')}", bg=BG2, fg=FG2, size=9).pack(anchor="w", padx=14, pady=2)
        lbl(info, f"Key expires in:  {vc.key_expires_in()}", bg=BG2, fg=FG2, size=9).pack(anchor="w", padx=14, pady=2)

        sep(inner, bg=BORDER).pack(fill="x", pady=14)

        # change email
        lbl(inner, "Change Email", bg=BG, size=10, bold=True).pack(anchor="w")
        lbl(inner, "A verification code will be sent to your current email.", bg=BG, fg=FG2, size=9).pack(anchor="w", pady=(2, 6))
        self._new_email_entry = entry(inner, width=32)
        self._new_email_entry.pack(anchor="w")
        btn(inner, "Request Change", self._request_email_change, width=18, small=True).pack(anchor="w", pady=(8, 0))

        sep(inner, bg=BORDER).pack(fill="x", pady=14)

        # manual key rotate
        lbl(inner, "Rotate Daily Key Now", bg=BG, size=10, bold=True).pack(anchor="w")
        lbl(inner, "Generates a new key immediately and emails it.", bg=BG, fg=FG2, size=9).pack(anchor="w", pady=(2, 6))
        btn(inner, "Rotate Key", self._manual_rotate, color=WARN, width=14, small=True).pack(anchor="w")

    def _request_email_change(self):
        new_email = self._new_email_entry.get().strip()
        if not new_email:
            return
        ok = vc.request_email_change(new_email)
        if not ok:
            messagebox.showerror("Error", "Failed to send verification email.")
            return
        d = _Dialog(self, "Verify Email Change", [("Code sent to your current email", False)])
        self.wait_window(d)
        if not d.result:
            return
        code = d.result[0].strip()
        ok = vc.confirm_email_change(code)
        if ok:
            self._set_status(f"Email updated to {new_email}")
            messagebox.showinfo("Success", "Email address updated.")
        else:
            messagebox.showerror("Error", "Wrong or expired code.")

    def _manual_rotate(self):
        if not messagebox.askyesno("Rotate Key", "Generate a new daily key now?\nYour current key will stop working."):
            return
        vc.rotate_key()
        self._set_status("Key rotated. Check your email.")

# ── Generic dialog ─────────────────────────────────────────────────────────

class _Dialog(tk.Toplevel):
    def __init__(self, parent, title, fields):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.grab_set()
        self.result = None

        lbl(self, title, bg=BG, size=11, bold=True).pack(padx=24, pady=(18, 14))

        entries = []
        for label, secret in fields:
            row = frame(self, bg=BG)
            row.pack(fill="x", padx=24, pady=4)
            lbl(row, label, bg=BG, fg=FG2, size=9).pack(anchor="w")
            e = entry(row, show="●" if secret else None, width=28)
            e.pack(fill="x")
            entries.append(e)

        self._err = lbl(self, "", bg=BG, fg=DANGER, size=9)
        self._err.pack()

        def confirm():
            self.result = [e.get() for e in entries]
            self.destroy()

        def cancel():
            self.destroy()

        acts = frame(self, bg=BG)
        acts.pack(padx=24, pady=(8, 18))
        btn(acts, "Confirm", confirm, width=10, small=True).pack(side="left", padx=4)
        btn(acts, "Cancel", cancel, color=FG2, width=10, small=True).pack(side="left", padx=4)

        entries[0].focus()
        entries[-1].bind("<Return>", lambda e: confirm())
        self.bind("<Escape>", lambda e: cancel())

        # center on parent
        self.update_idletasks()
        px, py = parent.winfo_x(), parent.winfo_y()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{px + (pw - w)//2}+{py + (ph - h)//2}")

# ── Entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    VaultApp().mainloop()
