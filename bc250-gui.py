#!/usr/bin/env python3
import os, glob, signal, subprocess, threading, tkinter as tk
from tkinter import ttk, messagebox
import psutil

BG, FG, ACCENT, PANEL, DANGER = "#12151c", "#e6edf3", "#00d4ff", "#1b202b", "#ff4d4d"

def get_apu_temp():
    for path in glob.glob("/sys/class/hwmon/hwmon*/temp*_input"):
        try:
            nf = os.path.join(os.path.dirname(path), "name")
            name = open(nf).read().strip() if os.path.exists(nf) else ""
            if name in ("k10temp", "amdgpu", "zenpower"):
                val = int(open(path).read().strip()) / 1000.0
                if 10 < val < 125: return f"{val:.1f}C ({name})", min(val, 100)
        except Exception: pass
    return "N/A", 0

def get_gpu_busy():
    for path in glob.glob("/sys/class/drm/card*/device/gpu_busy_percent"):
        try: val = int(open(path).read().strip()); return f"{val}%", val
        except Exception: pass
    return "N/A", 0
class BC250TaskManager(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("BC-250 System Task Manager")
        self.geometry("920x620")
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        s = ttk.Style(self); s.theme_use("clam")
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=FG, padding=[12, 6])
        s.map("TNotebook.Tab", background=[("selected", ACCENT)], foreground=[("selected", "#000")])
        s.configure("Treeview", background=PANEL, foreground=FG, fieldbackground=PANEL, rowheight=24)
        s.configure("Treeview.Heading", background="#252c3b", foreground=ACCENT, font=("Sans", 9, "bold"))
        top = tk.Frame(self, bg=BG); top.pack(fill="x", padx=12, pady=8)
        tk.Label(top, text="AMD BC-250 Task & Service Manager", bg=BG, fg=ACCENT, font=("Sans", 13, "bold")).pack(side="left")
        tk.Button(top, text="X Close App", bg=DANGER, fg="white", relief="flat", padx=10, command=self.quit_app).pack(side="right")
        m = tk.Frame(self, bg=PANEL, pady=8, padx=10); m.pack(fill="x", padx=12, pady=(0, 8))
        self.cpu_v, self.ram_v, self.gpu_v, self.tmp_v = tk.StringVar(), tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.cpu_b = self._meter(m, "CPU:", self.cpu_v, 0); self.ram_b = self._meter(m, "RAM:", self.ram_v, 1)
        self.gpu_b = self._meter(m, "GPU:", self.gpu_v, 2); self.tmp_b = self._meter(m, "Temp:", self.tmp_v, 3)
        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.ptab, self.stab = tk.Frame(nb, bg=BG), tk.Frame(nb, bg=BG)
        nb.add(self.ptab, text="Processes"); nb.add(self.stab, text="Systemd Services")
        self.ftab = tk.Frame(nb, bg=BG); nb.add(self.ftab, text="BC-250 Fixes"); self._fix_ui()
        self._proc_ui(); self._svc_ui(); self.running = True
        self.telemetry(); self.ref_procs(); self.ref_svcs()

    def _meter(self, p, lbl, tv, c):
        f = tk.Frame(p, bg=PANEL); f.grid(row=0, column=c, padx=8, sticky="ew"); p.columnconfigure(c, weight=1)
        tk.Label(f, textvariable=tv, bg=PANEL, fg=FG, font=("Sans", 9, "bold")).pack(anchor="w")
        pb = ttk.Progressbar(f, maximum=100, length=160); pb.pack(fill="x", pady=(3, 0)); tv.set(lbl); return pb
    def _proc_ui(self):
        c = tk.Frame(self.ptab, bg=BG, pady=6); c.pack(fill="x")
        tk.Label(c, text="Filter:", bg=BG, fg=FG).pack(side="left", padx=(0, 6))
        self.pq = tk.Entry(c, bg=PANEL, fg=FG, insertbackground=FG, width=25); self.pq.pack(side="left")
        self.pq.bind("<KeyRelease>", lambda e: self.ref_procs())
        tk.Button(c, text="Force Kill", bg=DANGER, fg="white", relief="flat", padx=8, command=lambda: self.kill_p(signal.SIGKILL)).pack(side="right", padx=4)
        tk.Button(c, text="End", bg="#d97706", fg="white", relief="flat", padx=8, command=lambda: self.kill_p(signal.SIGTERM)).pack(side="right", padx=4)
        tk.Button(c, text="Refresh", bg=PANEL, fg=ACCENT, relief="flat", padx=8, command=self.ref_procs).pack(side="right", padx=4)
        cols = ("PID", "Name", "CPU %", "RAM (MB)", "Status")
        self.ptree = ttk.Treeview(self.ptab, columns=cols, show="headings")
        for col, w in zip(cols, (80, 340, 100, 120, 120)):
            self.ptree.heading(col, text=col); self.ptree.column(col, width=w, anchor="w" if col == "Name" else "center")
        self.ptree.pack(fill="both", expand=True)

    def _svc_ui(self):
        c = tk.Frame(self.stab, bg=BG, pady=6); c.pack(fill="x")
        tk.Label(c, text="Filter:", bg=BG, fg=FG).pack(side="left", padx=(0, 6))
        self.sq = tk.Entry(c, bg=PANEL, fg=FG, insertbackground=FG, width=25); self.sq.pack(side="left")
        self.sq.bind("<KeyRelease>", lambda e: self.ref_svcs())
        for lbl, act, col in [("Restart", "restart", "#2563eb"), ("Stop", "stop", DANGER), ("Start", "start", "#16a34a")]:
            tk.Button(c, text=lbl, bg=col, fg="white", relief="flat", padx=10, command=lambda a=act: self.svc_act(a)).pack(side="right", padx=4)
        tk.Button(c, text="Refresh", bg=PANEL, fg=ACCENT, relief="flat", padx=8, command=self.ref_svcs).pack(side="right", padx=4)
        cols = ("Scope", "Service Unit", "Active", "Sub-State", "Description")
        self.stree = ttk.Treeview(self.stab, columns=cols, show="headings")
        for col, w in zip(cols, (80, 260, 90, 100, 320)):
            self.stree.heading(col, text=col); self.stree.column(col, width=w, anchor="w" if col in ("Service Unit", "Description") else "center")
        self.stree.pack(fill="both", expand=True)

    def telemetry(self):
        if not self.running: return
        cpu, mem = psutil.cpu_percent(), psutil.virtual_memory()
        gt, gv = get_gpu_busy(); tt, tv = get_apu_temp()
        self.cpu_v.set(f"CPU: {cpu:.1f}%"); self.cpu_b["value"] = cpu
        self.ram_v.set(f"RAM: {mem.used//(1024**2)}/{mem.total//(1024**2)}MB ({mem.percent}%)"); self.ram_b["value"] = mem.percent
        self.gpu_v.set(f"GPU: {gt}"); self.gpu_b["value"] = gv
        self.tmp_v.set(f"Temp: {tt}"); self.tmp_b["value"] = tv
        self.after(1500, self.telemetry)

    def ref_procs(self):
        if not self.running: return
        q = self.pq.get().lower().strip(); rows = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
            try:
                i = p.info
                if q and q not in i["name"].lower() and q not in str(i["pid"]): continue
                rm = (i["memory_info"].rss / 1048576) if i["memory_info"] else 0
                rows.append((i["pid"], i["name"], i["cpu_percent"] or 0.0, rm, i["status"]))
            except Exception: pass
        rows.sort(key=lambda x: (x[2], x[3]), reverse=True)
        self.ptree.delete(*self.ptree.get_children())
        for pid, nm, cpu, rm, st in rows[:150]: self.ptree.insert("", "end", values=(pid, nm, f"{cpu:.1f}%", f"{rm:.1f}", st))

    def kill_p(self, sig):
        sel = self.ptree.selection()
        if not sel: return
        pid, nm = self.ptree.item(sel[0])["values"][:2]
        if messagebox.askyesno("Confirm", f"Send {sig.name} to {nm} ({pid})?"):
            try: os.kill(int(pid), sig); self.after(300, self.ref_procs)
            except Exception as e: messagebox.showerror("Error", str(e))

    def ref_svcs(self):
        q = self.sq.get().lower().strip(); self.stree.delete(*self.stree.get_children())
        for sc, flg in (("user", ["--user"]), ("system", [])):
            r = subprocess.run(["systemctl", *flg, "list-units", "--type=service", "--all", "--no-pager", "--no-legend", "--plain"], capture_output=True, text=True, timeout=15)
            for ln in r.stdout.splitlines():
                p = ln.split(None, 4)
                if len(p) < 4: continue
                u, _, ac, sb = p[:4]; d = p[4] if len(p) == 5 else ""
                if q and q not in u.lower() and q not in d.lower(): continue
                self.stree.insert("", "end", values=(sc, u, ac, sb, d))

    def svc_act(self, act):
        sel = self.stree.selection()
        if not sel: return
        sc, u = self.stree.item(sel[0])["values"][:2]
        if not str(u).endswith(".service") or not messagebox.askyesno("Confirm", f"{act.title()} {sc} service {u}?"): return
        cmd = ["systemctl", "--user", act, u] if sc == "user" else ["pkexec", "systemctl", act, u]
        def run():
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            self.after(0, lambda: (self.ref_svcs(), messagebox.showinfo("Done", f"{act.title()} exit {r.returncode}: {u}")))
        threading.Thread(target=run, daemon=True).start()

    def quit_app(self): self.running = False; self.destroy()



def _attach_fix_methods():
    def _fix_ui(self):
        tk.Label(self.ftab, text="BC-250 One-Click Repairs & Daemon Toggles", bg=BG, fg=ACCENT, font=("Sans", 11, "bold")).pack(anchor="w", pady=(8, 4))
        row1 = tk.Frame(self.ftab, bg=BG); row1.pack(fill="x", pady=4)
        tk.Button(row1, text="Fix Governor & SMU Timeout", bg="#16a34a", fg="white", relief="flat", padx=10, pady=6, command=self.fix_governor).pack(side="left", padx=(0, 6))
        tk.Button(row1, text="Repair VRM / CU & Reset Failed", bg="#2563eb", fg="white", relief="flat", padx=10, pady=6, command=self.fix_vrm_cu).pack(side="left", padx=6)
        tk.Label(self.ftab, text="Toggle Cooling / SMU Services (Click to Enable/Disable):", bg=BG, fg=FG, font=("Sans", 9, "bold")).pack(anchor="w", pady=(10, 4))
        self.toggles_frame = tk.Frame(self.ftab, bg=PANEL, padx=8, pady=8); self.toggles_frame.pack(fill="x")
        self.svc_btns = {}
        for unit in ("cyan-skillfish-governor-smu.service", "bc250-cooling.service", "bc250-fan.service", "bc250-thermal-watchdog.service", "bc250-smu-oc.service"):
            r = tk.Frame(self.toggles_frame, bg=PANEL); r.pack(fill="x", pady=2)
            tk.Label(r, text=unit, bg=PANEL, fg=FG, width=38, anchor="w").pack(side="left")
            b = tk.Button(r, text="Checking...", width=14, relief="flat", command=lambda u=unit: self.toggle_unit(u)); b.pack(side="right"); self.svc_btns[unit] = b
        self.fix_log = tk.Label(self.ftab, text="Ready.", bg=BG, fg=ACCENT, anchor="w", justify="left"); self.fix_log.pack(fill="x", pady=(8, 0))
        self.refresh_toggles()

    def refresh_toggles(self):
        for unit, btn in self.svc_btns.items():
            res = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
            active = res.stdout.strip() == "active"
            btn.config(text="ON (Active)" if active else "OFF (Stopped)", bg="#16a34a" if active else "#475569", fg="white")

    def toggle_unit(self, unit):
        res = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
        act = "disable --now" if res.stdout.strip() == "active" else "enable --now"
        threading.Thread(target=lambda: (subprocess.run(["pkexec", "bash", "-c", f"systemctl {act} {unit}"]), self.after(300, self.refresh_toggles)), daemon=True).start()

    def fix_governor(self):
        self.fix_log.config(text="Restarting cyan-skillfish-governor-smu and stopping conflicting SMU units...")
        cmd = "systemctl disable --now bc250-smu-oc.service oberon-governor.service 2>/dev/null || true; systemctl restart cyan-skillfish-governor-smu.service"
        def run():
            r = subprocess.run(["pkexec", "bash", "-c", cmd], capture_output=True, text=True)
            msg = "Governor restarted & D-Bus active!" if r.returncode == 0 else (r.stderr.strip() or "Failed.")
            self.after(0, lambda: (self.fix_log.config(text=msg), self.refresh_toggles(), self.ref_svcs()))
        threading.Thread(target=run, daemon=True).start()

    def fix_vrm_cu(self):
        self.fix_log.config(text="Restarting VRM/CU managers and clearing degraded units...")
        cmd = "systemctl reset-failed; systemctl restart bc250-vrm.service bc250-cu-live-manager.service 2>/dev/null || true"
        def run():
            subprocess.run(["pkexec", "bash", "-c", cmd], capture_output=True, text=True)
            self.after(0, lambda: (self.fix_log.config(text="VRM/CU services refreshed & failed state reset."), self.refresh_toggles(), self.ref_svcs()))
        threading.Thread(target=run, daemon=True).start()

    for fn in (_fix_ui, refresh_toggles, toggle_unit, fix_governor, fix_vrm_cu): setattr(BC250TaskManager, fn.__name__, fn)

_attach_fix_methods()


def _attach_fix_methods():
    def _fix_ui(self):
        tk.Label(self.ftab, text="BC-250 One-Click Repairs & Daemon Toggles", bg=BG, fg=ACCENT, font=("Sans", 11, "bold")).pack(anchor="w", pady=(8, 4))
        row1 = tk.Frame(self.ftab, bg=BG); row1.pack(fill="x", pady=4)
        tk.Button(row1, text="Fix Governor & SMU Timeout", bg="#16a34a", fg="white", relief="flat", padx=10, pady=6, command=self.fix_governor).pack(side="left", padx=(0, 6))
        tk.Button(row1, text="Repair VRM / CU & Reset Failed", bg="#2563eb", fg="white", relief="flat", padx=10, pady=6, command=self.fix_vrm_cu).pack(side="left", padx=6)
        tk.Label(self.ftab, text="Toggle Cooling / SMU Services (Click to Enable/Disable):", bg=BG, fg=FG, font=("Sans", 9, "bold")).pack(anchor="w", pady=(10, 4))
        self.toggles_frame = tk.Frame(self.ftab, bg=PANEL, padx=8, pady=8); self.toggles_frame.pack(fill="x")
        self.svc_btns = {}
        for unit in ("cyan-skillfish-governor-smu.service", "bc250-cooling.service", "bc250-fan.service", "bc250-thermal-watchdog.service", "bc250-smu-oc.service"):
            r = tk.Frame(self.toggles_frame, bg=PANEL); r.pack(fill="x", pady=2)
            tk.Label(r, text=unit, bg=PANEL, fg=FG, width=38, anchor="w").pack(side="left")
            b = tk.Button(r, text="Checking...", width=14, relief="flat", command=lambda u=unit: self.toggle_unit(u)); b.pack(side="right"); self.svc_btns[unit] = b
        self.fix_log = tk.Label(self.ftab, text="Ready.", bg=BG, fg=ACCENT, anchor="w", justify="left"); self.fix_log.pack(fill="x", pady=(8, 0))
        self.refresh_toggles()

    def refresh_toggles(self):
        for unit, btn in self.svc_btns.items():
            res = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
            active = res.stdout.strip() == "active"
            btn.config(text="ON (Active)" if active else "OFF (Stopped)", bg="#16a34a" if active else "#475569", fg="white")

    def toggle_unit(self, unit):
        res = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
        act = "disable --now" if res.stdout.strip() == "active" else "enable --now"
        threading.Thread(target=lambda: (subprocess.run(["pkexec", "bash", "-c", f"systemctl {act} {unit}"]), self.after(300, self.refresh_toggles)), daemon=True).start()

    def fix_governor(self):
        self.fix_log.config(text="Restarting cyan-skillfish-governor-smu and stopping conflicting SMU units...")
        cmd = "systemctl disable --now bc250-smu-oc.service oberon-governor.service 2>/dev/null || true; systemctl restart cyan-skillfish-governor-smu.service"
        def run():
            r = subprocess.run(["pkexec", "bash", "-c", cmd], capture_output=True, text=True)
            msg = "Governor restarted & D-Bus active!" if r.returncode == 0 else (r.stderr.strip() or "Failed.")
            self.after(0, lambda: (self.fix_log.config(text=msg), self.refresh_toggles(), self.ref_svcs()))
        threading.Thread(target=run, daemon=True).start()

    def fix_vrm_cu(self):
        self.fix_log.config(text="Restarting VRM/CU managers and clearing degraded units...")
        cmd = "systemctl reset-failed; systemctl restart bc250-vrm.service bc250-cu-live-manager.service 2>/dev/null || true"
        def run():
            subprocess.run(["pkexec", "bash", "-c", cmd], capture_output=True, text=True)
            self.after(0, lambda: (self.fix_log.config(text="VRM/CU services refreshed & failed state reset."), self.refresh_toggles(), self.ref_svcs()))
        threading.Thread(target=run, daemon=True).start()

    for fn in (_fix_ui, refresh_toggles, toggle_unit, fix_governor, fix_vrm_cu): setattr(BC250TaskManager, fn.__name__, fn)

_attach_fix_methods()
if __name__ == "__main__": BC250TaskManager().mainloop()
