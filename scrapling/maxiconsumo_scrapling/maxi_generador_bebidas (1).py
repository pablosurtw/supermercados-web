# ══════════════════════════════════════════════════════════
#  GENERADOR - MAXICONSUMO  (bebidas, frescos, mascotas...)
#  Ejecutar una sola vez → genera todos los scripts + maestro
# ══════════════════════════════════════════════════════════

import os

# ──────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────
OUTPUT_DIR   = r"D:/python/scrapling/maxiconsumo_scrapling"
IMAGENES_DIR = r"d:/python/scrapling/maxiconsumo/imagenes_productos_maxiconsumo"
EXCEL_DIR    = r"d:/python/supermercados/maxiconsumo/maxiconsumo2026"

# ──────────────────────────────────────────────
# CATEGORÍAS  (archivo, nombre legible, url)
# ──────────────────────────────────────────────
CATEGORIAS = [
    ("maxi_aguas",           "Aguas Minerales",       "https://maxiconsumo.com/sucursal_moreno/bebidas/aguas/aguas-minerales.html"),
    ("maxi_fernet",          "Fernet",                "https://maxiconsumo.com/sucursal_moreno/bebidas/aperitivos/fernet.html"),
    ("maxi_gaseosas",        "Gaseosas",              "https://maxiconsumo.com/sucursal_moreno/bebidas/gaseosas.html"),
    ("maxi_isotonicas",      "Bebidas Isotónicas",    "https://maxiconsumo.com/sucursal_moreno/bebidas/bebidas-isotonicas.html"),
    ("maxi_cervezas",        "Cervezas",              "https://maxiconsumo.com/sucursal_moreno/bebidas/cervezas.html"),
    ("maxi_jugos",           "Jugos",                 "https://maxiconsumo.com/sucursal_moreno/bebidas/jugos.html"),
    ("maxi_fiambres",        "Fiambres",              "https://maxiconsumo.com/sucursal_moreno/frescos/fiambres.html"),
    ("maxi_lacteos",         "Lácteos",               "https://maxiconsumo.com/sucursal_moreno/frescos/lacteos.html"),
    ("maxi_quesos",          "Quesos",                "https://maxiconsumo.com/sucursal_moreno/frescos/quesos.html"),
    ("maxi_hamburguesas",    "Hamburguesas de Carne", "https://maxiconsumo.com/sucursal_moreno/congelados/hamburguesas-de-carne.html"),
    ("maxi_alim_gatos",      "Alimentos para Gatos",  "https://maxiconsumo.com/sucursal_moreno/mascotas/alimentos-para-gatos.html"),
    ("maxi_alim_perros",     "Alimentos para Perros", "https://maxiconsumo.com/sucursal_moreno/mascotas/alimentos-para-perros.html"),
    ("maxi_bebes",           "Bebés",                 "https://maxiconsumo.com/sucursal_moreno/perfumeria/bebes.html"),
    ("maxi_carnes",          "Carnes",                "https://maxiconsumo.com/sucursal_moreno/frescos/carnes.html"),
]

# ──────────────────────────────────────────────
# TEMPLATE
# ──────────────────────────────────────────────
TEMPLATE = '''# ══════════════════════════════════════════════════════
#  SCRAPLING - MAXICONSUMO  |  {nombre}
#  Generado automáticamente
# ══════════════════════════════════════════════════════

from scrapling.fetchers import DynamicFetcher
from playwright.sync_api import Page
import pandas as pd
import os, re, datetime, requests
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as ExcelImage

MAX_PRODUCTOS = 10
URL           = "{url}"
IMAGENES_DIR  = r"{imagenes_dir}"
OUTPUT_DIR    = r"{excel_dir}"
NUM_SCROLLS   = 10

def extraer_valor_numerico(precio_str):
    try:
        limpio = re.sub(r\'[^\\d,.]\', \'\', precio_str)
        limpio = limpio.replace(\'.\', \'\').replace(\',\', \'.\')
        return float(limpio)
    except:
        return float(\'inf\')

def descargar_imagen(url_img, ruta):
    try:
        resp = requests.get(url_img, timeout=10)
        if resp.status_code == 200:
            with open(ruta, \'wb\') as f:
                f.write(resp.content)
            return True
    except:
        pass
    return False

def get_texto(elemento, selector):
    try:
        nodos = elemento.css(f\'{{selector}} ::text\')
        if nodos:
            return nodos.get(\'\').strip()
        nodos = elemento.css(selector)
        if nodos:
            return nodos[0].text.strip()
    except:
        pass
    return ""

def accion_pagina(page: Page) -> Page:
    for i in range(NUM_SCROLLS):
        page.evaluate("window.scrollBy(0, document.body.scrollHeight / 10)")
        page.wait_for_timeout(2500)
    page.wait_for_timeout(3000)
    return page

print("🕷️  MAXICONSUMO - {nombre}")
print(f"   URL: {{URL}}\\n")

page = DynamicFetcher.fetch(URL, headless=True, network_idle=True, page_action=accion_pagina)
print(f"   Status: {{page.status}}  ✓\\n")

productos = page.css(\'li.product-item\')
if not productos:
    productos = page.css(\'[class*="product-item"]\')

print(f"Productos encontrados: {{len(productos)}}\\n")

if not productos:
    with open(\'debug_{archivo}.html\', \'w\', encoding=\'utf-8\') as f:
        f.write(page.html)
    print("❌ Sin productos. HTML guardado para debug.")
    exit()

os.makedirs(IMAGENES_DIR, exist_ok=True)
datos_crudos = []

for idx, producto in enumerate(productos):
    titulo = (
        get_texto(producto, \'a.product-item-link\') or
        get_texto(producto, \'[class*="product-item-link"]\') or
        get_texto(producto, \'[class*="product-name"]\') or
        f"Producto_{{idx}}"
    )

    precio_texto = ""
    nodo = producto.css(\'span.price\')
    if nodo:
        texto = "".join(nodo[0].css(\'::text\').getall()).strip()
        texto = re.sub(r\'\\s+\', \'\', texto)
        if re.search(r\'\\d\', texto):
            precio_texto = texto

    if not precio_texto:
        texto_limpio = re.sub(r\'\\s+\', \'\', producto.text or "")
        match = re.search(r\'\\$[\\d.,]+\', texto_limpio)
        if match:
            precio_texto = match.group()

    if precio_texto:
        encontrados = re.findall(r\'\\$[\\d\\.,]+\', precio_texto)
        precio = encontrados[0].strip() if encontrados else "No disponible"
    else:
        precio = "No disponible"

    imagen_path = "No disponible"
    imagen_url  = (
        producto.css(\'img.product-image-photo::attr(src)\').get(\'\') or
        producto.css(\'img::attr(data-src)\').get(\'\') or
        producto.css(\'img::attr(src)\').get(\'\') or ""
    )

    if imagen_url and imagen_url.startswith(\'http\') and \'data:image\' not in imagen_url:
        nombre_limpio = re.sub(r\'[^\\w\\s-]\', \'\', titulo)[:40]
        ruta_img = os.path.join(IMAGENES_DIR, f"{{nombre_limpio}}_{{idx}}.jpg")
        if descargar_imagen(imagen_url, ruta_img):
            imagen_path = ruta_img

    estado_img = "✓ Img OK" if imagen_path != "No disponible" else "⚠ Sin img"
    print(f"  {{titulo[:38]}} | {{precio}} | {{estado_img}}")

    datos_crudos.append({{
        \'Producto\': titulo, \'Precio\': precio,
        \'Imagen\': imagen_path, \'_valor\': extraer_valor_numerico(precio)
    }})

datos_top = sorted(datos_crudos, key=lambda x: x[\'_valor\'])[:MAX_PRODUCTOS]
for d in datos_top:
    del d[\'_valor\']

print(f"\\n{{\'=\'*55}}")
print(f"TOP {{MAX_PRODUCTOS}} - {nombre} (menor → mayor precio)")
print(f"{{\'=\'*55}}")
for i, d in enumerate(datos_top, 1):
    print(f"  {{i:02d}}. {{d[\'Producto\'][:45]:<45}} | {{d[\'Precio\']}}")

os.makedirs(OUTPUT_DIR, exist_ok=True)
df    = pd.DataFrame(datos_top)
fecha = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
csv_path   = os.path.join(OUTPUT_DIR, f"{archivo}_{{fecha}}.csv")
excel_path = os.path.join(OUTPUT_DIR, f"{archivo}_{{fecha}}.xlsx")

df.to_csv(csv_path, index=False, sep=\';\', encoding=\'utf-8-sig\')
df.to_excel(excel_path, index=False, engine=\'openpyxl\')

try:
    wb = load_workbook(excel_path)
    ws = wb.active
    ws.column_dimensions[\'A\'].width = 50
    ws.column_dimensions[\'B\'].width = 20
    ws.column_dimensions[\'C\'].width = 15
    imgs_ok = 0
    for fila, row_data in enumerate(datos_top, start=2):
        ws.row_dimensions[fila].height = 55
        img_path = row_data[\'Imagen\']
        if img_path != "No disponible" and os.path.exists(img_path):
            try:
                img = ExcelImage(img_path)
                img.width = img.height = 55
                ws.add_image(img, f"C{{fila}}")
                imgs_ok += 1
            except:
                pass
    wb.save(excel_path)
    print(f"\\n✓ Excel: {{excel_path}}  (imágenes: {{imgs_ok}}/{{len(datos_top)}})")
except Exception as e:
    print(f"⚠ Error Excel: {{e}}")

print(f"✓ CSV:   {{csv_path}}")
print(f"\\n¡Completado! - {nombre}\\n")
'''

# ──────────────────────────────────────────────
# GENERAR SCRIPTS
# ──────────────────────────────────────────────
os.makedirs(OUTPUT_DIR, exist_ok=True)
scripts_generados = []

for archivo, nombre, url in CATEGORIAS:
    contenido = TEMPLATE.format(
        nombre       = nombre,
        archivo      = archivo,
        url          = url,
        imagenes_dir = IMAGENES_DIR,
        excel_dir    = EXCEL_DIR,
    )
    ruta = os.path.join(OUTPUT_DIR, f"{archivo}.py")
    with open(ruta, 'w', encoding='utf-8') as f:
        f.write(contenido)
    scripts_generados.append(f"{archivo}.py")
    print(f"  ✓ {archivo}.py  →  {nombre}")

# ──────────────────────────────────────────────
# GENERAR EJECUTOR MAESTRO
# ──────────────────────────────────────────────
lista_scripts = "\n".join([f'    "{s}",' for s in scripts_generados])

ejecutor = f'''# ══════════════════════════════════════════════════════════
#  EJECUTOR MAESTRO - MAXICONSUMO bebidas/frescos/mascotas
#  Generado automáticamente
# ══════════════════════════════════════════════════════════

import subprocess, time, datetime, random, sys, os

CARPETA_SCRIPTS = r"{OUTPUT_DIR}"
PAUSA_MIN = 40
PAUSA_MAX = 80

SCRIPTS = [
{lista_scripts}
]

def log(msg):
    hora = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{{hora}}] {{msg}}")

def cuenta_regresiva(segundos):
    for r in range(segundos, 0, -1):
        sys.stdout.write(f"\\r  ⏳ Próximo en {{r:3d}}s...  ")
        sys.stdout.flush()
        time.sleep(1)
    print()

inicio_total = datetime.datetime.now()
resultados   = []

log("=" * 60)
log(f"INICIO - MaxiConsumo bebidas/frescos/mascotas")
log(f"Scripts: {{len(SCRIPTS)}} | Pausa: {{PAUSA_MIN}}-{{PAUSA_MAX}}s")
log("=" * 60)

for idx, script in enumerate(SCRIPTS, 1):
    ruta = os.path.join(CARPETA_SCRIPTS, script)
    log(f"\\n[{{idx}}/{{len(SCRIPTS)}}] ▶ {{script}}")
    if not os.path.exists(ruta):
        log("  ❌ Archivo no encontrado")
        resultados.append((script, "❌ No encontrado", 0))
        continue
    inicio = time.time()
    try:
        res = subprocess.run(
            [sys.executable, ruta],
            capture_output=False, text=True,
            cwd=CARPETA_SCRIPTS
        )
        dur    = round(time.time() - inicio)
        estado = "✓ OK" if res.returncode == 0 else f"⚠ Error {{res.returncode}}"
        log(f"  {{estado}} en {{dur}}s")
        resultados.append((script, estado, dur))
    except Exception as e:
        dur = round(time.time() - inicio)
        log(f"  ❌ {{e}}")
        resultados.append((script, f"❌ {{e}}", dur))
    if idx < len(SCRIPTS):
        pausa = random.randint(PAUSA_MIN, PAUSA_MAX)
        log(f"  💤 Pausa {{pausa}}s antes del siguiente...")
        cuenta_regresiva(pausa)

dur_total = datetime.datetime.now() - inicio_total
ok = sum(1 for _, e, _ in resultados if e.startswith("✓"))

log("=" * 60)
log("RESUMEN FINAL")
log("=" * 60)
for script, estado, dur in resultados:
    log(f"  {{estado:<20}} {{script:<40}} ({{dur}}s)")
log("-" * 60)
log(f"  Exitosos : {{ok}}/{{len(SCRIPTS)}}")
log(f"  Duración : {{int(dur_total.total_seconds()//60)}}m {{int(dur_total.total_seconds()%60)}}s")
log("=" * 60)
'''

ruta_ejecutor = os.path.join(OUTPUT_DIR, "_ejecutor_maestro_maxi_bebidas.py")
with open(ruta_ejecutor, 'w', encoding='utf-8') as f:
    f.write(ejecutor)

# ──────────────────────────────────────────────
# RESUMEN
# ──────────────────────────────────────────────
print(f"\n{'='*60}")
print(f"¡Generación completada!")
print(f"{'='*60}")
print(f"  Scripts generados : {len(scripts_generados)}")
print(f"  Carpeta           : {OUTPUT_DIR}")
print(f"  Ejecutor maestro  : _ejecutor_maestro_maxi_bebidas.py")
print(f"\n  Archivos generados:")
for s in scripts_generados:
    print(f"    - {s}")
print(f"\n  Para correr todo de una:")
print(f"  python \"{OUTPUT_DIR}\\_ejecutor_maestro_maxi_bebidas.py\"")
