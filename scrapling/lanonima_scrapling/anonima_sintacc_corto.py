import asyncio
import os
import re
from datetime import datetime
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import pandas as pd

# ─── 🛒 CONFIGURACIÓN CENTRALIZADA DE CATEGORÍAS ───
CATEGORIAS_A_SCRAPEAR = {
    "sintacc": "https://www.laanonima.com.ar/sin-tacc/n2_531/",
}

# ─── CONFIGURACIONES GENERALES ───
MAX_PRODUCTOS = 10
CODIGO_POSTAL = "9400"
IMAGENES_DIR = "D:/python/scrapling/imagenes_productos_laanonima"
OUTPUT_DIR = r"d:/python/supermercados/laanonima/2026 la anonima"
NUM_SCROLLS = 3

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
}

os.makedirs(IMAGENES_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)


def limpiar_nombre_archivo(nombre):
    nombre_limpio = nombre.strip()
    nombre_limpio = re.sub(r'[\\/*?:"<>|]', "", nombre_limpio)
    nombre_limpio = nombre_limpio.strip('.')
    return nombre_limpio.replace(" ", "_").strip("_")


def limpiar_precio_estricto(texto_precio):
    coincidencia = re.search(r'\$\s*\d+(?:\.\d+)*(?:\,\d{2})?', texto_precio)
    if coincidencia:
        return coincidencia.group(0).strip()
    return texto_precio.strip()


async def procesar_categoria(context, nombre_categoria, url_categoria):
    print(f"\n🚀 [Categoría: {nombre_categoria.upper()}] Iniciando navegación...")
    page = await context.new_page()

    try:
        try:
            await page.goto(url_categoria, wait_until="commit", timeout=60000)
        except Exception as e:
            print(f"⚠️ Nota de navegación inicial en {nombre_categoria}: {e}")

        await page.wait_for_timeout(4000)

        # ─── PASO 1: CÓDIGO POSTAL ───
        try:
            # 🔧 FIX: se agregó .first porque el selector combinado matcheaba
            # varios elementos y Playwright (strict mode) tiraba excepción,
            # que quedaba silenciada por el except y nunca se ejecutaba este paso.
            input_selector = (
                "input[placeholder*='postal'], input[placeholder*='CP'], "
                "input[type='text'], .form-control"
            )
            campo_cp = page.locator(input_selector).first
            if await campo_cp.is_visible(timeout=4000):
                print("📍 [Paso 1] Escribiendo Código Postal...")
                await campo_cp.fill(CODIGO_POSTAL)
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(2000)
        except Exception as e:
            print(f"ℹ️ [Paso 1] Sin campo de código postal visible ({e})")

        # ─── PASO 2: SUCURSAL ───
        try:
            xpath_sucursal = 'xpath=//*[@id="opcionesSucursal"]/label[1]/span'
            if await page.locator(xpath_sucursal).is_visible(timeout=3000):
                print("🏪 [Paso 2] Haciendo click en la sucursal...")
                await page.locator(xpath_sucursal).click()
                await page.wait_for_timeout(2000)
        except Exception:
            pass

        # ─── PASO 3: PUBLICIDAD ───
        try:
            xpath_anuncio = 'xpath=//*[@id="btnCerrarNotificacion"]/img'
            if await page.locator(xpath_anuncio).is_visible(timeout=3000):
                await page.locator(xpath_anuncio).click()
                print("✅ [Paso 3] Anuncio cerrado con éxito.")
                await page.wait_for_timeout(1000)
        except Exception:
            pass

        # ─── PASO 4: SCROLL PROGRESIVO CON MOUSE EMULADO ───
        if NUM_SCROLLS > 0:
            print("📜 [Paso 4] Ejecutando scroll con rueda de mouse emulada...")
            await page.mouse.move(640, 360)
            for _ in range(NUM_SCROLLS * 12):
                await page.mouse.wheel(0, 450)
                await page.wait_for_timeout(500)

            await page.wait_for_timeout(3000)

        print("⏳ Esperando estabilización de los elementos...")
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass

        html_final = await page.content()
        soup = BeautifulSoup(html_final, "html.parser")

        items_productos = soup.select(
            "#productos-container .item, #productos-container [class*='product-item'], div[class*='producto']"
        )
        if not items_productos:
            items_productos = soup.select(".item, [class*='product-item'], div[class*='producto']")

        print(f"🔎 Elementos candidatos encontrados en el HTML: {len(items_productos)}")

        lista_datos = []
        contador_productos = 0
        fecha_actual_texto = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for item in items_productos:
            if contador_productos >= MAX_PRODUCTOS:
                break

            try:
                tag_nombre = item.select_one("[class*='nombre'], [class*='title'], [class*='name'], h2, h3, h4")
                tag_precio = item.select_one("[class*='precio'], [class*='price'], [class*='price-box'], .item-price")
                tag_imagen = item.select_one("img")

                if not tag_nombre:
                    continue

                nombre = " ".join(tag_nombre.text.split())

                precio_final = ""
                if tag_imagen:
                    precio_attr = tag_imagen.get('data-precio_oferta') or tag_imagen.get('data-precio')
                    if precio_attr:
                        precio_final = f"$ {precio_attr}"

                if not precio_final and tag_precio:
                    raw_precio = " ".join(tag_precio.text.split())
                    precio_final = limpiar_precio_estricto(raw_precio)

                if "Ahorro" in nombre or "$" in nombre:
                    nombre = nombre.split("$")[0].strip()

                if not nombre or not precio_final:
                    continue

                url_img = ""
                if tag_imagen:
                    candidatos_url = [tag_imagen.get('data-src'), tag_imagen.get('src')]
                    for cand in candidatos_url:
                        if cand and not cand.startswith("data:"):
                            url_img = cand.split()[0]
                            break
                    if url_img.startswith("/"):
                        url_img = "https://www.laanonima.com.ar" + url_img

                # ─── 💡 CAPTURA DE PANTALLA (INSENSIBLE A MAYÚSCULAS) ───
                nombre_archivo_img = "no_image.jpg"
                try:
                    nombre_seguro = limpiar_nombre_archivo(nombre)
                    palabras = nombre.split()[:2]
                    palabras_clave = " ".join(palabras).replace("'", "").replace('"', '')

                    if palabras_clave:
                        img_locator = page.locator(f"img[alt*='{palabras_clave}' i]").first
                        if await img_locator.is_visible(timeout=2000):
                            nombre_archivo_img = f"{nombre_seguro}.jpg"
                            ruta_guardado_img = os.path.join(IMAGENES_DIR, nombre_archivo_img)
                            await img_locator.screenshot(path=ruta_guardado_img)
                        else:
                            img_respaldo = page.locator(
                                f"div.item:has-text('{palabras_clave}'), "
                                f"div[class*='producto']:has-text('{palabras_clave}')"
                            ).locator("img").first
                            if await img_respaldo.is_visible(timeout=2000):
                                nombre_archivo_img = f"{nombre_seguro}.jpg"
                                ruta_guardado_img = os.path.join(IMAGENES_DIR, nombre_archivo_img)
                                await img_respaldo.screenshot(path=ruta_guardado_img)
                except Exception:
                    pass  # Si no puede tomar la foto, queda marcado como no_image.jpg

                lista_datos.append({
                    "Producto": nombre,
                    "Precio": precio_final,
                    "URL Imagen": url_img,
                    "Archivo Imagen Local": nombre_archivo_img,
                    "Fecha Scrap": fecha_actual_texto
                })
                contador_productos += 1
            except Exception:
                continue

        # ─── GUARDAR EL EXCEL DE ESTA CATEGORÍA ───
        if lista_datos:
            df = pd.DataFrame(lista_datos).drop_duplicates(subset=["Producto"])
            df = df.head(MAX_PRODUCTOS)

            timestamp_titulo = datetime.now().strftime("%Y-%m-%d_%H-%M")
            nombre_excel = f"{nombre_categoria}_laanonima_{timestamp_titulo}.xlsx"
            ruta_excel_final = os.path.join(OUTPUT_DIR, nombre_excel)
            df.to_excel(ruta_excel_final, index=False)

            print(f"💾 [ÉXITO] Categoría '{nombre_categoria}' guardada en: {ruta_excel_final}")
            print(f"🔢 Productos guardados: {len(df)}")
        else:
            print(f"❌ No se lograron extraer datos válidos para la categoría: {nombre_categoria}")

    finally:
        # 🔧 FIX: cerrar la página siempre, incluso si algo falló arriba
        await page.close()


async def main():
    print("🤖 Iniciando navegador automatizado por lotes...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        try:
            context = await browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent=HEADERS["User-Agent"]
            )

            for nombre, url in CATEGORIAS_A_SCRAPEAR.items():
                await procesar_categoria(context, nombre, url)
                print("─" * 60)

            print("\n🏁 ¡Todo el lote de categorías ha sido procesado con éxito!")
        finally:
            # 🔧 FIX: garantiza el cierre del browser aunque haya un error
            # en cualquier categoría, evitando procesos de Chromium huérfanos.
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())