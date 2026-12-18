#!/usr/bin/env python3
"""
Optimizador de Imágenes para Web — Interfaz Gráfica
Ejecutar: python optimizar_imagenes_gui.py
"""

import sys
import subprocess

# ── Auto-instalar dependencias ──────────────────────────────
def pip_install(pkg):
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", pkg, "-q", "--break-system-packages"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

for pkg in ["Pillow", "pillow-heif"]:
    try:
        __import__(pkg.lower().replace("-","_").split(".")[0])
    except ImportError:
        pip_install(pkg)

# ── Imports ─────────────────────────────────────────────────
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import threading
from PIL import Image, ImageOps
import pillow_heif
pillow_heif.register_heif_opener()

# ── Configuración ────────────────────────────────────────────
FORMATOS_ENTRADA = {".jpg",".jpeg",".png",".gif",".bmp",
                    ".tiff",".tif",".webp",".heic",".heif",".avif"}

TAMANIOS = {
    "Thumbnail  –  320px":  320,
    "Móvil      –  640px":  640,
    "Tablet     –  960px":  960,
    "Desktop    – 1280px": 1280,
    "Full HD    – 1920px": 1920,
    "Original   – sin cambio": None,
}

COLORES = {
    "bg":       "#1a1a2e",
    "panel":    "#16213e",
    "card":     "#0f3460",
    "accent":   "#e94560",
    "accent2":  "#533483",
    "text":     "#eaeaea",
    "subtext":  "#a0a0b8",
    "success":  "#4caf50",
    "warning":  "#ff9800",
    "border":   "#2a2a4a",
}

# ── Lógica de procesamiento ──────────────────────────────────
def formatear_bytes(b):
    for u in ["B","KB","MB","GB"]:
        if b < 1024: return f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} GB"

def preparar_imagen(img, fmt):
    img = ImageOps.exif_transpose(img)
    if fmt == "png":
        if img.mode not in ("RGBA","LA","P"):
            img = img.convert("RGBA")
    else:
        if img.mode in ("RGBA","LA","P"):
            fondo = Image.new("RGB", img.size, (255,255,255))
            if img.mode == "P": img = img.convert("RGBA")
            mask = img.split()[-1] if img.mode == "RGBA" else None
            fondo.paste(img, mask=mask)
            img = fondo
        elif img.mode != "RGB":
            img = img.convert("RGB")
    return img

def procesar_lote(archivos, carpeta_salida, fmt, calidad, ancho_max, recursivo, entrada_base, callback_prog, callback_log, callback_fin):
    ext_map = {"webp":".webp","jpeg":".jpg","png":".png"}
    ext = ext_map[fmt]
    params_base = {
        "webp": {"method":6,"lossless":False},
        "jpeg": {"progressive":True,"optimize":True},
        "png":  {"optimize":True},
    }

    total_antes = total_despues = ok = err = 0

    for i, archivo in enumerate(archivos, 1):
        try:
            with Image.open(archivo) as img:
                t_antes = archivo.stat().st_size
                dims_antes = img.size

                img = preparar_imagen(img, fmt)
                if ancho_max and img.width > ancho_max:
                    ratio = ancho_max / img.width
                    img = img.resize((ancho_max, int(img.height * ratio)), Image.LANCZOS)

                if recursivo:
                    rel = archivo.relative_to(entrada_base).parent
                    dest_dir = carpeta_salida / rel
                    dest_dir.mkdir(parents=True, exist_ok=True)
                else:
                    dest_dir = carpeta_salida

                dest = dest_dir / (archivo.stem + ext)
                params = params_base[fmt].copy()
                params["quality"] = calidad
                img.save(dest, **params)

                t_despues = dest.stat().st_size
                ahorro = (1 - t_despues / t_antes) * 100 if t_antes else 0
                total_antes += t_antes
                total_despues += t_despues
                ok += 1
                callback_log(
                    f"✅  {archivo.name}  "
                    f"{dims_antes[0]}×{dims_antes[1]} → {img.size[0]}×{img.size[1]}  |  "
                    f"{formatear_bytes(t_antes)} → {formatear_bytes(t_despues)}  ({ahorro:+.1f}%)",
                    "ok"
                )
        except Exception as e:
            err += 1
            callback_log(f"❌  {archivo.name}  —  {e}", "err")

        callback_prog(i, len(archivos))

    ahorro_total = (1 - total_despues / total_antes) * 100 if total_antes else 0
    callback_fin(ok, err, total_antes, total_despues, ahorro_total)


# ── Interfaz gráfica ─────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Optimizador de Imágenes para Web")
        self.configure(bg=COLORES["bg"])
        self.resizable(True, True)
        self.minsize(680, 700)

        # Variables
        self.var_entrada   = tk.StringVar()
        self.var_salida    = tk.StringVar()
        self.var_formato   = tk.StringVar(value="webp")
        self.var_calidad   = tk.IntVar(value=82)
        self.var_tamanio   = tk.StringVar(value="Desktop    – 1280px")
        self.var_recursivo = tk.BooleanVar(value=False)
        self.procesando    = False

        self._build_ui()
        self.center_window()

    def center_window(self):
        self.update_idletasks()
        w, h = 700, 760
        x = (self.winfo_screenwidth()  - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

    # ── Builder ──────────────────────────────────────────────
    def _build_ui(self):
        # Título
        hdr = tk.Frame(self, bg=COLORES["bg"], pady=18)
        hdr.pack(fill="x")
        tk.Label(hdr, text="🖼  Optimizador de Imágenes",
                 font=("Segoe UI",18,"bold"), fg=COLORES["accent"],
                 bg=COLORES["bg"]).pack()
        tk.Label(hdr, text="Convierte y optimiza imágenes para tu página web",
                 font=("Segoe UI",10), fg=COLORES["subtext"],
                 bg=COLORES["bg"]).pack()

        # Contenedor central
        body = tk.Frame(self, bg=COLORES["bg"], padx=24)
        body.pack(fill="both", expand=True)

        # ── Carpetas ─────────────────────────────────────────
        self._seccion(body, "📁  CARPETAS")

        self._fila_carpeta(body, "Carpeta de entrada",
                           self.var_entrada, self._elegir_entrada,
                           "Donde están tus imágenes originales")
        self._sep(body)
        self._fila_carpeta(body, "Carpeta de salida",
                           self.var_salida, self._elegir_salida,
                           "Donde se guardarán las imágenes optimizadas")

        # ── Formato ──────────────────────────────────────────
        self._seccion(body, "⚙️  CONFIGURACIÓN")

        fmt_frame = tk.Frame(body, bg=COLORES["panel"],
                             highlightbackground=COLORES["border"],
                             highlightthickness=1)
        fmt_frame.pack(fill="x", pady=(0,8))

        tk.Label(fmt_frame, text="Formato de salida",
                 font=("Segoe UI",9,"bold"), fg=COLORES["subtext"],
                 bg=COLORES["panel"], padx=14, pady=8).pack(anchor="w")

        btn_row = tk.Frame(fmt_frame, bg=COLORES["panel"], padx=14, pady=6)
        btn_row.pack(fill="x")

        fmts = [
            ("WebP  ·  Recomendado", "webp",  "Menor tamaño, soporte moderno"),
            ("JPEG  ·  Universal",   "jpeg",  "Compatible con todo"),
            ("PNG   ·  Transparencia","png",  "Para logos e íconos"),
        ]
        self._fmt_btns = {}
        for label, val, tip in fmts:
            col = tk.Frame(btn_row, bg=COLORES["panel"])
            col.pack(side="left", expand=True, fill="x", padx=4)
            btn = tk.Button(col, text=label,
                            font=("Segoe UI",9,"bold"),
                            relief="flat", cursor="hand2",
                            command=lambda v=val: self._set_formato(v))
            btn.pack(fill="x", ipady=8)
            tk.Label(col, text=tip, font=("Segoe UI",8),
                     fg=COLORES["subtext"], bg=COLORES["panel"]).pack()
            self._fmt_btns[val] = btn
        self._set_formato("webp")

        # ── Calidad ──────────────────────────────────────────
        cal_frame = tk.Frame(body, bg=COLORES["panel"],
                             highlightbackground=COLORES["border"],
                             highlightthickness=1)
        cal_frame.pack(fill="x", pady=(0,8))

        hrow = tk.Frame(cal_frame, bg=COLORES["panel"], padx=14)
        hrow.pack(fill="x", pady=(10,0))
        tk.Label(hrow, text="Calidad", font=("Segoe UI",9,"bold"),
                 fg=COLORES["subtext"], bg=COLORES["panel"]).pack(side="left")
        self.lbl_calidad = tk.Label(hrow, text="82",
                                    font=("Segoe UI",11,"bold"),
                                    fg=COLORES["accent"], bg=COLORES["panel"])
        self.lbl_calidad.pack(side="right")

        sld = ttk.Scale(cal_frame, from_=30, to=100,
                        variable=self.var_calidad, orient="horizontal",
                        command=self._actualizar_calidad)
        sld.pack(fill="x", padx=14, pady=(4,4))

        hints = tk.Frame(cal_frame, bg=COLORES["panel"], padx=14)
        hints.pack(fill="x", pady=(0,10))
        tk.Label(hints, text="30 · Mínimo", font=("Segoe UI",8),
                 fg=COLORES["subtext"], bg=COLORES["panel"]).pack(side="left")
        tk.Label(hints, text="82 · Recomendado", font=("Segoe UI",8),
                 fg=COLORES["subtext"], bg=COLORES["panel"]).pack(side="left", expand=True)
        tk.Label(hints, text="100 · Máximo", font=("Segoe UI",8),
                 fg=COLORES["subtext"], bg=COLORES["panel"]).pack(side="right")

        # ── Tamaño ───────────────────────────────────────────
        tam_frame = tk.Frame(body, bg=COLORES["panel"],
                             highlightbackground=COLORES["border"],
                             highlightthickness=1)
        tam_frame.pack(fill="x", pady=(0,8))

        tk.Label(tam_frame, text="Tamaño máximo",
                 font=("Segoe UI",9,"bold"), fg=COLORES["subtext"],
                 bg=COLORES["panel"], padx=14, pady=8).pack(anchor="w", pady=(10,4))

        combo = ttk.Combobox(tam_frame, textvariable=self.var_tamanio,
                             values=list(TAMANIOS.keys()),
                             state="readonly", font=("Segoe UI",10))
        combo.pack(fill="x", padx=14, pady=(0,10))

        # ── Opciones extra ───────────────────────────────────
        opts = tk.Frame(body, bg=COLORES["panel"],
                        highlightbackground=COLORES["border"],
                        highlightthickness=1)
        opts.pack(fill="x", pady=(0,14))

        chk = tk.Checkbutton(opts, text="  Incluir subcarpetas (recursivo)",
                              variable=self.var_recursivo,
                              font=("Segoe UI",10), fg=COLORES["text"],
                              bg=COLORES["panel"], activebackground=COLORES["panel"],
                              selectcolor=COLORES["card"],
                              activeforeground=COLORES["text"])
        chk.pack(anchor="w", padx=14, pady=10)

        # ── Botón principal ──────────────────────────────────
        self.btn_procesar = tk.Button(
            body, text="▶   OPTIMIZAR IMÁGENES",
            font=("Segoe UI",12,"bold"),
            bg=COLORES["accent"], fg="white",
            activebackground="#c73652", activeforeground="white",
            relief="flat", cursor="hand2", pady=14,
            command=self._iniciar
        )
        self.btn_procesar.pack(fill="x", pady=(0,14))

        # ── Progreso ─────────────────────────────────────────
        prog_frame = tk.Frame(body, bg=COLORES["bg"])
        prog_frame.pack(fill="x", pady=(0,6))
        self.lbl_prog = tk.Label(prog_frame, text="",
                                  font=("Segoe UI",9), fg=COLORES["subtext"],
                                  bg=COLORES["bg"])
        self.lbl_prog.pack(side="left")
        self.lbl_pct = tk.Label(prog_frame, text="",
                                 font=("Segoe UI",9,"bold"), fg=COLORES["accent"],
                                 bg=COLORES["bg"])
        self.lbl_pct.pack(side="right")

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Web.Horizontal.TProgressbar",
                         troughcolor=COLORES["panel"],
                         background=COLORES["accent"],
                         thickness=8)
        self.barra = ttk.Progressbar(body, style="Web.Horizontal.TProgressbar",
                                      mode="determinate")
        self.barra.pack(fill="x", pady=(0,10))

        # ── Log ──────────────────────────────────────────────
        log_frame = tk.Frame(body, bg=COLORES["panel"],
                              highlightbackground=COLORES["border"],
                              highlightthickness=1)
        log_frame.pack(fill="both", expand=True, pady=(0,16))

        self.log = tk.Text(log_frame, height=8,
                           bg=COLORES["panel"], fg=COLORES["text"],
                           font=("Consolas",9), relief="flat",
                           state="disabled", padx=10, pady=8,
                           wrap="none")
        self.log.pack(side="left", fill="both", expand=True)

        sb = ttk.Scrollbar(log_frame, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log["yscrollcommand"] = sb.set

        self.log.tag_config("ok",  foreground="#6fcf97")
        self.log.tag_config("err", foreground=COLORES["warning"])
        self.log.tag_config("fin", foreground=COLORES["accent"],
                             font=("Consolas",9,"bold"))

    # ── Helpers UI ───────────────────────────────────────────
    def _seccion(self, parent, titulo):
        f = tk.Frame(parent, bg=COLORES["bg"], pady=4)
        f.pack(fill="x")
        tk.Label(f, text=titulo, font=("Segoe UI",9,"bold"),
                 fg=COLORES["accent2"], bg=COLORES["bg"]).pack(anchor="w")

    def _sep(self, parent):
        tk.Frame(parent, bg=COLORES["border"], height=1).pack(fill="x")

    def _fila_carpeta(self, parent, etiqueta, var, cmd, hint):
        frame = tk.Frame(parent, bg=COLORES["panel"],
                         highlightbackground=COLORES["border"],
                         highlightthickness=1)
        frame.pack(fill="x", pady=(0,2))

        top = tk.Frame(frame, bg=COLORES["panel"], padx=14, pady=6)
        top.pack(fill="x")
        tk.Label(top, text=etiqueta, font=("Segoe UI",9,"bold"),
                 fg=COLORES["subtext"], bg=COLORES["panel"]).pack(side="left")
        tk.Label(top, text=hint, font=("Segoe UI",8),
                 fg=COLORES["border"], bg=COLORES["panel"]).pack(side="right")

        row = tk.Frame(frame, bg=COLORES["panel"], padx=14, pady=6)
        row.pack(fill="x")
        entry = tk.Entry(row, textvariable=var,
                         font=("Segoe UI",10),
                         bg=COLORES["card"], fg=COLORES["text"],
                         insertbackground=COLORES["text"],
                         relief="flat", bd=6)
        entry.pack(side="left", fill="x", expand=True)
        tk.Button(row, text="Elegir…",
                  font=("Segoe UI",9,"bold"),
                  bg=COLORES["accent2"], fg="white",
                  activebackground="#6a45a8",
                  relief="flat", cursor="hand2",
                  padx=12, pady=6,
                  command=cmd).pack(side="right", padx=(8,0))

    def _set_formato(self, val):
        self.var_formato.set(val)
        for k, btn in self._fmt_btns.items():
            if k == val:
                btn.config(bg=COLORES["accent"], fg="white")
            else:
                btn.config(bg=COLORES["card"], fg=COLORES["subtext"])

    def _actualizar_calidad(self, _=None):
        self.lbl_calidad.config(text=str(self.var_calidad.get()))

    # ── Acciones ─────────────────────────────────────────────
    def _elegir_entrada(self):
        d = filedialog.askdirectory(title="Seleccionar carpeta de imágenes originales")
        if d:
            self.var_entrada.set(d)
            if not self.var_salida.get():
                self.var_salida.set(str(Path(d).parent / (Path(d).name + "_web")))

    def _elegir_salida(self):
        d = filedialog.askdirectory(title="Seleccionar carpeta de salida")
        if d: self.var_salida.set(d)

    def _log(self, msg, tag=""):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n", tag)
        self.log.see("end")
        self.log.config(state="disabled")

    def _prog(self, actual, total):
        pct = int(actual / total * 100)
        self.barra["value"] = pct
        self.lbl_prog.config(text=f"Procesando {actual} de {total} imágenes…")
        self.lbl_pct.config(text=f"{pct}%")
        self.update_idletasks()

    def _fin(self, ok, err, antes, despues, ahorro):
        self.procesando = False
        self.btn_procesar.config(state="normal", text="▶   OPTIMIZAR IMÁGENES",
                                  bg=COLORES["accent"])
        self.lbl_prog.config(text=f"¡Listo! {ok} imágenes optimizadas.")
        self._log(
            f"\n{'─'*62}\n"
            f"  ✅ {ok} optimizadas   ❌ {err} errores\n"
            f"  Antes: {formatear_bytes(antes)}  →  "
            f"Después: {formatear_bytes(despues)}  "
            f"({ahorro:.1f}% de ahorro)\n"
            f"{'─'*62}",
            "fin"
        )
        if ok:
            salida = Path(self.var_salida.get())
            if messagebox.askyesno("¡Listo!", 
                f"Se optimizaron {ok} imágenes.\n\n"
                f"Tamaño original:   {formatear_bytes(antes)}\n"
                f"Tamaño optimizado: {formatear_bytes(despues)}\n"
                f"Ahorro: {ahorro:.1f}%\n\n"
                f"¿Abrir la carpeta de salida?"):
                import subprocess, platform
                if platform.system() == "Windows":
                    subprocess.run(["explorer", str(salida)])
                elif platform.system() == "Darwin":
                    subprocess.run(["open", str(salida)])
                else:
                    subprocess.run(["xdg-open", str(salida)])

    def _iniciar(self):
        if self.procesando: return

        entrada = self.var_entrada.get().strip()
        salida  = self.var_salida.get().strip()

        if not entrada:
            messagebox.showwarning("Falta carpeta", "Elige la carpeta de imágenes originales.")
            return
        if not salida:
            messagebox.showwarning("Falta carpeta", "Elige la carpeta de salida.")
            return
        if not Path(entrada).exists():
            messagebox.showerror("Error", f"La carpeta de entrada no existe:\n{entrada}")
            return

        patron = "**/*" if self.var_recursivo.get() else "*"
        carpeta_entrada = Path(entrada)
        archivos = [f for f in carpeta_entrada.glob(patron)
                    if f.is_file() and f.suffix.lower() in FORMATOS_ENTRADA]

        if not archivos:
            messagebox.showinfo("Sin imágenes",
                "No se encontraron imágenes en la carpeta seleccionada.\n"
                f"Formatos soportados: {', '.join(sorted(FORMATOS_ENTRADA))}")
            return

        carpeta_salida = Path(salida)
        carpeta_salida.mkdir(parents=True, exist_ok=True)

        ancho_max = TAMANIOS[self.var_tamanio.get()]
        fmt       = self.var_formato.get()
        calidad   = self.var_calidad.get()
        recursivo = self.var_recursivo.get()

        # Limpiar log y barra
        self.log.config(state="normal"); self.log.delete("1.0","end"); self.log.config(state="disabled")
        self.barra["value"] = 0
        self.lbl_prog.config(text=f"Iniciando… {len(archivos)} imágenes encontradas")
        self.lbl_pct.config(text="0%")

        self.procesando = True
        self.btn_procesar.config(state="disabled", text="⏳  Procesando…",
                                  bg=COLORES["accent2"])

        threading.Thread(
            target=procesar_lote,
            args=(archivos, carpeta_salida, fmt, calidad, ancho_max,
                  recursivo, carpeta_entrada,
                  self._prog, self._log, self._fin),
            daemon=True
        ).start()


if __name__ == "__main__":
    app = App()
    app.mainloop()
