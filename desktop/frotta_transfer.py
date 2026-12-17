"""
Frotta Transfer 1.0
نقل بيانات هواتف الأندرويد إلى الويندوز عبر ADB
المتطلبات: Python 3.9+ و adb (platform-tools) في PATH أو بجانب الملف
"""
import csv
import datetime
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP = "Frotta Transfer"
VERSION = "1.0"
NOFLAG = getattr(subprocess, "CREATE_NO_WINDOW", 0)
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
HELPER_PKG = "com.frotta.helper"
HELPER_DIR = "/sdcard/Android/data/" + HELPER_PKG + "/files/export"


def find_adb():
    here = APP_DIR
    for p in (os.path.join(here, "platform-tools", "adb.exe"),
              os.path.join(here, "adb.exe")):
        if os.path.exists(p):
            return p
    return shutil.which("adb") or "adb"


ADB = find_adb()


def adb(args, serial=None, timeout=None):
    cmd = [ADB] + (["-s", serial] if serial else []) + args
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=NOFLAG)
    return (r.stdout or "") + (r.stderr or "")


def parse_rows(output, keys):
    """تحليل ناتج: adb shell content query"""
    rows, cur = [], None
    for line in output.splitlines():
        if line.startswith("Row:"):
            cur = line
            rows.append(cur)
        elif cur is not None and rows:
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


class Frotta(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} {VERSION}")
        self.geometry("980x680")
        self.minsize(860, 600)
        self.serial = None
        self.out_dir = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Frotta_Backup"))
        self.checks = {}
        self.build_ui()
        self.refresh_devices()

    # ---------- واجهة ----------
    def build_ui(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text=APP, font=("Segoe UI", 16, "bold")).pack(side="left")
        ttk.Button(top, text="تحديث الاتصال", command=self.refresh_devices).pack(side="right")
        self.dev_box = ttk.Combobox(top, state="readonly", width=34)
        self.dev_box.pack(side="right", padx=8)
        self.dev_box.bind("<<ComboboxSelected>>", lambda e: self.select_device())
        ttk.Label(top, text="الجهاز:").pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8)
        self.tab_transfer()
        self.tab_apps()
        self.tab_adb()
        self.tab_tools()

        self.log = tk.Text(self, height=9, bg="#111", fg="#9f9", font=("Consolas", 9))
        self.log.pack(fill="x", padx=8, pady=8)
        self.status = ttk.Label(self, text="جاهز", anchor="w")
        self.status.pack(fill="x", padx=8, pady=(0, 6))

    def tab_transfer(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="نقل البيانات")
        items = [
            ("photos", "الصور", ["/sdcard/DCIM", "/sdcard/Pictures"]),
            ("videos", "الفيديوهات", ["/sdcard/Movies"]),
            ("music", "الموسيقى", ["/sdcard/Music"]),
            ("docs", "المستندات", ["/sdcard/Documents"]),
            ("downloads", "التنزيلات", ["/sdcard/Download"]),
            ("whatsapp", "واتساب العادي", ["/sdcard/Android/media/com.whatsapp/WhatsApp",
                                           "/sdcard/WhatsApp"]),
            ("whatsapp_b", "واتساب الأعمال", ["/sdcard/Android/media/com.whatsapp.w4b/WhatsApp Business",
                                              "/sdcard/WhatsApp Business"]),
            ("contacts", "جهات الاتصال (CSV)", None),
            ("calls", "سجل المكالمات (CSV)", None),
            ("sms", "الرسائل (CSV)", None),
            ("apps_list", "قائمة التطبيقات المثبتة (TXT)", None),
        ]
        self.items = {k: (label, paths) for k, label, paths in items}
        grid = ttk.Frame(f)
        grid.pack(fill="x")
        for i, (k, label, _) in enumerate(items):
            v = tk.BooleanVar()
            self.checks[k] = v
            ttk.Checkbutton(grid, text=label, variable=v).grid(
                row=i // 2, column=i % 2, sticky="w", padx=20, pady=5)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=12)
        ttk.Button(bar, text="تحديد الكل", command=lambda: self.set_all(True)).pack(side="left")
        ttk.Button(bar, text="إلغاء الكل", command=lambda: self.set_all(False)).pack(side="left", padx=6)
        ttk.Button(bar, text="تغيير المجلد", command=self.pick_dir).pack(side="right")
        ttk.Entry(bar, textvariable=self.out_dir, width=50).pack(side="right", padx=6)
        ttk.Label(bar, text="الحفظ في:").pack(side="right")
        self.prog = ttk.Progressbar(f, mode="determinate")
        self.prog.pack(fill="x", pady=6)
        ttk.Button(f, text="حفظ على الكمبيوتر", command=self.start_transfer).pack(pady=6, ipadx=30, ipady=6)

    def tab_apps(self):
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text="التطبيقات و APK")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="قراءة التطبيقات", command=self.load_apps).pack(side="left")
        ttk.Button(bar, text="تثبيت APK", command=self.install_apk).pack(side="left", padx=6)
        ttk.Button(bar, text="حذف المحدد", command=self.uninstall_app).pack(side="left")
        ttk.Button(bar, text="حفظ APK للمحدد", command=self.pull_apk).pack(side="left", padx=6)
        self.show_sys = tk.BooleanVar()
        ttk.Checkbutton(bar, text="إظهار تطبيقات النظام", variable=self.show_sys).pack(side="right")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.filter_apps())
        ttk.Entry(bar, textvariable=self.search, width=24).pack(side="right", padx=6)
        self.app_list = tk.Listbox(f, selectmode="extended")
        self.app_list.pack(fill="both", expand=True, pady=8)
        self.all_apps = []

    def tab_adb(self):
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text="أدوات ADB")
        ttk.Label(f, text="الأمر (بدون كلمة adb):").pack(anchor="w")
        self.cmd = tk.StringVar(value="shell getprop ro.product.model")
        e = ttk.Entry(f, textvariable=self.cmd)
        e.pack(fill="x", pady=4)
        e.bind("<Return>", lambda ev: self.run_cmd())
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="تشغيل", command=self.run_cmd).pack(side="left")
        for label, c in [("معلومات الجهاز", "shell getprop ro.product.model"),
                         ("البطارية", "shell dumpsys battery"),
                         ("إعادة التشغيل", "reboot")]:
            ttk.Button(bar, text=label, command=lambda c=c: (self.cmd.set(c), self.run_cmd())).pack(side="left", padx=4)

    def tab_tools(self):
        f = ttk.Frame(self.nb, padding=14)
        self.nb.add(f, text="أدوات")
        ttk.Button(f, text="عرض الشاشة (يحتاج scrcpy)", command=self.mirror).pack(anchor="w", pady=6)
        ttk.Button(f, text="لقطة شاشة", command=self.screenshot).pack(anchor="w", pady=6)
        ttk.Button(f, text="معلومات الجهاز والبطارية", command=self.device_info).pack(anchor="w", pady=6)
        ttk.Label(f, text="لعرض الشاشة: نزّل scrcpy وحط مجلده بجانب البرنامج أو في PATH.",
                  foreground="#666").pack(anchor="w", pady=12)

    # ---------- مساعدات ----------
    def say(self, text):
        self.after(0, lambda: (self.log.insert("end", text + "\n"), self.log.see("end")))

    def set_status(self, text):
        self.after(0, lambda: self.status.config(text=text))

    def bg(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def need_device(self):
        if not self.serial:
            messagebox.showwarning(APP, "وصّل الموبايل بكابل USB وفعّل تصحيح USB، وبعدين اضغط تحديث الاتصال.")
            return False
        return True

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
            def ui():
                self.devs = devs
                self.dev_box["values"] = [d[1] for d in devs]
                if devs:
                    self.dev_box.current(0)
                    self.select_device()
                else:
                    self.serial = None
                    self.dev_box.set("")
                    self.status.config(text="مفيش جهاز متصل")
            self.after(0, ui)
            self.say(out.strip() or "adb غير موجود. ضعه بجانب البرنامج أو في PATH.")
        self.bg(work)

    def select_device(self):
        i = self.dev_box.current()
        if i >= 0:
            self.serial = self.devs[i][0]
            self.status.config(text=f"متصل: {self.serial}")

    def set_all(self, v):
        for var in self.checks.values():
            var.set(v)

    def pick_dir(self):
        d = filedialog.askdirectory()
        if d:
            self.out_dir.set(d)

    # ---------- النقل ----------
    def start_transfer(self):
        if not self.need_device():
            return
        chosen = [k for k, v in self.checks.items() if v.get()]
        if not chosen:
            messagebox.showinfo(APP, "اختار نوع بيانات واحد على الأقل.")
            return
        self.bg(lambda: self.transfer(chosen))

    def transfer(self, chosen):
        base = os.path.join(self.out_dir.get(),
                            datetime.datetime.now().strftime("%Y-%m-%d_%H-%M"))
        os.makedirs(base, exist_ok=True)
        total = len(chosen)
        self._hdir = None
        if any(x in chosen for x in ("contacts", "calls", "sms")):
            self._hdir = self.run_helper(base)
        for n, k in enumerate(chosen, 1):
            label, paths = self.items[k]
            self.set_status(f"جاري: {label} ({n}/{total})")
            self.say(f"== {label}")
            try:
                if paths:
                    for p in paths:
                        dest = os.path.join(base, k)
                        os.makedirs(dest, exist_ok=True)
                        out = adb(["pull", p, dest], self.serial)
                        self.say(out.strip().splitlines()[-1] if out.strip() else "")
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
        """تثبيت Frotta Helper وتشغيله لتصدير جهات الاتصال والمكالمات والرسائل."""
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
        import time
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
        rep = os.path.join(hdir, "done.txt")
        if os.path.exists(rep):
            self.say(open(rep, encoding="utf-8").read().strip())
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
        out = adb(["shell", "content", "query", "--uri", uri,
                   "--projection", ":".join(keys)], self.serial)
        if "Error" in out[:200] or "Exception" in out[:200]:
            self.say("الموبايل رفض القراءة (قيود الأندرويد). " + out.strip()[:150])
        return parse_rows(out, keys)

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
        out = []
        for r in rows:
            try:
                d = datetime.datetime.fromtimestamp(int(r["date"]) / 1000).strftime("%Y-%m-%d %H:%M")
            except ValueError:
                d = r["date"]
            out.append((r["name"], r["number"], d, r["duration"], types.get(r["type"], r["type"])))
        self.write_csv(os.path.join(base, "call_log.csv"),
                       ["الاسم", "الرقم", "التاريخ", "المدة (ث)", "النوع"], out)
        self.say(f"سجل المكالمات: {len(out)}")

    def export_sms(self, base):
        if self.from_helper(base, "sms.csv"):
            return
        rows = self.query("content://sms", ["address", "date", "type", "body"])
        out = []
        for r in rows:
            try:
                d = datetime.datetime.fromtimestamp(int(r["date"]) / 1000).strftime("%Y-%m-%d %H:%M")
            except ValueError:
                d = r["date"]
            out.append((r["address"], d, "وارد" if r["type"] == "1" else "صادر", r["body"]))
        self.write_csv(os.path.join(base, "sms.csv"), ["الرقم", "التاريخ", "النوع", "النص"], out)
        self.say(f"الرسائل: {len(out)}")

    # ---------- التطبيقات ----------
    def load_apps(self):
        if not self.need_device():
            return
        def work():
            args = ["shell", "pm", "list", "packages"] + ([] if self.show_sys.get() else ["-3"])
            out = adb(args, self.serial)
            self.all_apps = sorted(l.replace("package:", "").strip()
                                   for l in out.splitlines() if l.startswith("package:"))
            self.after(0, self.filter_apps)
            self.say(f"عدد التطبيقات: {len(self.all_apps)}")
        self.bg(work)

    def filter_apps(self):
        q = self.search.get().lower()
        self.app_list.delete(0, "end")
        for a in self.all_apps:
            if q in a.lower():
                self.app_list.insert("end", a)

    def selected_apps(self):
        return [self.app_list.get(i) for i in self.app_list.curselection()]

    def install_apk(self):
        if not self.need_device():
            return
        files = filedialog.askopenfilenames(filetypes=[("APK", "*.apk")])
        def work():
            for fpath in files:
                self.say(f"تثبيت {os.path.basename(fpath)} ...")
                self.say(adb(["install", "-r", fpath], self.serial).strip())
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
                path = adb(["shell", "pm", "path", a], self.serial).splitlines()
                for line in path:
                    if line.startswith("package:"):
                        p = line[8:].strip()
                        name = a + ("" if p.endswith("base.apk") else "_" + os.path.basename(p))
                        self.say(adb(["pull", p, os.path.join(dest, name + ".apk")], self.serial).strip())
        self.bg(work)

    # ---------- ADB وأدوات ----------
    def run_cmd(self):
        if not self.need_device():
            return
        args = self.cmd.get().split()
        def work():
            self.say("> adb " + " ".join(args))
            self.say(adb(args, self.serial, timeout=120).strip())
        self.bg(work)

    def device_info(self):
        if not self.need_device():
            return
        def work():
            g = lambda p: adb(["shell", "getprop", p], self.serial).strip()
            self.say(f"الموديل: {g('ro.product.model')} | أندرويد {g('ro.build.version.release')} "
                     f"(API {g('ro.build.version.sdk')}) | الأمان: {g('ro.build.version.security_patch')}")
            bat = adb(["shell", "dumpsys", "battery"], self.serial)
            for l in bat.splitlines():
                if any(x in l for x in ("level", "temperature", "status")):
                    self.say(l.strip())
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
        s = shutil.which("scrcpy")
        if not s:
            messagebox.showinfo(APP, "scrcpy مش موجود. نزّله وحطه في PATH.")
            return
        subprocess.Popen([s, "-s", self.serial], creationflags=NOFLAG)


if __name__ == "__main__":
    Frotta().mainloop()
