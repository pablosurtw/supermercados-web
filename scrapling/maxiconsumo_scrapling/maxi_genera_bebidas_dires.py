PDF_PATH     = r"d:/python/supermercados/yaguar/catalogo_yaguar.pdf"

pytesseract.pytesseract.tesseract_cmd = r"C:/Program Files/Tesseract-OCR/tesseract.exe"

POPPLER_PATH = r"C:/poppler-xx.xx.x/Library/bin"  # ← cambiá xx por tu versión
```

---

**PASO 5 — Copiar el PDF**

Copiás el archivo `catalogo_yaguar.pdf` a la carpeta:
```
d:\python\supermercados\yaguar\
```
Si la carpeta no existe, la creás.

---

**PASO 6 — Correr el script**

En CMD escribís:
```
python d:\python\supermercados\yaguar\yaguar_pdf_OCR.py
```

Va a mostrar el progreso página por página:
```
OCR página 01/19... → Destacados      4 productos
OCR página 02/19... → Compra por Bulto  6 productos
OCR página 03/19... → Bodega / Vinos   8 productos
...
```

Al final genera dos archivos en `d:\python\supermercados\yaguar\`:
```
yaguar_catalogo_2026-03-18_10-30.csv
yaguar_catalogo_2026-03-18_10-30.xlsx