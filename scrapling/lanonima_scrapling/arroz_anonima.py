import asyncio
import os
import re
import requests
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import pandas as pd

# ─── TUS VARIABLES DE CONFIGURACIÓN ORIGINALES ───
MAX_PRODUCTOS = 10
URL           = "https://www.laanonima.com.ar/arroz/n3_608/"
CODIGO_POSTAL = "9100"
IMAGENES_DIR  = "D:/python/scrapling/imagenes_productos_laanonima"
OUTPUT_DIR    = r"d:/python/supermercados/laanonima/2026 la anonima"
NUM_SCROLLS   = 1

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
}

os.makedirs(IMAGENES_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

def limpiar_nombre_archivo(nombre):
    """Limpia caracteres inválidos de Windows y remueve puntos conflictivos al final."""
    nombre_limpio = nombre.strip()
    nombre_limpio = re.sub(r'[\\/*?:"<>|]', "", nombre_limpio)
    nombre_limpio = nombre_limpio.strip('.') # <- FIX: Quita el punto final de '1 Kg.'
    return nombre_limpio.replace(" ", "_").strip("_")

def limpiar_precio_estricto(texto_precio):
    coincidencia = re.search(r'\$\s*\d+(?:\.\d+)*(?:\,\d{2})?', texto_precio)
    if coincidencia:
        return coincidencia.group(0).strip()
    return texto_precio.strip()

async def scrape_anonima():
    async with async_playwright() as p:
        print("🤖 Iniciando navegador en modo visible...")
        browser = await p.chromium.launch(headless=False)
        
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent=HEADERS["User-Agent"]
        )
        page = await context.new_page()
        
        print(f"🌐 Navegando a: {URL}")
        try:
            await page.goto(URL, wait_until="commit", timeout=60000)
        except Exception as e:
            print(f"⚠️ Nota de navegación inicial: {e}")
        
        await page.wait_for_timeout(3000)

        # ─── PASO 1: CÓDIGO POSTAL ───
        print("📍 [Paso 1] Escribiendo Código Postal...")
        try:
            input_selector = "input[placeholder*='postal'], input[placeholder*='CP'], input[type='text'], .form-control"
            await page.wait_for_selector(input_selector, timeout=5000)
            await page.fill(input_selector, CODIGO_POSTAL)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2000)
        except Exception as e:
            print(f"❌ Error en Paso 1: {e}")

        # ─── PASO 2: SUCURSAL ───
        print("🏪 [Paso 2] Buscando opción de sucursal...")
        try:
            xpath_sucursal = 'xpath=//*[@id="opcionesSucursal"]/label[1]/span'
            if await page.locator(xpath_sucursal).is_visible(timeout=3000):
                print("💥 Click en la opción de sucursal...")
                await page.locator(xpath_sucursal).click()
                await page.wait_for_timeout(2000)
            else:
                print("ℹ️ La opción de sucursal no requirió click manual.")
        except Exception as e:
            print(f"ℹ️ Nota en Paso 2: {e}")

        # ─── PASO 3: PUBLICIDAD ───
        print("📸 [Paso 3] Buscando anuncio publicitario para cerrar...")
        try:
            xpath_anuncio = 'xpath=//*[@id="btnCerrarNotificacion"]/img'
            if await page.locator(xpath_anuncio).is_visible(timeout=3000):
                await page.locator(xpath_anuncio).click()
                print("✅ Anuncio cerrado con éxito.")
                await page.wait_for_timeout(1000)
        except Exception:
            print("ℹ️ Paso 3: No se detectó anuncio activo.")

        # ─── PASO 4: SCROLLS ───
        if NUM_SCROLLS > 0:
            print(f"📜 Ejecutando {NUM_SCROLLS} scroll(s)...")
            for i in range(NUM_SCROLLS):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
                await page.wait_for_timeout(2500)

        print("⏳ Esperando estabilización total de los datos de la grilla...")
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
            print("🎉 ¡Estructuras listas para procesar!")
        except Exception:
            print("⚠️ Nota: Tiempo de red agotado, procediendo igual...")
        
        html_final = await page.content()
        soup = BeautifulSoup(html_final, "html.parser")
        
        items_productos = soup.select("#productos-container .item, #productos-container [class*='product-item'], div[class*='producto']") 
        if not items_productos:
            items_productos = soup.select(".item, [class*='product-item'], div[class*='producto']")

        lista_datos = []
        contador_productos = 0
        
        print(f"\n📂 Procesando elementos extraídos (Límite configurado: {MAX_PRODUCTOS})...")
        
        for item in items_productos:
            if contador_productos >= MAX_PRODUCTOS:
                break
                
            try:
                tag_nombre = item.select_one("[class*='nombre'], [class*='title'], [class*='name'], h2, h3, h4")
                tag_precio = item.select_one("[class*='precio'], [class*='price'], [class*='price-box'], .item-price")
                tag_imagen = item.select_one("img")
                
                if tag_nombre:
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
                        candidatos_url = [
                            tag_imagen.get('data-src'),
                            tag_imagen.get('src'),
                            tag_imagen.get('srcset')
                        ]
                        for cand in candidatos_url:
                            if cand and "http" in cand and not cand.startswith("data:"):
                                url_img = cand.split()[0]
                                break
                        if url_img.startswith("/"):
                            url_img = "https://www.laanonima.com.ar" + url_img
                    
                    nombre_archivo_img = "no_image.jpg"
                    if url_img and url_img.startswith("http"):
                        try:
                            # Aquí se aplica el nuevo formateador seguro sin puntos finales
                            nombre_seguro = limpiar_nombre_archivo(nombre)
                            nombre_archivo_img = f"{nombre_seguro}.jpg"
                            ruta_guardado_img = os.path.join(IMAGENES_DIR, nombre_archivo_img)
                            
                            response_img = requests.get(url_img, headers=HEADERS, timeout=10)
                            if response_img.status_code == 200:
                                with open(ruta_guardado_img, 'wb') as handler:
                                    handler.write(response_img.content)
                            else:
                                nombre_archivo_img = "error_servidor.jpg"
                        except Exception:
                            nombre_archivo_img = "error_descarga.jpg"

                    lista_datos.append({
                        "Producto": nombre,
                        "Precio": precio_final,
                        "URL Imagen": url_img,
                        "Archivo Imagen Local": nombre_archivo_img
                    })
                    
                    contador_productos += 1
                    
            except Exception:
                continue

        # ─── GUARDAR A EXCEL ───
        if lista_datos:
            df = pd.DataFrame(lista_datos).drop_duplicates(subset=["Producto"])
            df = df.head(MAX_PRODUCTOS)
            
            ruta_excel_final = os.path.join(OUTPUT_DIR, "productos_laanonima.xlsx")
            df.to_excel(ruta_excel_final, index=False)
            
            print(f"\n💾 ¡Estructura guardada con éxito!")
            print(f"📊 Archivo Excel generado en: {ruta_excel_final}")
            print(f"🖼️  Imágenes almacenadas en: {IMAGENES_DIR}")
            print(f"🔢 Total de productos procesados: {len(df)}")
        else:
            print("❌ No se lograron extraer productos válidos.")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(scrape_anonima())