# ══════════════════════════════════════════════════════════
#  SCRAPLING - CARREFOUR Aceites y Vinagres
#
#  INSTALACIÓN (una sola vez):
#    pip install "scrapling[fetchers]"
#    scrapling install
# ══════════════════════════════════════════════════════════

from scrapling.fetchers import DynamicFetcher
from playwright.sync_api import Page
import pandas as pd
import os
import re
import datetime
import requests
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as ExcelImage

# ──────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────
MAX_PRODUCTOS = 10
URL           = "https://www.carrefour.com.ar/congelados/hamburguesas-y-medallones"
IMAGENES_DIR  = "D:/python/scrapling/imagenes_productos_carrefour"
OUTPUT_DIR    = r"d:/python/supermercados/carrefour/2026 carrefour"
NUM_SCROLLS   = 12

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

def extraer_valor_numerico(precio_str: str) -> float:
    try:
        limpio = re.sub(r'[^\d,.]', '', precio_str)
        limpio = limpio.replace('.', '').replace(',', '.')
        return float(limpio)
    except (ValueError, AttributeError):
        return float('inf')

def descargar_imagen(url_img: str, ruta: str) -> bool:
    try:
        resp = requests.get(url_img, timeout=10)
        if resp.status_code == 200:
            with open(ruta, 'wb') as f:
                f.write(resp.content)
            return True
    except Exception as e:
        print(f"    ✗ Error imagen: {e}")
    return False

def get_texto(elemento, selector: str) -> str:
    try:
        nodos = elemento.css(f'{selector} ::text')
        if nodos:
            return nodos.get('').strip()
        nodos = elemento.css(selector)
        if nodos:
            return nodos[0].text.strip()
    except Exception:
        pass
    return ""

# ──────────────────────────────────────────────
# SCROLL + COOKIES con page_action
# ──────────────────────────────────────────────
def accion_pagina(page: Page) -> Page:
    # Cerrar cookies si aparece
    try:
        page.wait_for_selector('#onetrust-accept-btn-handler', timeout=6000)
        page.click('#onetrust-accept-btn-handler')
        print("  ✓ Cookies aceptadas")
        page.wait_for_timeout(2000)
    except Exception:
        print("  ⚠ Botón cookies no encontrado (normal)")

    # Scroll progresivo
    print(f"  Haciendo {NUM_SCROLLS} scrolls...")
    for i in range(NUM_SCROLLS):
        page.evaluate("window.scrollBy(0, document.body.scrollHeight / 10)")
        page.wait_for_timeout(2500)
        print(f"    Scroll {i+1}/{NUM_SCROLLS}")
    page.wait_for_timeout(3000)
    return page

# ──────────────────────────────────────────────
# FETCH
# ──────────────────────────────────────────────
print("🕷️  Iniciando Scrapling - CARREFOUR")
print(f"   URL: {URL}\n")

page = DynamicFetcher.fetch(
    URL,
    headless=True,
    network_idle=True,
    page_action=accion_pagina
)

print(f"\n   Status: {page.status}  ✓\n")

# ──────────────────────────────────────────────
# DETECCIÓN DE PRODUCTOS
# ──────────────────────────────────────────────
productos = page.css('[class*="product-summary-status"]')
print(f"Intento 1 (product-summary-status) → {len(productos)} productos")

if not productos:
    productos = page.css('[class*="galleryItem"]')
    print(f"Intento 2 (galleryItem)            → {len(productos)} productos")

if not productos:
    productos = page.css('[class*="product-summary"]')
    print(f"Intento 3 (product-summary)        → {len(productos)} productos")

if not productos:
    productos = page.css('section[class*="container"]')
    print(f"Intento 4 (section container)      → {len(productos)} productos")

print(f"\n{'='*60}")
print(f"Total productos: {len(productos)}")
print(f"{'='*60}\n")

if not productos:
    print("❌ Sin productos. Guardando debug HTML...")
    with open('debug_carrefour.html', 'w', encoding='utf-8') as f:
        f.write(page.html)
    print("   → Revisá debug_carrefour.html para ajustar selectores")
    exit()

# ──────────────────────────────────────────────
# EXTRACCIÓN
# ──────────────────────────────────────────────
os.makedirs(IMAGENES_DIR, exist_ok=True)
datos_crudos = []

for idx, producto in enumerate(productos):
    print(f"Procesando {idx+1}/{len(productos)}...")

    # ── Título ──────────────────────────────────
    titulo = (
        get_texto(producto, '[class*="productBrand"]') or
        get_texto(producto, '[class*="brandName"]')    or
        get_texto(producto, '[class*="productName"]')  or
        get_texto(producto, 'h2') or
        get_texto(producto, 'h3') or
        f"Producto_{idx}"
    )

    # ── Precio ───────────────────────────────────
    # Carrefour también arma el precio con múltiples spans:
    # <span>$</span><span>&nbsp;</span><span>6</span><span>.</span><span>178</span>
    # Solución: agarrar el contenedor y unir TODOS los textos hijos
    precio_texto = ""

    for sel in [
        '[class*="valtech-carrefourar-product-price-0-x-currencyContainer"]',
        '[class*="valtech-carrefourar-product-price-0-x-sellingPriceValue"]',
        '[class*="valtech-carrefourar-product-price-0-x-sellingPrice"]',
        '[class*="valtech-carrefourar-product-price-0-x"]',
    ]:
        nodo = producto.css(sel)
        if nodo:
            texto = "".join(nodo[0].css('::text').getall()).strip()
            texto = re.sub(r'\s+', '', texto)
            if re.search(r'\d', texto):
                precio_texto = texto
                break

    # Fallback regex sobre texto completo (sin espacios)
    if not precio_texto:
        texto_limpio = re.sub(r'\s+', '', producto.text or "")
        match = re.search(r'\$[\d.,]+', texto_limpio)
        if match:
            precio_texto = match.group()

    # Limpiar precio
    if precio_texto:
        encontrados = re.findall(r'\$[\d\.,]+', precio_texto)
        precio = encontrados[0].strip() if encontrados else "No disponible"
    else:
        precio = "No disponible"

    # ── Imagen ───────────────────────────────────
    imagen_path = "No disponible"
    imagen_url  = (
        producto.css('img::attr(data-src)').get('') or
        producto.css('img::attr(src)').get('') or
        ""
    )

    if imagen_url and imagen_url.startswith('http') and 'data:image' not in imagen_url:
        nombre_limpio = re.sub(r'[^\w\s-]', '', titulo)[:40]
        ruta_img      = os.path.join(IMAGENES_DIR, f"{nombre_limpio}_{idx}.jpg")
        if descargar_imagen(imagen_url, ruta_img):
            imagen_path = ruta_img

    estado_img = "✓ Img OK" if imagen_path != "No disponible" else "⚠ Sin img"
    print(f"  {titulo[:38]} | {precio} | {estado_img}")

    datos_crudos.append({
        'Producto': titulo,
        'Precio':   precio,
        'Imagen':   imagen_path,
        '_valor':   extraer_valor_numerico(precio)
    })

# ──────────────────────────────────────────────
# PASO 2: Ordenar y quedarse con el TOP 10
# ──────────────────────────────────────────────
datos_ordenados = sorted(datos_crudos, key=lambda x: x['_valor'])
datos_top       = datos_ordenados[:MAX_PRODUCTOS]

for d in datos_top:
    del d['_valor']

print(f"\n{'='*60}")
print(f"TOP {MAX_PRODUCTOS} productos (menor → mayor precio)")
print(f"{'='*60}")
for i, d in enumerate(datos_top, 1):
    print(f"  {i:02d}. {d['Producto'][:45]:<45} | {d['Precio']}")

# ──────────────────────────────────────────────
# GUARDAR ARCHIVOS
# ──────────────────────────────────────────────
os.makedirs(OUTPUT_DIR, exist_ok=True)

df         = pd.DataFrame(datos_top)
fecha      = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
csv_path   = os.path.join(OUTPUT_DIR, f"carre_hamburguesas_scrapling_{fecha}.csv")
excel_path = os.path.join(OUTPUT_DIR, f"carre_hamburguesas_scrapling_{fecha}.xlsx")

df.to_csv(csv_path, index=False, sep=';', encoding='utf-8-sig')
print(f"\n✓ CSV guardado:   {csv_path}")

df.to_excel(excel_path, index=False, engine='openpyxl')

try:
    wb = load_workbook(excel_path)
    ws = wb.active
    ws.column_dimensions['A'].width = 50
    ws.column_dimensions['B'].width = 20
    ws.column_dimensions['C'].width = 15

    imagenes_insertadas = 0
    for fila, row_data in enumerate(datos_top, start=2):
        ws.row_dimensions[fila].height = 55
        img_path = row_data['Imagen']
        if img_path != "No disponible" and os.path.exists(img_path):
            try:
                img        = ExcelImage(img_path)
                img.width  = 55
                img.height = 55
                ws.add_image(img, f"C{fila}")
                imagenes_insertadas += 1
            except Exception as e:
                print(f"  ⚠ Error imagen fila {fila}: {e}")

    wb.save(excel_path)
    print(f"✓ Excel guardado: {excel_path}")
    print(f"  Imágenes insertadas: {imagenes_insertadas}/{len(datos_top)}")

except Exception as e:
    print(f"⚠ Error Excel: {e}")

print(f"\n{'='*60}")
print(f"¡Completado! - CARREFOUR")
print(f"{'='*60}")
print(f"  Productos : {len(datos_top)}")
print(f"  Orden     : menor → mayor precio")
print(f"  CSV  → {csv_path}")
print(f"  XLSX → {excel_path}")
print(f"  Imgs → {IMAGENES_DIR}/")