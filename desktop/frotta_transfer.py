"""
Frotta Transfer 1.1
نقل بيانات هواتف الأندرويد إلى الويندوز وإدارة التطبيقات عبر ADB
المتطلبات: Python 3.9+ و adb (platform-tools) بجانب الملف أو في PATH
"""
import csv
import datetime
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

APP = "Frotta Transfer"
VERSION = "1.1"
NOFLAG = getattr(subprocess, "CREATE_NO_WINDOW", 0)
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
HELPER_PKG = "com.frotta.helper"
HELPER_DIR = "/sdcard/Android/data/" + HELPER_PKG + "/files/export"

# ألوان الواجهة
PRIMARY, PRIMARY_D = "#6C3FD6", "#5530B0"
GREEN, YELLOW, RED = "#1F7A4D", "#F5C542", "#C62828"
BG, CARD, BORDER = "#F4F2FA", "#FFFFFF", "#DDD8EE"
TEXT, MUTED, SOFT = "#222222", "#7A7690", "#ECE9F7"
FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI", 10, "bold")

SD = "/sdcard"
PATHS = {
    "photos": [SD + "/DCIM", SD + "/Pictures"],
    "videos": [SD + "/Movies"],
    "music": [SD + "/Music"],
    "docs": [SD + "/Documents"],
    "downloads": [SD + "/Download"],
    "whatsapp": [SD + "/Android/media/com.whatsapp/WhatsApp", SD + "/WhatsApp"],
    "whatsapp_b": [SD + "/Android/media/com.whatsapp.w4b/WhatsApp Business", SD + "/WhatsApp Business"],
}
CATS = [  # key, icon, label
    ("photos", "🖼", "الصور"), ("videos", "🎬", "الفيديوهات"), ("music", "🎵", "الموسيقى"),
    ("docs", "📄", "المستندات"), ("downloads", "⬇", "التنزيلات"), ("contacts", "👤", "جهات الاتصال"),
    ("calls", "📞", "سجل المكالمات"), ("sms", "💬", "الرسائل"), ("apps_list", "▦", "قائمة التطبيقات"),
    ("whatsapp", "🟢", "واتساب العادي"), ("whatsapp_b", "🟩", "واتساب الأعمال"),
]
LABELS = {k: l for k, _, l in CATS}
INSTALLERS = {
    "com.android.vending": "Google Play", "com.sec.android.app.samsungapps": "Galaxy Store",
    "com.huawei.appmarket": "AppGallery", "com.amazon.venezia": "Amazon",
    "com.android.packageinstaller": "ملف APK", "com.google.android.packageinstaller": "ملف APK",
    "null": "غير معروف", "": "غير معروف",
}


def find_adb():
    for p in (os.path.join(APP_DIR, "platform-tools", "adb.exe"), os.path.join(APP_DIR, "adb.exe")):
        if os.path.exists(p):
            return p
    return shutil.which("adb") or "adb"


ADB = find_adb()


def adb(args, serial=None, timeout=None):
    cmd = [ADB] + (["-s", serial] if serial else []) + args
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=NOFLAG)
    except FileNotFoundError:
        return "adb غير موجود. ضع platform-tools بجانب البرنامج."
    except subprocess.TimeoutExpired:
        return "انتهت مهلة الأمر."
    return (r.stdout or "") + (r.stderr or "")


def parse_rows(output, keys):
    """تحليل ناتج: adb shell content query"""
    rows = []
    for line in output.splitlines():
        if line.startswith("Row:"):
            rows.append(line)
        elif rows:
            rows[-1] += "\n" + line
    result = []
    for line in rows:
        pos, starts = 0, []
        for k in keys:
            i = line.find(k + "=", pos)
            starts.append(i)
            if i >= 0:
                pos = i + len(k) + 1
        item = {}
        for n, k in enumerate(keys):
            if starts[n] < 0:
                item[k] = ""
                continue
            s = starts[n] + len(k) + 1
            nxt = [x for x in starts[n + 1:] if x >= 0]
            e = nxt[0] - 2 if nxt else len(line)
            item[k] = line[s:e].strip()
        result.append(item)
    return result


def prop_dict(text, sep=":"):
    d = {}
    for line in text.splitlines():
        if sep in line:
            k, v = line.split(sep, 1)
            d[k.strip()] = v.strip()
    return d


class Frotta(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} {VERSION}")
        self.geometry("1140x800")
        self.minsize(1020, 700)
        self.configure(bg=BG)
        self.serial = None
        self.devs = []
        self.all_apps = []
        self._hdir = None
        self.out_dir = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Frotta_Backup"))
        self.checks, self.count_vars, self.pages, self.tab_btns = {}, {}, {}, {}
        self.info = {k: tk.StringVar(value="—") for k in
                     ("model", "android", "patch", "battery", "storage", "serial")}
        self.setup_style()
        self.build_header()
        self.build_tabbar()
        self.build_footer()
        self.build_log()
        self.build_body()
        self.show_tab("transfer")
        self.refresh_devices()

    # ================= ستايل ومكونات =================
    def setup_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                    rowheight=28, font=FONT, borderwidth=0)
        s.configure("Treeview.Heading", background=SOFT, foreground=TEXT, font=FONT_B,
                    relief="flat", padding=6)
        s.map("Treeview", background=[("selected", PRIMARY)], foreground=[("selected", "white")])
        s.configure("Card.TCheckbutton", background=CARD, font=FONT_B)
        s.configure("Plain.TCheckbutton", background=BG, font=FONT)
        s.configure("Purple.Horizontal.TProgressbar", troughcolor=SOFT, background=PRIMARY,
                    thickness=10, borderwidth=0)
        s.configure("TCombobox", padding=4)

    def card(self, parent, **kw):
        return tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1, **kw)

    def button(self, parent, text, cmd, kind="primary", **kw):
        colors = {"primary": (PRIMARY, "white"), "green": (GREEN, "white"), "yellow": (YELLOW, TEXT),
                  "light": (SOFT, TEXT), "danger": (RED, "white")}
        bg, fg = colors[kind]
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=bg,
                      activeforeground=fg, relief="flat", bd=0, padx=14, pady=7, font=FONT_B,
                      cursor="hand2", **kw)
        return b

    # ================= الهيكل =================
    def build_header(self):
        h = tk.Frame(self, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        h.pack(fill="x")
        tk.Label(h, text="F", bg=PRIMARY, fg="white", font=("Segoe UI", 20, "bold"),
                 width=2).pack(side="left", padx=14, pady=10)
        box = tk.Frame(h, bg=CARD)
        box.pack(side="left")
        tk.Label(box, text=APP, bg=CARD, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(box, text="All-in-One Android Servicing & Smart Data Transfer", bg=CARD,
                 fg=GREEN, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(h, text="v" + VERSION, bg=CARD, fg=MUTED, font=FONT).pack(side="right", padx=16)

    def build_tabbar(self):
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        tabs = [("transfer", "⇄  نقل الملفات"), ("apps", "▦  التطبيقات وAPK"),
                ("diag", "✚  فحص الهاتف"), ("mirror", "▭  عرض الشاشة"), ("adb", "›_  أدوات ADB")]
        for key, text in tabs:  # RTL: أول تبويب على اليمين
            b = tk.Label(bar, text=text, font=FONT_B, padx=18, pady=10, cursor="hand2",
                         highlightbackground=BORDER, highlightthickness=1)
            b.pack(side="right", padx=3)
            b.bind("<Button-1>", lambda e, k=key: self.show_tab(k))
            self.tab_btns[key] = b

    def build_footer(self):
        f = tk.Frame(self, bg=SOFT)
        f.pack(side="bottom", fill="x")
        self.status = tk.Label(f, text="جاهز", bg=SOFT, fg=TEXT, font=FONT, anchor="w")
        self.status.pack(side="left", padx=10, pady=4)
        self.button(f, "خروج", self.destroy, "light").pack(side="right", padx=6, pady=3)

    def build_log(self):
        box = tk.Frame(self, bg=BG)
        box.pack(side="bottom", fill="x", padx=10, pady=(0, 6))
        top = tk.Frame(box, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="سجل العمليات", bg=BG, fg=TEXT, font=FONT_B).pack(side="right")
        tk.Button(top, text="مسح", relief="flat", bg=BG, fg=PRIMARY, cursor="hand2",
                  command=lambda: self.log.delete("1.0", "end")).pack(side="left")
        tk.Button(top, text="نسخ", relief="flat", bg=BG, fg=PRIMARY, cursor="hand2",
                  command=self.copy_log).pack(side="left")
        self.log = tk.Text(box, height=6, bg="#14121F", fg="#B8F5C8", font=("Consolas", 9),
                           relief="flat", padx=8, pady=6)
        self.log.pack(fill="x")

    def build_body(self):
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=10, pady=4)
        side = self.card(body, width=290)
        side.pack(side="right", fill="y", padx=(10, 0))
        side.pack_propagate(False)
        self.build_sidebar(side)
        content = tk.Frame(body, bg=BG)
        content.pack(side="left", fill="both", expand=True)
        for key, fn in (("transfer", self.page_transfer), ("apps", self.page_apps),
                        ("diag", self.page_diag), ("mirror", self.page_mirror), ("adb", self.page_adb)):
            fr = tk.Frame(content, bg=BG)
            self.pages[key] = fr
            fn(fr)

    def show_tab(self, key):
        for k, fr in self.pages.items():
            fr.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        for k, b in self.tab_btns.items():
            on = k == key
            b.config(bg=PRIMARY if on else CARD, fg="white" if on else TEXT)

    # ================= الشريط الجانبي =================
    def build_sidebar(self, p):
        tk.Label(p, text="الهاتف المتصل", bg=CARD, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(
            anchor="e", padx=14, pady=(14, 8))
        self.button(p, "اتصال وتحديث", self.refresh_devices, "green").pack(fill="x", padx=14, pady=3)
        self.button(p, "اتصال لاسلكي", self.wireless, "yellow").pack(fill="x", padx=14, pady=3)
        self.dev_box = ttk.Combobox(p, state="readonly")
        self.dev_box.pack(fill="x", padx=14, pady=10)
        self.dev_box.bind("<<ComboboxSelected>>", lambda e: self.select_device())
        self.dot = tk.Label(p, text="● غير متصل", bg=CARD, fg=RED, font=FONT_B)
        self.dot.pack(anchor="e", padx=14)
        tk.Frame(p, bg=BORDER, height=1).pack(fill="x", padx=14, pady=10)
        rows = [("model", "الموديل"), ("android", "أندرويد"), ("patch", "تحديث الأمان"),
                ("battery", "البطارية"), ("storage", "التخزين"), ("serial", "الرقم التسلسلي")]
        for k, label in rows:
            r = tk.Frame(p, bg=CARD)
            r.pack(fill="x", padx=14, pady=3)
            tk.Label(r, text=label, bg=CARD, fg=MUTED, font=FONT).pack(side="right")
            tk.Label(r, textvariable=self.info[k], bg=CARD, fg=TEXT, font=FONT_B,
                     wraplength=150, justify="left").pack(side="left")
        tk.Label(p, text="فعّل تصحيح USB على الموبايل\nثم وافق على رسالة السماح.", bg=CARD,
                 fg=MUTED, font=("Segoe UI", 9), justify="right").pack(side="bottom", pady=14)

    # ================= صفحة نقل الملفات =================
    def page_transfer(self, p):
        grid = tk.Frame(p, bg=BG)
        grid.pack(fill="x", pady=(4, 0))
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform="c")
        for i, (key, icon, label) in enumerate(CATS):
            var = tk.BooleanVar()
            self.checks[key] = var
            cv = tk.StringVar(value="—")
            self.count_vars[key] = cv
            c = self.card(grid)
            c.grid(row=i // 3, column=2 - i % 3, sticky="ew", padx=4, pady=4)
            ttk.Checkbutton(c, variable=var, style="Card.TCheckbutton").pack(side="left", padx=8)
            ic = tk.Label(c, text=icon, bg=SOFT, fg=PRIMARY, font=("Segoe UI Emoji", 16), width=3)
            ic.pack(side="right", padx=8, pady=8)
            tx = tk.Frame(c, bg=CARD)
            tx.pack(side="right", fill="x", expand=True)
            tk.Label(tx, text=label, bg=CARD, fg=TEXT, font=FONT_B, anchor="e").pack(fill="x")
            tk.Label(tx, textvariable=cv, bg=CARD, fg=MUTED, font=("Segoe UI", 9), anchor="e").pack(fill="x")
            for w in (c, ic, tx):
                w.bind("<Button-1>", lambda e, v=var: v.set(not v.get()))

        ctl = self.card(p)
        ctl.pack(fill="x", pady=8, padx=4)
        row = tk.Frame(ctl, bg=CARD)
        row.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(row, text="مكان الحفظ:", bg=CARD, font=FONT_B).pack(side="right")
        ttk.Entry(row, textvariable=self.out_dir).pack(side="right", fill="x", expand=True, padx=8)
        self.button(row, "تغيير", self.pick_dir, "light").pack(side="left")
        self.button(row, "فتح", self.open_dir, "light").pack(side="left", padx=4)
        self.prog = ttk.Progressbar(ctl, style="Purple.Horizontal.TProgressbar", mode="determinate")
        self.prog.pack(fill="x", padx=12, pady=6)
        bar = tk.Frame(ctl, bg=CARD)
        bar.pack(fill="x", padx=12, pady=(2, 12))
        self.button(bar, "تحديد الكل", lambda: self.set_all(True), "light").pack(side="right")
        self.button(bar, "إلغاء الكل", lambda: self.set_all(False), "light").pack(side="right", padx=6)
        self.button(bar, "حفظ على الكمبيوتر", self.start_transfer).pack(side="left", ipadx=24)

    # ================= صفحة التطبيقات =================
    def page_apps(self, p):
        bar = tk.Frame(p, bg=BG)
        bar.pack(fill="x", pady=4)
        self.button(bar, "قراءة التطبيقات", self.load_apps).pack(side="right")
        self.button(bar, "تثبيت APK", self.install_apk, "green").pack(side="right", padx=6)
        self.button(bar, "حذف المحدد", self.uninstall_app, "danger").pack(side="right")
        self.button(bar, "استخراج APK", self.pull_apk, "light").pack(side="right", padx=6)
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.render_apps())
        ttk.Entry(bar, textvariable=self.search, width=26).pack(side="left")
        tk.Label(bar, text="بحث:", bg=BG, font=FONT).pack(side="left", padx=4)

        opt = tk.Frame(p, bg=BG)
        opt.pack(fill="x")
        self.show_sys = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="إظهار تطبيقات النظام أيضًا", variable=self.show_sys,
                        style="Plain.TCheckbutton", command=self.load_apps).pack(side="right")
        self.app_count = tk.Label(opt, text="لم تتم القراءة بعد", bg=BG, fg=MUTED, font=FONT)
        self.app_count.pack(side="left")

        wrap = self.card(p)
        wrap.pack(fill="both", expand=True, pady=6)
        cols = ("pkg", "ver", "src")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="extended")
        for c, t, w in (("pkg", "اسم الحزمة", 420), ("ver", "الإصدار", 130), ("src", "مصدر التثبيت", 140)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

    # ================= صفحة الفحص =================
    def page_diag(self, p):
        bar = tk.Frame(p, bg=BG)
        bar.pack(fill="x", pady=4)
        self.button(bar, "فحص شامل للهاتف", self.run_diag).pack(side="right")
        self.button(bar, "نسخ التقرير", self.copy_diag, "light").pack(side="right", padx=6)
        wrap = self.card(p)
        wrap.pack(fill="both", expand=True, pady=6)
        self.dtree = ttk.Treeview(wrap, columns=("g", "k", "v"), show="headings")
        for c, t, w in (("g", "القسم", 140), ("k", "البند", 200), ("v", "القيمة", 380)):
            self.dtree.heading(c, text=t)
            self.dtree.column(c, width=w, anchor="w")
        self.dtree.pack(fill="both", expand=True)

    # ================= صفحة عرض الشاشة =================
    def page_mirror(self, p):
        c = self.card(p)
        c.pack(fill="both", expand=True, pady=6)
        tk.Label(c, text="عرض شاشة الهاتف على الكمبيوتر", bg=CARD, fg=TEXT,
                 font=("Segoe UI", 18, "bold")).pack(pady=(50, 8))
        tk.Label(c, text="يحتاج برنامج scrcpy (مجاني). ضع مجلده بجانب البرنامج أو أضفه إلى PATH.\n"
                         "يعمل بكابل USB أو عبر الواي فاي بعد الاتصال اللاسلكي.",
                 bg=CARD, fg=MUTED, font=FONT, justify="center").pack(pady=6)
        row = tk.Frame(c, bg=CARD)
        row.pack(pady=20)
        self.button(row, "تشغيل عرض الشاشة", self.mirror).pack(side="left", padx=6, ipadx=12)
        self.button(row, "لقطة شاشة", self.screenshot, "light").pack(side="left", padx=6, ipadx=12)

    # ================= صفحة ADB =================
    def page_adb(self, p):
        c = self.card(p)
        c.pack(fill="both", expand=True, pady=6)
        tk.Label(c, text="الأمر (بدون كلمة adb)", bg=CARD, font=FONT_B).pack(anchor="e", padx=12, pady=(12, 4))
        self.cmd = tk.StringVar(value="shell getprop ro.product.model")
        e = ttk.Entry(c, textvariable=self.cmd, font=("Consolas", 10))
        e.pack(fill="x", padx=12)
        e.bind("<Return>", lambda ev: self.run_cmd())
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", padx=12, pady=8)
        self.button(row, "تشغيل", self.run_cmd).pack(side="right")
        quick = [("معلومات الجهاز", "shell getprop ro.product.model"),
                 ("البطارية", "shell dumpsys battery"), ("الأجهزة", "devices -l"),
                 ("إعادة التشغيل", "reboot")]
        for label, cmd in quick:
            self.button(row, label, lambda cm=cmd: (self.cmd.set(cm), self.run_cmd()), "light").pack(
                side="right", padx=4)
        self.adb_out = tk.Text(c, bg="#14121F", fg="#B8F5C8", font=("Consolas", 10), relief="flat")
        self.adb_out.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ================= مساعدات عامة =================
    def say(self, text):
        self.after(0, lambda: (self.log.insert("end", text + "\n"), self.log.see("end")))

    def set_status(self, text):
        self.after(0, lambda: self.status.config(text=text))

    def bg(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log.get("1.0", "end"))

    def need_device(self):
        if not self.serial:
            messagebox.showwarning(APP, "وصّل الموبايل بكابل USB وفعّل تصحيح USB، ثم اضغط «اتصال وتحديث».")
            return False
        return True

    def set_all(self, v):
        for var in self.checks.values():
            var.set(v)

    def pick_dir(self):
        d = filedialog.askdirectory()
        if d:
            self.out_dir.set(d)

    def open_dir(self):
        d = self.out_dir.get()
        os.makedirs(d, exist_ok=True)
        try:
            os.startfile(d)
        except AttributeError:
            subprocess.Popen(["xdg-open", d])

    # ================= الأجهزة =================
    def refresh_devices(self):
        def work():
            out = adb(["devices", "-l"])
            devs = []
            for line in out.splitlines()[1:]:
                p = line.split()
                if len(p) >= 2 and p[1] == "device":
                    model = next((x.split(":")[1] for x in p if x.startswith("model:")), "")
                    devs.append((p[0], f"{model} ({p[0]})"))
                elif len(p) >= 2 and p[1] == "unauthorized":
                    self.say(f"الجهاز {p[0]} غير مصرّح: وافق على رسالة التصحيح في الموبايل.")
            self.devs = devs

            def ui():
                self.dev_box["values"] = [d[1] for d in devs]
                if devs:
                    self.dev_box.current(0)
                    self.select_device()
                else:
                    self.serial = None
                    self.dev_box.set("")
                    self.dot.config(text="● غير متصل", fg=RED)
                    for v in self.info.values():
                        v.set("—")
                    self.status.config(text="مفيش جهاز متصل")
            self.after(0, ui)
            if not devs:
                self.say(out.strip() or "لا يوجد جهاز.")
        self.bg(work)

    def select_device(self):
        i = self.dev_box.current()
        if i >= 0:
            self.serial = self.devs[i][0]
            self.dot.config(text="● متصل", fg=GREEN)
            self.status.config(text="متصل: " + self.serial)
            self.bg(self.load_device_info)

    def wireless(self):
        paired = messagebox.askyesno(APP, "هل الجهاز مقترن بالفعل للتصحيح اللاسلكي؟\n(نعم = اتصال مباشر، لا = اقتران أولًا)")
        if not paired:
            a = simpledialog.askstring(APP, "عنوان الاقتران IP:PORT (من: تصحيح لاسلكي > الاقتران بالكود):", parent=self)
            code = simpledialog.askstring(APP, "كود الاقتران (6 أرقام):", parent=self) if a else None
            if a and code:
                self.say(adb(["pair", a.strip(), code.strip()]).strip())
        addr = simpledialog.askstring(APP, "عنوان الاتصال IP:PORT (يظهر في شاشة التصحيح اللاسلكي):", parent=self)
        if addr:
            def work():
                self.say(adb(["connect", addr.strip()]).strip())
                self.after(0, self.refresh_devices)
            self.bg(work)

    def getprop(self, p):
        return adb(["shell", "getprop", p], self.serial).strip()

    def battery(self):
        return prop_dict(adb(["shell", "dumpsys", "battery"], self.serial))

    def storage(self):
        lines = adb(["shell", "df", "-h", "/sdcard"], self.serial).strip().splitlines()
        if len(lines) >= 2:
            f = lines[-1].split()
            if len(f) >= 5:
                return f[1], f[2], f[3], f[4]
        return None

    def load_device_info(self):
        s = self.set_info
        s("model", f"{self.getprop('ro.product.manufacturer')} {self.getprop('ro.product.model')}".strip())
        s("android", f"{self.getprop('ro.build.version.release')} (API {self.getprop('ro.build.version.sdk')})")
        s("patch", self.getprop("ro.build.version.security_patch") or "—")
        s("serial", self.serial)
        b = self.battery()
        s("battery", (b.get("level", "?") + "%") if b else "—")
        st = self.storage()
        s("storage", f"{st[1]} / {st[0]}" if st else "—")
        self.load_counts()

    def set_info(self, k, v):
        self.after(0, lambda: self.info[k].set(v or "—"))

    def load_counts(self):
        for key, paths in PATHS.items():
            q = " ".join("'" + p + "'" for p in paths)
            out = adb(["shell", f"find {q} -type f 2>/dev/null | wc -l"], self.serial).strip()
            n = out if out.isdigit() else "0"
            self.after(0, lambda k=key, n=n: self.count_vars[k].set(f"{int(n):,} ملف"))
        for k in ("contacts", "calls", "sms"):
            self.after(0, lambda k=k: self.count_vars[k].set("عبر Frotta Helper"))
        self.after(0, lambda: self.count_vars["apps_list"].set("TXT"))

    # ================= النقل =================
    def start_transfer(self):
        if not self.need_device():
            return
        chosen = [k for k, v in self.checks.items() if v.get()]
        if not chosen:
            messagebox.showinfo(APP, "اختار نوع بيانات واحد على الأقل.")
            return
        self.bg(lambda: self.transfer(chosen))

    def transfer(self, chosen):
        base = os.path.join(self.out_dir.get(), datetime.datetime.now().strftime("%Y-%m-%d_%H-%M"))
        os.makedirs(base, exist_ok=True)
        total = len(chosen)
        self._hdir = None
        if any(x in chosen for x in ("contacts", "calls", "sms")):
            self._hdir = self.run_helper(base)
        self.after(0, lambda: self.prog.config(value=0))
        for n, k in enumerate(chosen, 1):
            self.set_status(f"جاري: {LABELS[k]} ({n}/{total})")
            self.say("== " + LABELS[k])
            try:
                if k in PATHS:
                    dest = os.path.join(base, k)
                    os.makedirs(dest, exist_ok=True)
                    for p in PATHS[k]:
                        out = adb(["pull", p, dest], self.serial).strip().splitlines()
                        if out:
                            self.say(out[-1])
                elif k == "contacts":
                    self.export_contacts(base)
                elif k == "calls":
                    self.export_calls(base)
                elif k == "sms":
                    self.export_sms(base)
                elif k == "apps_list":
                    out = adb(["shell", "pm", "list", "packages", "-3"], self.serial)
                    with open(os.path.join(base, "apps.txt"), "w", encoding="utf-8") as fh:
                        fh.write(out.replace("package:", ""))
                    self.say(f"{len(out.splitlines())} تطبيق")
            except Exception as ex:
                self.say(f"خطأ: {ex}")
            self.after(0, lambda v=n * 100 / total: self.prog.config(value=v))
        self.set_status("تم الحفظ في: " + base)
        self.say("انتهى. المجلد: " + base)

    def helper_apk(self):
        for rel in ("frotta-helper.apk", os.path.join("helper", "frotta-helper.apk"),
                    os.path.join("..", "android-helper", "app", "build", "outputs", "apk", "debug", "app-debug.apk")):
            p = os.path.join(APP_DIR, rel)
            if os.path.exists(p):
                return p
        return None

    def run_helper(self, base):
        apk = self.helper_apk()
        if not apk:
            self.say("Frotta Helper APK غير موجود؛ هنستخدم الطريقة المباشرة (قد تفشل على الأجهزة الجديدة).")
            return None
        self.say("تثبيت Frotta Helper ...")
        self.say(adb(["install", "-r", apk], self.serial).strip())
        for perm in ("READ_CONTACTS", "READ_CALL_LOG", "READ_SMS"):
            adb(["shell", "pm", "grant", HELPER_PKG, "android.permission." + perm], self.serial)
        adb(["shell", "rm", "-rf", HELPER_DIR], self.serial)
        self.say("تشغيل التصدير على الموبايل (خلي الشاشة مفتوحة) ...")
        adb(["shell", "am", "start", "-n", HELPER_PKG + "/.MainActivity", "--ez", "auto", "true"], self.serial)
        for _ in range(60):
            time.sleep(1)
            if "done.txt" in adb(["shell", "ls", HELPER_DIR], self.serial):
                break
        else:
            self.say("انتهت المهلة؛ تأكد إن الموبايل مفتوح وإن الصلاحيات اتمنحت.")
            return None
        dest = os.path.join(base, "_helper")
        os.makedirs(dest, exist_ok=True)
        adb(["pull", HELPER_DIR, dest], self.serial)
        hdir = os.path.join(dest, "export")
        report = os.path.join(hdir, "done.txt")
        if os.path.exists(report):
            self.say(open(report, encoding="utf-8").read().strip())
        return hdir

    def from_helper(self, base, name):
        src = os.path.join(self._hdir or "", name)
        if self._hdir and os.path.exists(src):
            shutil.copy(src, os.path.join(base, name))
            self.say(name + ": تم عبر Frotta Helper")
            return True
        return False

    def write_csv(self, path, header, rows):
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    def query(self, uri, keys):
        out = adb(["shell", "content", "query", "--uri", uri, "--projection", ":".join(keys)], self.serial)
        if "Error" in out[:200] or "Exception" in out[:200]:
            self.say("الموبايل رفض القراءة (قيود الأندرويد). " + out.strip()[:150])
        return parse_rows(out, keys)

    @staticmethod
    def fmt_date(ms):
        try:
            return datetime.datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            return ms

    def export_contacts(self, base):
        if self.from_helper(base, "contacts.csv"):
            return
        rows = self.query("content://com.android.contacts/data/phones", ["display_name", "data1"])
        self.write_csv(os.path.join(base, "contacts.csv"), ["الاسم", "الرقم"],
                       [(r["display_name"], r["data1"]) for r in rows])
        self.say(f"جهات الاتصال: {len(rows)}")

    def export_calls(self, base):
        if self.from_helper(base, "call_log.csv"):
            return
        types = {"1": "وارد", "2": "صادر", "3": "فائت", "5": "مرفوض"}
        rows = self.query("content://call_log/calls", ["number", "name", "date", "duration", "type"])
        out = [(r["name"], r["number"], self.fmt_date(r["date"]), r["duration"],
                types.get(r["type"], r["type"])) for r in rows]
        self.write_csv(os.path.join(base, "call_log.csv"),
                       ["الاسم", "الرقم", "التاريخ", "المدة (ث)", "النوع"], out)
        self.say(f"سجل المكالمات: {len(out)}")

    def export_sms(self, base):
        if self.from_helper(base, "sms.csv"):
            return
        rows = self.query("content://sms", ["address", "date", "type", "body"])
        out = [(r["address"], self.fmt_date(r["date"]), "وارد" if r["type"] == "1" else "صادر", r["body"])
               for r in rows]
        self.write_csv(os.path.join(base, "sms.csv"), ["الرقم", "التاريخ", "النوع", "النص"], out)
        self.say(f"الرسائل: {len(out)}")

    # ================= التطبيقات =================
    def load_apps(self):
        if not self.need_device():
            return

        def work():
            self.set_status("جاري قراءة التطبيقات ...")
            flag = [] if self.show_sys.get() else ["-3"]
            out = adb(["shell", "pm", "list", "packages", "-i"] + flag, self.serial)
            apps = []
            for line in out.splitlines():
                line = line.strip()
                if not line.startswith("package:"):
                    continue
                pkg, _, inst = line[8:].partition("installer=")
                inst = inst.strip()
                apps.append({"pkg": pkg.strip(), "ver": "", "src": INSTALLERS.get(inst, inst)})
            apps.sort(key=lambda a: a["pkg"])
            self.all_apps = apps
            self.after(0, self.render_apps)
            self.say(f"التطبيقات المثبتة: {len(apps)}")
            self.set_status(f"تم قراءة {len(apps)} تطبيق")
            self.fetch_versions(apps)
        self.bg(work)

    def fetch_versions(self, apps):
        wanted = {a["pkg"]: a for a in apps}
        out = adb(["shell", "dumpsys", "package", "packages"], self.serial, timeout=120)
        cur = None
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("Package ["):
                cur = s[9:s.find("]")]
            elif cur in wanted and s.startswith("versionName=") and not wanted[cur]["ver"]:
                wanted[cur]["ver"] = s.split("=", 1)[1]
        self.after(0, self.render_apps)

    def render_apps(self):
        q = self.search.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        shown = 0
        for a in self.all_apps:
            if q in a["pkg"].lower():
                self.tree.insert("", "end", iid=a["pkg"], values=(a["pkg"], a["ver"], a["src"]))
                shown += 1
        self.app_count.config(text=f"عدد التطبيقات: {shown} من {len(self.all_apps)}")

    def selected_apps(self):
        return list(self.tree.selection())

    def install_apk(self):
        if not self.need_device():
            return
        files = filedialog.askopenfilenames(filetypes=[("APK", "*.apk")])

        def work():
            for f in files:
                self.say(f"تثبيت {os.path.basename(f)} ...")
                self.say(adb(["install", "-r", f], self.serial).strip())
            self.load_apps()
        if files:
            self.bg(work)

    def uninstall_app(self):
        apps = self.selected_apps()
        if not apps or not self.need_device():
            return
        if not messagebox.askyesno(APP, "هتحذف:\n" + "\n".join(apps[:10]) + "\n\nمتأكد؟"):
            return

        def work():
            for a in apps:
                self.say(f"حذف {a}: " + adb(["uninstall", a], self.serial).strip())
            self.load_apps()
        self.bg(work)

    def pull_apk(self):
        apps = self.selected_apps()
        if not apps or not self.need_device():
            return
        dest = filedialog.askdirectory()
        if not dest:
            return

        def work():
            for a in apps:
                for line in adb(["shell", "pm", "path", a], self.serial).splitlines():
                    if line.startswith("package:"):
                        p = line[8:].strip()
                        name = a + ("" if p.endswith("base.apk") else "_" + os.path.basename(p))
                        self.say(adb(["pull", p, os.path.join(dest, name + ".apk")], self.serial).strip())
        self.bg(work)

    # ================= الفحص =================
    def run_diag(self):
        if not self.need_device():
            return
        self.bg(self._diag)

    def _diag(self):
        self.set_status("جاري الفحص ...")
        g = self.getprop
        rows = [
            ("الجهاز", "الشركة", g("ro.product.manufacturer")),
            ("الجهاز", "الموديل", g("ro.product.model")),
            ("الجهاز", "أندرويد", f"{g('ro.build.version.release')} (API {g('ro.build.version.sdk')})"),
            ("الجهاز", "تحديث الأمان", g("ro.build.version.security_patch")),
            ("الجهاز", "المعالج", g("ro.hardware")),
            ("الجهاز", "المعمارية", g("ro.product.cpu.abi")),
            ("الشبكة", "المشغّل", g("gsm.operator.alpha")),
        ]
        b = self.battery()
        health = {"2": "سليمة", "3": "سخونة زائدة", "4": "تالفة", "5": "فولتية زائدة"}
        status = {"2": "يشحن", "3": "لا يشحن", "4": "غير مشحون", "5": "ممتلئة"}
        if b:
            try:
                temp = f"{int(b.get('temperature', '0')) / 10:.1f} °C"
            except ValueError:
                temp = "—"
            rows += [("البطارية", "المستوى", b.get("level", "?") + "%"),
                     ("البطارية", "الحالة", status.get(b.get("status", ""), b.get("status", "—"))),
                     ("البطارية", "الصحة", health.get(b.get("health", ""), b.get("health", "—"))),
                     ("البطارية", "الحرارة", temp)]
        st = self.storage()
        if st:
            rows += [("التخزين", "الإجمالي", st[0]), ("التخزين", "المستخدم", f"{st[1]} ({st[3]})"),
                     ("التخزين", "المتاح", st[2])]
        mem = prop_dict(adb(["shell", "cat", "/proc/meminfo"], self.serial))
        for k, label in (("MemTotal", "إجمالي الرام"), ("MemAvailable", "المتاح")):
            try:
                rows.append(("الذاكرة", label, f"{int(mem[k].split()[0]) / 1048576:.2f} GB"))
            except (KeyError, ValueError, IndexError):
                pass
        size = adb(["shell", "wm", "size"], self.serial).strip().split(":")[-1].strip()
        dens = adb(["shell", "wm", "density"], self.serial).strip().split(":")[-1].strip()
        rows += [("الشاشة", "الدقة", size), ("الشاشة", "الكثافة", dens)]

        def ui():
            self.dtree.delete(*self.dtree.get_children())
            for r in rows:
                self.dtree.insert("", "end", values=r)
        self.after(0, ui)
        self.set_status("تم الفحص")

    def copy_diag(self):
        lines = ["\t".join(map(str, self.dtree.item(i, "values"))) for i in self.dtree.get_children()]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.say("تم نسخ تقرير الفحص.")

    # ================= أدوات =================
    def run_cmd(self):
        args = self.cmd.get().split()
        if not args:
            return
        if args[0] != "devices" and not self.need_device():
            return

        def work():
            out = adb(args, self.serial, timeout=120).strip()
            self.after(0, lambda: (self.adb_out.insert("end", "> adb " + " ".join(args) + "\n" + out + "\n\n"),
                                   self.adb_out.see("end")))
        self.bg(work)

    def screenshot(self):
        if not self.need_device():
            return

        def work():
            os.makedirs(self.out_dir.get(), exist_ok=True)
            name = datetime.datetime.now().strftime("shot_%H-%M-%S.png")
            adb(["shell", "screencap", "-p", "/sdcard/_frotta.png"], self.serial)
            self.say(adb(["pull", "/sdcard/_frotta.png", os.path.join(self.out_dir.get(), name)], self.serial).strip())
            adb(["shell", "rm", "/sdcard/_frotta.png"], self.serial)
        self.bg(work)

    def mirror(self):
        if not self.need_device():
            return
        s = shutil.which("scrcpy") or next(
            (p for p in (os.path.join(APP_DIR, "scrcpy", "scrcpy.exe"), os.path.join(APP_DIR, "scrcpy.exe"))
             if os.path.exists(p)), None)
        if not s:
            messagebox.showinfo(APP, "scrcpy مش موجود. نزّله من github.com/Genymobile/scrcpy وضعه بجانب البرنامج.")
            return
        subprocess.Popen([s, "-s", self.serial], creationflags=NOFLAG)


if __name__ == "__main__":
    Frotta().mainloop()
