"""
══════════════════════════════════════════════════════════
  FIX SELECTORES 2026 - LA ANONIMA  (aplicar localmente)

  Actualiza los selectores de producto, título, precio
  e imagen a los nuevos confirmados por inspección.

  NUEVOS SELECTORES:
    Contenedor : #productos-container > div > div > div
    Título     : a > h2
    Precio     : a > div.precio.plus > span:nth-child(1)
    Imagen     : a > div.imagen > img

  USO:
    1. Ajustá CARPETA_SCRIPTS abajo
    2. Corré:  python fix_selectores_laanonima.py
══════════════════════════════════════════════════════════
"""

import os
import re
import shutil
import datetime

# ──────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────
CARPETA_SCRIPTS = r"D:/python/scrapling/lanonima_scrapling"
HACER_BACKUP    = True
PREFIJO         = "anonima_"

# ──────────────────────────────────────────────
# REEMPLAZO 1 — Detección de productos
# Antes: varios intentos con clases antiguas
# Ahora: selector CSS directo confirmado
# ──────────────────────────────────────────────
OLD_PRODUCTOS = """productos = page.css('div.producto.item')
print(f"Intento 1 (div.producto.item)  → {len(productos)} productos")

if not productos:
    productos = page.css('[class*="producto"]')
    print(f"Intento 2 (class*=producto)    → {len(productos)} productos")

if not productos:
    productos = page.css('div.item')
    print(f"Intento 3 (div.item)           → {len(productos)} productos")

if not productos:
    productos = page.css('article[class*="product"]')
    print(f"Intento 4 (article product)    → {len(productos)} productos")

print(f"\\n{'='*60}")
print(f"Total productos: {len(productos)}")
print(f"{'='*60}\\n")

if not productos:
    print("❌ Sin productos. Guardando debug HTML...")
    with open('debug_laanonima.html', 'w', encoding='utf-8') as f:
        f.write(page.html)
    print("   → debug_laanonima.html guardado")
    exit()"""

NEW_PRODUCTOS = """# Selector confirmado por inspección 2026
productos = page.css('#productos-container > div > div > div')
print(f"Intento 1 (#productos-container) → {len(productos)} productos")

if not productos:
    productos = page.css('[class*="producto"]')
    print(f"Intento 2 (class*=producto)      → {len(productos)} productos")

if not productos:
    productos = page.css('div.item')
    print(f"Intento 3 (div.item)             → {len(productos)} productos")

print(f"\\n{'='*60}")
print(f"Total productos: {len(productos)}")
print(f"{'='*60}\\n")

if not productos:
    print("❌ Sin productos. Guardando debug HTML...")
    with open('debug_laanonima.html', 'w', encoding='utf-8') as f:
        f.write(page.html)
    print("   → debug_laanonima.html guardado")
    exit()"""

# ──────────────────────────────────────────────
# REEMPLAZO 2 — Extracción de título
# ──────────────────────────────────────────────
OLD_TITULO = """    titulo = (
        get_texto(producto, '[class*="titulo"]') or
        get_texto(producto, 'h2') or
        get_texto(producto, 'h3') or
        get_texto(producto, 'h4') or
        get_texto(producto, 'a')  or
        f"Producto_{idx}"
    )"""

NEW_TITULO = """    # Selector confirmado: a > h2
    titulo = (
        get_texto(producto, 'a > h2') or
        get_texto(producto, '[class*="titulo"]') or
        get_texto(producto, 'h2') or
        get_texto(producto, 'h3') or
        f"Producto_{idx}"
    )"""

# ──────────────────────────────────────────────
# REEMPLAZO 3 — Extracción de precio
# ──────────────────────────────────────────────
OLD_PRECIO = """    precio_texto = (
        get_texto(producto, '[class*="precio"]') or
        get_texto(producto, '[class*="price"]')  or
        get_texto(producto, '[id*="price"]')
    )

    if not precio_texto:
        for span in producto.css('span'):
            t = span.text or ""
            if '$' in t:
                precio_texto = t.strip()
                break

    if not precio_texto:
        match = re.search(r'\\$\\s*[\\d]{1,3}(?:[.,]\\d{3})*(?:[.,]\\d{1,2})?', producto.text or "")
        if match:
            precio_texto = match.group()

    if precio_texto:
        encontrados = re.findall(r'\\$[\\s]*[\\d\\.,]+', precio_texto)
        precio = encontrados[0].strip() if encontrados else "No disponible"
    else:
        precio = "No disponible\""""

NEW_PRECIO = """    # Selector confirmado: a > div.precio.plus > span:nth-child(1)
    precio_texto = (
        get_texto(producto, 'a > div.precio.plus > span') or
        get_texto(producto, 'div.precio.plus > span')     or
        get_texto(producto, '[class*="precio"]')          or
        get_texto(producto, '[class*="price"]')
    )

    if not precio_texto:
        for span in producto.css('span'):
            t = span.text or ""
            if '$' in t:
                precio_texto = t.strip()
                break

    if not precio_texto:
        match = re.search(r'\\$\\s*[\\d]{1,3}(?:[.,]\\d{3})*(?:[.,]\\d{1,2})?', producto.text or "")
        if match:
            precio_texto = match.group()

    if precio_texto:
        encontrados = re.findall(r'\\$[\\s]*[\\d\\.,]+', precio_texto)
        precio = encontrados[0].strip() if encontrados else "No disponible"
    else:
        precio = "No disponible\""""

# ──────────────────────────────────────────────
# REEMPLAZO 4 — Extracción de imagen URL
# ──────────────────────────────────────────────
OLD_IMG_URL = """    imagen_url = extraer_imagen_url(producto)
    if imagen_url and not imagen_url.startswith('http'):
        imagen_url = 'https://www.laanonima.com.ar' + imagen_url"""

NEW_IMG_URL = """    # Selector confirmado: a > div.imagen > img
    imagen_url = (
        producto.css('a > div.imagen > img::attr(src)').get('')      or
        producto.css('a > div.imagen > img::attr(data-src)').get('') or
        producto.css('a > div.imagen > img::attr(data-lazy)').get('') or
        extraer_imagen_url(producto)
    )
    if imagen_url and not imagen_url.startswith('http'):
        imagen_url = 'https://www.laanonima.com.ar' + imagen_url"""

# ──────────────────────────────────────────────
# PROCESO
# ──────────────────────────────────────────────

REEMPLAZOS = [
    ("PRODUCTOS",  OLD_PRODUCTOS, NEW_PRODUCTOS),
    ("TÍTULO",     OLD_TITULO,    NEW_TITULO),
    ("PRECIO",     OLD_PRECIO,    NEW_PRECIO),
    ("IMAGEN URL", OLD_IMG_URL,   NEW_IMG_URL),
]

def aplicar_fix(ruta_archivo: str) -> str:
    content  = open(ruta_archivo, 'r', encoding='utf-8').read()
    original = content

    cambios = []
    for nombre, old, new in REEMPLAZOS:
        if old in content:
            content = content.replace(old, new, 1)
            cambios.append(nombre)

    if not cambios:
        return "⚠  sin cambios (selectores distintos o ya actualizado)"

    open(ruta_archivo, 'w', encoding='utf-8').write(content)
    return f"✓  [{', '.join(cambios)}]"

def main():
    print("=" * 65)
    print("  FIX SELECTORES 2026 - LA ANONIMA")
    print("=" * 65)
    print(f"  Carpeta : {CARPETA_SCRIPTS}")
    print(f"  Prefijo : '{PREFIJO}'")
    print(f"  Backup  : {'Sí' if HACER_BACKUP else 'No'}")
    print("  Selectores nuevos:")
    print("    Contenedor → #productos-container > div > div > div")
    print("    Título     → a > h2")
    print("    Precio     → a > div.precio.plus > span")
    print("    Imagen     → a > div.imagen > img")
    print("=" * 65)

    if not os.path.exists(CARPETA_SCRIPTS):
        print(f"\n❌ Carpeta no encontrada: {CARPETA_SCRIPTS}")
        print("   Ajustá CARPETA_SCRIPTS al inicio del script.")
        return

    archivos = sorted([
        f for f in os.listdir(CARPETA_SCRIPTS)
        if f.endswith('.py')
        and f.startswith(PREFIJO)
        and f != os.path.basename(__file__)
    ])

    if not archivos:
        print(f"\n⚠ No se encontraron archivos .py con prefijo '{PREFIJO}'")
        return

    print(f"\n  Archivos encontrados: {len(archivos)}\n")

    # Backup
    if HACER_BACKUP:
        fecha   = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        bak_dir = os.path.join(CARPETA_SCRIPTS, f"_backup_selectores_{fecha}")
        os.makedirs(bak_dir, exist_ok=True)
        for f in archivos:
            shutil.copy(
                os.path.join(CARPETA_SCRIPTS, f),
                os.path.join(bak_dir, f)
            )
        print(f"  📦 Backup en: {bak_dir}\n")

    ok      = 0
    sin_cam = 0

    for archivo in archivos:
        ruta   = os.path.join(CARPETA_SCRIPTS, archivo)
        estado = aplicar_fix(ruta)
        print(f"  {estado:<55}  {archivo}")
        if estado.startswith("✓"):
            ok += 1
        else:
            sin_cam += 1

    print("\n" + "=" * 65)
    print(f"  Actualizados : {ok}/{len(archivos)}")
    print(f"  Sin cambios  : {sin_cam}/{len(archivos)}")
    if HACER_BACKUP:
        print(f"  Backup en    : {bak_dir}")
    print("=" * 65)
    print("  ¡Listo!")

if __name__ == "__main__":
    main()
    input("\n  Presioná ENTER para cerrar...")