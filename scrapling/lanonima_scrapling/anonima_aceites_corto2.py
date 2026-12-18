# ══════════════════════════════════════════════════════════
#  SCRAPLING - LA ANONIMA
#  Fix imágenes 2026 — detecta automáticamente el atributo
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
import json

# ──────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────
MAX_PRODUCTOS    = 10
CATEGORIA        = "aceites"                          # usado en prints y nombres de archivo
URL              = "https://www.laanonima.com.ar/aceite/n3_604/"
CODIGO_POSTAL    = "9100"
IMAGENES_DIR     = "D:/python/scrapling/imagenes_productos_laanonima"
OUTPUT_DIR       = r"d:/python/supermercados/laanonima/2026 la anonima"
NUM_SCROLLS      = 15
IMAGEN_SIZE_PX   = 55                                # tamaño de imagen en Excel (ancho y alto)

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

# Sesión HTTP reutilizable (más eficiente que llamadas sueltas)
_session = requests.Session()
_session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Referer': 'https://www.laanonima.com.ar/'
})


def extraer_valor_numerico(precio_str: str) -> float:
    """Convierte un string de precio (ej: '$1.234,56') a float para ordenar."""
    try:
        limpio = re.sub(r'[^\d,.]', '', precio_str)
        limpio = limpio.replace('.', '').replace(',', '.')
        return float(limpio)
    except (ValueError, AttributeError):
        return float('inf')


def descargar_imagen(url_img: str, ruta: str) -> bool:
    """Descarga una imagen usando la sesión compartida."""
    try:
        resp = _session.get(url_img, timeout=10)
        if resp.status_code == 200:
            with open(ruta, 'wb') as f:
                f.write(resp.content)
            return True
        else:
            print(f"    ✗ HTTP {resp.status_code} para {url_img[:60]}")
    except Exception as e:
        print(f"    ✗ Error imagen: {e}")
    return False


def get_texto(elemento, selector: str) -> str:
    """Extrae texto de un selector CSS de forma segura."""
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


def extraer_imagen_url(producto) -> str:
    """
    Prueba todos los atributos posibles de imagen en orden de prioridad.
    La Anónima cambió su estructura en 2026.
    """
    img = producto.css('img')
    if not img:
        return ""

    atributos = [
        'src',
        'data-src',
        'data-lazy',
        'data-lazy-src',
        'data-original',
        'data-url',
        'data-image',
        'data-img',
        'srcset',
        'data-srcset',
    ]

    for attr in atributos:
        valor = producto.css(f'img::attr({attr})').get('').strip()
        if valor and not valor.startswith('data:image'):
            # srcset puede tener múltiples URLs → tomar la primera
            if attr in ('srcset', 'data-srcset'):
                valor = valor.split(',')[0].split(' ')[0].strip()
            return valor

    return ""


def extension_desde_url(url: str) -> str:
    """
    Detecta la extensión real de la imagen desde la URL.
    Evita guardar PNGs o WEBPs con extensión .jpg (que rompe openpyxl).
    """
    partes = url.split('?')[0].lower()   # ignorar query string
    for ext in ('.webp', '.png', '.gif', '.jpeg', '.jpg'):
        if partes.endswith(ext):
            return ext
    return '.jpg'   # fallback


# ──────────────────────────────────────────────
# PAGE_ACTION: popup + CP + scroll
# ──────────────────────────────────────────────
def accion_pagina(page: Page) -> Page:

    # Cerrar popup
    try:
        page.wait_for_selector('xpath=//*[@id="btnCerrarNotificacion"]/img', timeout=6000)
        page.click('xpath=//*[@id="btnCerrarNotificacion"]/img')
        print("  ✓ Popup cerrado")
        page.wait_for_timeout(1500)
    except Exception:
        print("  ⚠ Popup no apareció (normal)")

    # Ingresar código postal
    print(f"  Ingresando CP {CODIGO_POSTAL}...")
    try:
        page.wait_for_selector('#idCodigoPostalUnificado', timeout=8000)
        campo = page.locator('#idCodigoPostalUnificado')
        campo.fill(CODIGO_POSTAL)
        campo.press('Enter')
        print(f"  ✓ CP '{CODIGO_POSTAL}' ingresado")
        page.wait_for_timeout(3000)
    except Exception as e:
        print(f"  ⚠ No se pudo ingresar CP: {e}")

    # Reload para aplicar CP
    print("  Recargando página...")
    page.reload()
    try:
        page.wait_for_load_state('networkidle', timeout=15000)
    except Exception:
        page.wait_for_load_state('domcontentloaded')  # fallback si networkidle tarda mucho
    page.wait_for_timeout(3000)

    # Scroll progresivo — dispara lazy loading de imágenes
    print(f"  Haciendo {NUM_SCROLLS} scrolls...")
    for i in range(NUM_SCROLLS):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(2000)
        print(f"    Scroll {i+1}/{NUM_SCROLLS}")

    # Volver al inicio
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(2000)

    # Scroll lento hacia abajo — fuerza lazy load de imágenes restantes
    page.evaluate("""
        () => new Promise(resolve => {
            let pos = 0;
            const step = 300;
            const delay = 200;
            const timer = setInterval(() => {
                window.scrollBy(0, step);
                pos += step;
                if (pos >= document.body.scrollHeight) {
                    clearInterval(timer);
                    resolve();
                }
            }, delay);
        })
    """)
    page.wait_for_timeout(4000)
    return page


# ──────────────────────────────────────────────
# FETCH
# ──────────────────────────────────────────────
print(f"🕷️  Iniciando Scrapling - LA ANONIMA ({CATEGORIA.upper()})")
print(f"   URL: {URL}\n")

# DynamicFetcher.fetch() es un método de clase — se llama directamente sin instanciar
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
# ──────────────────────────────────────────────
# EXTRACCIÓN DESDE JSON-LD
# ──────────────────────────────────────────────



datos_crudos = []

html_content = page.get_content()

scripts_json = re.findall(
    r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
    html_content,
    re.DOTALL
)

print(f"JSON-LD encontrados: {len(scripts_json)}")

for script in scripts_json:

    try:
        data = json.loads(script.strip())

        if not isinstance(data, dict):
            continue

        if data.get("@type") != "ItemList":
            continue

        productos_json = data.get("itemListElement", [])

        print(f"Productos en JSON: {len(productos_json)}")

        for prod in productos_json:

            item = prod.get("item", {})

            nombre = item.get("name", "").strip()

            imagen = item.get("image", "")

            precio = None

            offers = item.get("offers", {})

            if isinstance(offers, dict):
                precio = offers.get("price")

            if not nombre:
                continue

            if precio is None:
                continue

            datos_crudos.append({
                "Producto": nombre,
                "Precio": f"${precio}",
                "imagen_url": imagen,
                "_valor": float(precio)
            })

    except Exception as e:
        print(f"Error JSON-LD: {e}")

print(f"\nTotal productos encontrados: {len(datos_crudos)}")

if not datos_crudos:

    with open("debug_laanonima.html", "w", encoding="utf-8") as f:
        f.write(html_content)

    print("❌ No se encontraron productos.")
    print("Se guardó debug_laanonima.html")
    exit()
# ──────────────────────────────────────────────
# PASO 2: Ordenar y quedarse con el TOP N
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
# PASO 3: Descargar imágenes SOLO del top N
# ──────────────────────────────────────────────
print(f"\nDescargando imágenes del TOP {MAX_PRODUCTOS}...")
os.makedirs(IMAGENES_DIR, exist_ok=True)
imagenes_ok = 0
imagenes_no = 0

for idx, d in enumerate(datos_top):
    imagen_url  = d.pop('imagen_url')
    imagen_path = "No disponible"

    if imagen_url and imagen_url.startswith('http') and 'data:image' not in imagen_url:
        # FIX: detectar extensión real para evitar errores en openpyxl
        ext           = extension_desde_url(imagen_url)
        # FIX: nombre_limpio con fallback si queda vacío
        nombre_limpio = re.sub(r'[^\w\s-]', '', d['Producto']).strip()[:40] or f"producto_{idx}"
        ruta_img      = os.path.join(IMAGENES_DIR, f"{nombre_limpio}{ext}")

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
# GUARDAR ARCHIVOS
# ──────────────────────────────────────────────
os.makedirs(OUTPUT_DIR, exist_ok=True)

df         = pd.DataFrame(datos_top)
fecha      = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
csv_path   = os.path.join(OUTPUT_DIR, f"anonima_{CATEGORIA}_{fecha}.csv")
excel_path = os.path.join(OUTPUT_DIR, f"anonima_{CATEGORIA}_{fecha}.xlsx")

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
        ws.row_dimensions[fila].height = IMAGEN_SIZE_PX
        img_path = row_data['Imagen']
        if img_path != "No disponible" and os.path.exists(img_path):
            try:
                img        = ExcelImage(img_path)
                img.width  = IMAGEN_SIZE_PX
                img.height = IMAGEN_SIZE_PX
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
print(f"¡Completado! - LA ANONIMA ({CATEGORIA.upper()})")
print(f"{'='*60}")
print(f"  Productos : {len(datos_top)}")
print(f"  Orden     : menor → mayor precio")
print(f"  CSV  → {csv_path}")
print(f"  XLSX → {excel_path}")
print(f"  Imgs → {IMAGENES_DIR}/")
