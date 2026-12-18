# ══════════════════════════════════════════════════════
#  SCRAPLING - MAXICONSUMO  |  Mermeladas y Jaleas en Frasco
#  Generado automáticamente
# ══════════════════════════════════════════════════════

from scrapling.fetchers import DynamicFetcher
from playwright.sync_api import Page
import pandas as pd
import os, re, datetime, requests
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as ExcelImage

MAX_PRODUCTOS = 10
URL           = "https://maxiconsumo.com/sucursal_moreno/almacen/dulces-y-mermeladas/mermeladas-y-jaleas-en-frasco.html"
IMAGENES_DIR  = r"D:/python/scrapling/imagenes_productos_maxiconsumo"
OUTPUT_DIR    = r"d:/python/supermercados/maxiconsumo/maxiconsumo2026"
NUM_SCROLLS   = 10

def extraer_valor_numerico(precio_str):
    try:
        limpio = re.sub(r'[^\d,.]', '', precio_str)
        limpio = limpio.replace('.', '').replace(',', '.')
        return float(limpio)
    except:
        return float('inf')

def descargar_imagen(url_img, ruta):
    try:
        resp = requests.get(url_img, timeout=10)
        if resp.status_code == 200:
            with open(ruta, 'wb') as f:
                f.write(resp.content)
            return True
    except:
        pass
    return False

def get_texto(elemento, selector):
    try:
        nodos = elemento.css(f'{selector} ::text')
        if nodos:
            return nodos.get('').strip()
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

print("🕷️  MAXICONSUMO - Mermeladas y Jaleas en Frasco")
print(f"   URL: {URL}\n")

page = DynamicFetcher.fetch(URL, headless=True, network_idle=True, page_action=accion_pagina)
print(f"   Status: {page.status}  ✓\n")

productos = page.css('li.product-item')
if not productos:
    productos = page.css('[class*="product-item"]')

print(f"Productos encontrados: {len(productos)}\n")

if not productos:
    with open('debug_maxi_maxi_mermeladas_frasco.html', 'w', encoding='utf-8') as f:
        f.write(page.html)
    print("❌ Sin productos. HTML guardado para debug.")
    exit()

os.makedirs(IMAGENES_DIR, exist_ok=True)
datos_crudos = []

for idx, producto in enumerate(productos):
    titulo = (
        get_texto(producto, 'a.product-item-link') or
        get_texto(producto, '[class*="product-item-link"]') or
        get_texto(producto, '[class*="product-name"]') or
        f"Producto_{idx}"
    )

    precio_texto = ""
    nodo = producto.css('span.price')
    if nodo:
        texto = "".join(nodo[0].css('::text').getall()).strip()
        texto = re.sub(r'\s+', '', texto)
        if re.search(r'\d', texto):
            precio_texto = texto

    if not precio_texto:
        texto_limpio = re.sub(r'\s+', '', producto.text or "")
        match = re.search(r'\$[\d.,]+', texto_limpio)
        if match:
            precio_texto = match.group()

    if precio_texto:
        encontrados = re.findall(r'\$[\d\.,]+', precio_texto)
        precio = encontrados[0].strip() if encontrados else "No disponible"
    else:
        precio = "No disponible"

    imagen_path = "No disponible"
    imagen_url  = (
        producto.css('img.product-image-photo::attr(src)').get('') or
        producto.css('img::attr(data-src)').get('') or
        producto.css('img::attr(src)').get('') or ""
    )

    if imagen_url and imagen_url.startswith('http') and 'data:image' not in imagen_url:
        nombre_limpio = re.sub(r'[^\w\s-]', '', titulo)[:40]
        ruta_img = os.path.join(IMAGENES_DIR, f"{nombre_limpio}_{idx}.jpg")
        if descargar_imagen(imagen_url, ruta_img):
            imagen_path = ruta_img

    print(f"  {titulo[:38]} | {precio}")
    datos_crudos.append({'Producto': titulo, 'Precio': precio,
        'Imagen': imagen_path, '_valor': extraer_valor_numerico(precio)})

datos_top = sorted(datos_crudos, key=lambda x: x['_valor'])[:MAX_PRODUCTOS]
for d in datos_top:
    del d['_valor']

# ──────────────────────────────────────────────
# PASO 3: Descargar imágenes SOLO del top 10
# ──────────────────────────────────────────────
print(f"\nDescargando imágenes del TOP {MAX_PRODUCTOS}...")
os.makedirs(IMAGENES_DIR, exist_ok=True)
imagenes_ok = 0
imagenes_no = 0

for d in datos_top:
    imagen_url  = d.pop('imagen_url')
    imagen_path = "No disponible"

    if imagen_url and imagen_url.startswith('http') and 'data:image' not in imagen_url:
        nombre_limpio = re.sub(r'[^\w\s-]', '', d['Producto'])[:40]
        ruta_img      = os.path.join(IMAGENES_DIR, f"{nombre_limpio}.jpg")
        if descargar_imagen(imagen_url, ruta_img):
            imagen_path = ruta_img
            imagenes_ok += 1
            print(f"  ✓ {d['Producto'][:45]}")
        else:
            imagenes_no += 1
            print(f"  ✗ {d['Producto'][:45]}")
    else:
        imagenes_no += 1
        print(f"  ⚠ Sin URL: {d['Producto'][:45]}")

    d['Imagen'] = imagen_path

print(f"\n  Imágenes descargadas : {imagenes_ok}/{MAX_PRODUCTOS}")
print(f"  Imágenes fallidas    : {imagenes_no}/{MAX_PRODUCTOS}")

# ──────────────────────────────────────────────
# PASO 3: Descargar imágenes SOLO del top 10
# ──────────────────────────────────────────────
print(f"\nDescargando imágenes del TOP {MAX_PRODUCTOS}...")
os.makedirs(IMAGENES_DIR, exist_ok=True)
imagenes_ok = 0
imagenes_no = 0

for d in datos_top:
    imagen_url  = d.pop('imagen_url')
    imagen_path = "No disponible"

    if imagen_url and imagen_url.startswith('http') and 'data:image' not in imagen_url:
        nombre_limpio = re.sub(r'[^\w\s-]', '', d['Producto'])[:40]
        ruta_img      = os.path.join(IMAGENES_DIR, f"{nombre_limpio}.jpg")
        if descargar_imagen(imagen_url, ruta_img):
            imagen_path = ruta_img
            imagenes_ok += 1
            print(f"  ✓ {d['Producto'][:45]}")
        else:
            imagenes_no += 1
            print(f"  ✗ {d['Producto'][:45]}")
    else:
        imagenes_no += 1
        print(f"  ⚠ Sin URL: {d['Producto'][:45]}")

    d['Imagen'] = imagen_path

print(f"\n  Imágenes descargadas : {imagenes_ok}/{MAX_PRODUCTOS}")
print(f"  Imágenes fallidas    : {imagenes_no}/{MAX_PRODUCTOS}")

print(f"\n{'='*55}")
print(f"TOP {MAX_PRODUCTOS} - Mermeladas y Jaleas en Frasco (menor → mayor)")
print(f"{'='*55}")
for i, d in enumerate(datos_top, 1):
    print(f"  {i:02d}. {d['Producto'][:45]:<45} | {d['Precio']}")

os.makedirs(OUTPUT_DIR, exist_ok=True)
df    = pd.DataFrame(datos_top)
fecha = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
csv_path   = os.path.join(OUTPUT_DIR, f"maxi_maxi_mermeladas_frasco_{fecha}.csv")
excel_path = os.path.join(OUTPUT_DIR, f"maxi_maxi_mermeladas_frasco_{fecha}.xlsx")

df.to_csv(csv_path, index=False, sep=';', encoding='utf-8-sig')
df.to_excel(excel_path, index=False, engine='openpyxl')

try:
    wb = load_workbook(excel_path)
    ws = wb.active
    ws.column_dimensions['A'].width = 50
    ws.column_dimensions['B'].width = 20
    ws.column_dimensions['C'].width = 15
    imgs_ok = 0
    for fila, row_data in enumerate(datos_top, start=2):
        ws.row_dimensions[fila].height = 55
        img_path = row_data['Imagen']
        if img_path != "No disponible" and os.path.exists(img_path):
            try:
                img = ExcelImage(img_path)
                img.width = img.height = 55
                ws.add_image(img, f"C{fila}")
                imgs_ok += 1
            except:
                pass
    wb.save(excel_path)
    print(f"\n✓ Excel: {excel_path}  (imágenes: {imgs_ok}/{len(datos_top)})")
except Exception as e:
    print(f"⚠ Error Excel: {e}")

print(f"✓ CSV:   {csv_path}")
print(f"\n¡Completado! - Mermeladas y Jaleas en Frasco\n")
