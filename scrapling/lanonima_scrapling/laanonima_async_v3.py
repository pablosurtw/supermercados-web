import asyncio
import os
import random
import re
import requests
from datetime import datetime
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import pandas as pd
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as ExcelImage

# ─── 🛒 CONFIGURACIÓN CENTRALIZADA DE CATEGORÍAS ───────────────
CATEGORIAS_A_SCRAPEAR = {
    
    "arroz": "https://www.laanonima.com.ar/arroz/n3_608/",
    "aceite": "https://www.laanonima.com.ar/aceite/n3_604/",
    "aguas": "https://www.laanonima.com.ar/aguas-sin-gas/n3_854/",
    "pañales":"https://www.laanonima.com.ar/panales/n3_789/",
    "mascotas_gatos":"https://www.laanonima.com.ar/mascotas/n1_877/whiskas;felix/",
    "mascotas_perros":"https://www.laanonima.com.ar/mascotas/n1_877/pedigree;sabrositos/",
    "sal":"https://www.laanonima.com.ar/sal-y-especias/n3_606/filtros/marca=dos-anclas/",
    "limpieza":"https://www.laanonima.com.ar/limpieza/n1_514/",
    "papeles":"https://www.laanonima.com.ar/papeles-y-bolsas/n2_564/",
    "fiambres":"https://www.laanonima.com.ar/fiambres/n3_732/",
    "postres":"https://www.laanonima.com.ar/helados-y-postres/n2_771/",
    "isotonicas":"https://www.laanonima.com.ar/isotonicas-y-energizantes/n2_546/",
    "sintacc":"https://www.laanonima.com.ar/sin-tacc/n2_531/",
    "snacks":"https://www.laanonima.com.ar/snacks/n2_522/",
    "quesos":"https://www.laanonima.com.ar/quesos/n3_731/",
    "pollos":"https://www.laanonima.com.ar/pollo/n2_587/",
    "leches":"https://www.laanonima.com.ar/leches/n3_722/",
    "hamburguesas":"https://www.laanonima.com.ar/hamburguesas/n2_768/",
    "harinas":"https://www.laanonima.com.ar/harina-de-trigo/n3_621/",
    "frutas_congeladas":"https://www.laanonima.com.ar/frutas-congeladas/n3_873/",
    "fernet_aperitivos":"https://www.laanonima.com.ar/fernet-y-aperitivos/n2_544/",
    "cervezas":"https://www.laanonima.com.ar/cervezas/n2_540/",
    "carne_vacuna":"https://www.laanonima.com.ar/carne-vacuna/n2_586/",
    "gaseosas":"https://www.laanonima.com.ar/dieteticas/n3_848/",
    
    # "gaseosas" tenía un nombre de archivo ("anonima_gaseosas_diet_corto.py") en vez de
    # una URL válida. Eso rompía page.goto(). La saqué del diccionario; si tenés la URL
    # real de la categoría gaseosas, agregala acá con el mismo formato que las demás.
    
}

# ─── CONFIGURACIONES GENERALES ─────────────────────────────────
MAX_PRODUCTOS = 10
CODIGO_POSTAL = "9100"
IMAGENES_DIR  = "d:/proyecto_supermercados_paginaweb/images/laanonima_img_crudo"
OUTPUT_DIR    = r"d:/proyecto_supermercados_paginaweb/datos/laanonima"
NUM_SCROLLS   = 3

# ─── PAUSAS ENTRE CATEGORÍAS ────────────────────────────────────
# Tiempo de espera (en segundos) entre el scraping de una categoría y la
# siguiente. Se elige un valor aleatorio dentro del rango en cada vuelta,
# para no generar un patrón de request perfectamente regular que el
# servidor pueda detectar y bloquear.
ESPERA_MIN_ENTRE_CATEGORIAS = 20   # segundos
ESPERA_MAX_ENTRE_CATEGORIAS = 45   # segundos

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer":    "https://www.laanonima.com.ar/"
}

os.makedirs(IMAGENES_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR,   exist_ok=True)

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

def limpiar_nombre_archivo(nombre: str) -> str:
    nombre = nombre.strip()
    nombre = re.sub(r'[\\/*?:"<>|]', "", nombre)
    nombre = nombre.strip('.')
    return nombre.replace(" ", "_").strip("_")[:60]

def limpiar_precio(texto: str) -> str:
    coincidencia = re.search(r'\$\s*\d+(?:\.\d+)*(?:,\d{2})?', texto)
    return coincidencia.group(0).strip() if coincidencia else texto.strip()

def extraer_valor_numerico(precio_str: str) -> float:
    try:
        limpio = re.sub(r'[^\d,.]', '', precio_str)
        limpio = limpio.replace('.', '').replace(',', '.')
        return float(limpio)
    except:
        return float('inf')

def descargar_imagen(url_img: str, ruta: str) -> bool:
    """Descarga imagen por HTTP — más confiable que screenshot de Playwright."""
    try:
        resp = requests.get(url_img, timeout=10, headers=HEADERS)
        if resp.status_code == 200:
            with open(ruta, 'wb') as f:
                f.write(resp.content)
            return True
        else:
            print(f"    ✗ HTTP {resp.status_code} → {url_img[:60]}")
    except Exception as e:
        print(f"    ✗ Error descarga: {e}")
    return False

def extraer_url_imagen(tag_img) -> str:
    """
    Extrae la URL de imagen probando todos los atributos posibles.
    Selectores confirmados:
      #productos-container > div > div > div > a > div.imagen > img
    """
    if not tag_img:
        return ""
    for attr in ['src', 'data-src', 'data-lazy', 'data-lazy-src',
                 'data-original', 'data-url', 'srcset']:
        val = tag_img.get(attr, '').strip()
        if val and not val.startswith('data:image'):
            if attr == 'srcset':
                val = val.split(',')[0].split(' ')[0].strip()
            if val.startswith('/'):
                val = 'https://www.laanonima.com.ar' + val
            return val
    return ""

# ──────────────────────────────────────────────
# PROCESAR UNA CATEGORÍA
# ──────────────────────────────────────────────

async def procesar_categoria(context, nombre_categoria: str, url_categoria: str):
    print(f"\n{'='*60}")
    print(f"🚀 [{nombre_categoria.upper()}] {url_categoria}")
    print(f"{'='*60}")

    page = await context.new_page()

    # ── Navegar ──────────────────────────────────
    try:
        await page.goto(url_categoria, wait_until="commit", timeout=60000)
    except Exception as e:
        print(f"  ⚠ Navegación: {e}")
    await page.wait_for_timeout(4000)

    # ── Código postal ────────────────────────────
    try:
        campo = page.locator('#idCodigoPostalUnificado')
        if await campo.is_visible(timeout=5000):
            print(f"  📍 Ingresando CP {CODIGO_POSTAL}...")
            await campo.fill(CODIGO_POSTAL)
            await campo.press('Enter')
            await page.wait_for_timeout(2000)
    except Exception:
        print("  ⚠ Campo CP no encontrado")

    # ── Sucursal ─────────────────────────────────
    try:
        sucursal = page.locator('xpath=//*[@id="opcionesSucursal"]/label[1]/span')
        if await sucursal.is_visible(timeout=3000):
            print("  🏪 Seleccionando sucursal...")
            await sucursal.click()
            await page.wait_for_timeout(2000)
    except Exception:
        pass

    # ── Reload con CP aplicado ───────────────────
    print("  🔄 Recargando con CP aplicado...")
    await page.reload()
    try:
        await page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    await page.wait_for_timeout(3000)

    # ── Cerrar popup ─────────────────────────────
    try:
        popup = page.locator('xpath=//*[@id="btnCerrarNotificacion"]/img')
        if await popup.is_visible(timeout=5000):
            await popup.click()
            print("  ✓ Popup cerrado")
            await page.wait_for_timeout(1000)
    except Exception:
        print("  ⚠ Popup no apareció (normal)")

    # ── Scroll con rueda de mouse ─────────────────
    print(f"  📜 Scroll ({NUM_SCROLLS * 12} pasos)...")
    await page.mouse.move(640, 360)
    for _ in range(NUM_SCROLLS * 12):
        await page.mouse.wheel(0, 450)
        await page.wait_for_timeout(random.randint(250, 450))

    # Scroll lento de vuelta → fuerza lazy load de imágenes
    await page.evaluate("window.scrollTo(0, 0)")
    await page.wait_for_timeout(1000)
    await page.evaluate("""
        () => new Promise(resolve => {
            let pos = 0;
            const timer = setInterval(() => {
                window.scrollBy(0, 300);
                pos += 300;
                if (pos >= document.body.scrollHeight) {
                    clearInterval(timer);
                    resolve();
                }
            }, 150);
        })
    """)
    await page.wait_for_timeout(3000)

    try:
        await page.wait_for_load_state("networkidle", timeout=10000)
    except Exception:
        pass

    # ── Parsear HTML ─────────────────────────────
    html_final = await page.content()
    soup       = BeautifulSoup(html_final, "html.parser")

    # Selectores confirmados por inspección 2026:
    # #productos-container > div:nth-child(2) > div > div
    items = soup.select('#productos-container > div > div > div')
    print(f"  Intento 1 (#productos-container) → {len(items)} productos")

    if not items:
        items = soup.select('#productos-container .item')
        print(f"  Intento 2 (.item)               → {len(items)} productos")

    if not items:
        items = soup.select('div[class*="producto"]')
        print(f"  Intento 3 (class*=producto)      → {len(items)} productos")

    print(f"\n  Total encontrados: {len(items)}")

    if not items:
        debug_path = f'debug_{nombre_categoria}.html'
        with open(debug_path, 'w', encoding='utf-8') as f:
            f.write(html_final)
        print(f"  ❌ Sin productos. HTML guardado: {debug_path}")
        await page.close()
        return

    # ──────────────────────────────────────────────
    # PASO 1: Extraer datos SIN descargar imágenes
    # ──────────────────────────────────────────────
    datos_crudos = []
    fecha_txt    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for idx, item in enumerate(items):
        try:
            # Título: confirmado a > h2
            tag_nombre = (item.select_one('a > h2') or
                          item.select_one('[class*="nombre"]') or
                          item.select_one('h2') or
                          item.select_one('h3'))

            if not tag_nombre:
                continue

            nombre = " ".join(tag_nombre.text.split())
            if not nombre or len(nombre) < 3:
                continue

            # Limpiar si tiene precio incrustado
            if '$' in nombre:
                nombre = nombre.split('$')[0].strip()

            # Precio: confirmado a > div.precio.plus > span:nth-child(1)
            tag_precio = (item.select_one('a > div.precio.plus > span') or
                          item.select_one('div.precio.plus > span')     or
                          item.select_one('[class*="precio"]')          or
                          item.select_one('[class*="price"]'))

            precio_final = ""
            if tag_precio:
                precio_final = limpiar_precio(" ".join(tag_precio.text.split()))

            # Fallback precio desde atributo data- de la imagen
            if not precio_final:
                tag_img_temp = item.select_one('img')
                if tag_img_temp:
                    p_attr = (tag_img_temp.get('data-precio_oferta') or
                              tag_img_temp.get('data-precio') or '')
                    if p_attr:
                        precio_final = f"$ {p_attr}"

            if not precio_final:
                precio_final = "No disponible"

            # Imagen URL: confirmado a > div.imagen > img
            tag_img  = (item.select_one('a > div.imagen > img') or
                        item.select_one('div.imagen > img')      or
                        item.select_one('img'))
            img_url  = extraer_url_imagen(tag_img)

            print(f"  {nombre[:40]} | {precio_final}")

            datos_crudos.append({
                'Producto':   nombre,
                'Precio':     precio_final,
                'imagen_url': img_url,
                'Fecha':      fecha_txt,
                '_valor':     extraer_valor_numerico(precio_final)
            })

        except Exception as e:
            print(f"  ⚠ Error item {idx}: {e}")
            continue

    await page.close()

    if not datos_crudos:
        print(f"  ❌ No se extrajeron productos válidos para: {nombre_categoria}")
        return

    # ──────────────────────────────────────────────
    # PASO 2: Ordenar y quedarse con TOP 10
    # ──────────────────────────────────────────────
    datos_top = sorted(datos_crudos, key=lambda x: x['_valor'])[:MAX_PRODUCTOS]
    for d in datos_top:
        del d['_valor']

    print(f"\n  {'='*50}")
    print(f"  TOP {MAX_PRODUCTOS} - {nombre_categoria.upper()} (menor → mayor precio)")
    print(f"  {'='*50}")
    for i, d in enumerate(datos_top, 1):
        print(f"  {i:02d}. {d['Producto'][:45]:<45} | {d['Precio']}")

    # ──────────────────────────────────────────────
    # PASO 3: Descargar imágenes SOLO del top 10
    # ──────────────────────────────────────────────
    print(f"\n  Descargando imágenes del TOP {MAX_PRODUCTOS}...")
    imgs_ok = 0
    imgs_no = 0

    for d in datos_top:
        img_url     = d.pop('imagen_url')
        imagen_path = "No disponible"

        if img_url and img_url.startswith('http') and 'data:image' not in img_url:
            nombre_seg = limpiar_nombre_archivo(d['Producto'])
            ruta_img   = os.path.join(IMAGENES_DIR, f"{nombre_seg}.jpg")
            if descargar_imagen(img_url, ruta_img):
                imagen_path = ruta_img
                imgs_ok += 1
                print(f"    ✓ {d['Producto'][:45]}")
            else:
                imgs_no += 1
                print(f"    ✗ {d['Producto'][:45]}")
        else:
            imgs_no += 1
            print(f"    ⚠ Sin URL: {d['Producto'][:45]}")

        d['Imagen'] = imagen_path

    print(f"\n  Imágenes descargadas : {imgs_ok}/{MAX_PRODUCTOS}")
    print(f"  Imágenes fallidas    : {imgs_no}/{MAX_PRODUCTOS}")

    # ──────────────────────────────────────────────
    # GUARDAR CSV + EXCEL
    # ──────────────────────────────────────────────
    df        = pd.DataFrame(datos_top)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    csv_path  = os.path.join(OUTPUT_DIR, f"{nombre_categoria}_laanonima_{timestamp}.csv")
    xls_path  = os.path.join(OUTPUT_DIR, f"{nombre_categoria}_laanonima_{timestamp}.xlsx")

    df.to_csv(xls_path.replace('.xlsx', '.csv'), index=False, sep=';', encoding='utf-8-sig')
    df.to_excel(xls_path, index=False, engine='openpyxl')

    # Insertar imágenes en Excel
    try:
        wb = load_workbook(xls_path)
        ws = wb.active
        ws.column_dimensions['A'].width = 50
        ws.column_dimensions['B'].width = 20
        ws.column_dimensions['C'].width = 15
        ws.column_dimensions['D'].width = 20

        ok_excel = 0
        for fila, row_data in enumerate(datos_top, start=2):
            ws.row_dimensions[fila].height = 55
            img_path = row_data.get('Imagen', 'No disponible')
            if img_path != "No disponible" and os.path.exists(img_path):
                try:
                    img        = ExcelImage(img_path)
                    img.width  = img.height = 55
                    ws.add_image(img, f"C{fila}")
                    ok_excel += 1
                except Exception as e:
                    print(f"    ⚠ Error img fila {fila}: {e}")

        wb.save(xls_path)
        print(f"\n  ✓ Excel: {xls_path}  (imgs: {ok_excel}/{len(datos_top)})")

    except Exception as e:
        print(f"  ⚠ Error Excel: {e}")

    print(f"  ✓ CSV:   {csv_path}")
    print(f"\n  ¡Completado! - {nombre_categoria.upper()}")

# ──────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────

async def main():
    print("🤖 Iniciando scraper La Anónima por lotes...")
    print(f"   Categorías: {list(CATEGORIAS_A_SCRAPEAR.keys())}\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport   = {"width": 1280, "height": 720},
            user_agent = HEADERS["User-Agent"]
        )

        categorias = list(CATEGORIAS_A_SCRAPEAR.items())
        total      = len(categorias)

        for i, (nombre, url) in enumerate(categorias, start=1):
            try:
                await procesar_categoria(context, nombre, url)
            except Exception as e:
                # Si una categoría falla, lo registramos y seguimos con las
                # demás en vez de cortar todo el proceso.
                print(f"  ❌ Falló la categoría '{nombre}': {e}")

            print("\n" + "─" * 60)

            # No esperamos después de la última categoría.
            if i < total:
                espera = random.uniform(ESPERA_MIN_ENTRE_CATEGORIAS, ESPERA_MAX_ENTRE_CATEGORIAS)
                print(f"⏳ Esperando {espera:.1f}s antes de la próxima categoría "
                      f"({i}/{total} completadas)...")
                await asyncio.sleep(espera)

        print("\n🏁 ¡Todas las categorías procesadas!")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
