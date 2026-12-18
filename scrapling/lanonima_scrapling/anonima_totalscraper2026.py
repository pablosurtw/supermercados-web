import asyncio
import os
import re
import requests
from datetime import datetime  # 💡 Importamos datetime para manejar las fechas
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import pandas as pd

# ─── 🛒 CONFIGURACIÓN CENTRALIZADA DE CATEGORÍAS ───
CATEGORIAS_A_SCRAPEAR = {
    "arroz": "https://www.laanonima.com.ar/arroz/n3_608/",
    "aceite": "https://www.laanonima.com.ar/aceite/n3_604/",
    "aguas": "https://www.laanonima.com.ar/aguas-sin-gas/n3_854/",
    "pañales":"https://www.laanonima.com.ar/panales/n3_789/",
    "mascotas_gatos":"https://www.laanonima.com.ar/mascotas/n1_877/whiskas;felix/",
    "mascotas_perros":"https://www.laanonima.com.ar/mascotas/n1_877/pedigree;sabrositos/",
    "sal":"https://www.laanonima.com.ar/sal-y-especias/n3_606/filtros/marca=dos-anclas/",
    "limpieza":"https://www.laanonima.com.ar/limpieza/n1_514/filtros/marca=cif;la-anonima;best;ala;ayudin;skip/",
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
}

# ─── CONFIGURACIONES GENERALES ORIGINALES ───
MAX_PRODUCTOS = 10
CODIGO_POSTAL = "9100"
IMAGENES_DIR  = "d:/proyecto_supermercados_paginaweb/images/laanonima"
OUTPUT_DIR    = r"d:/proyecto_supermercados_paginaweb/datos/laanonima"
NUM_SCROLLS   = 1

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
        await page.goto(url_categoria, wait_until="commit", timeout=60000)
    except Exception as e:
        print(f"⚠️ Nota de navegación inicial en {nombre_categoria}: {e}")
    
    await page.wait_for_timeout(3000)

    # ─── PASO 1: CÓDIGO POSTAL ───
    try:
        input_selector = "input[placeholder*='postal'], input[placeholder*='CP'], input[type='text'], .form-control"
        if await page.locator(input_selector).is_visible(timeout=4000):
            print("📍 [Paso 1] Escribiendo Código Postal...")
            await page.fill(input_selector, CODIGO_POSTAL)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2000)
    except Exception:
        pass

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

    # ─── PASO 4: SCROLLS ───
    if NUM_SCROLLS > 0:
        print(f"📜 [Paso 4] Ejecutando {NUM_SCROLLS} scroll(s)...")
        for i in range(NUM_SCROLLS):
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
            await page.wait_for_timeout(2500)

    print("⏳ Esperando estabilización de la grilla...")
    try:
        await page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    
    html_final = await page.content()
    soup = BeautifulSoup(html_final, "html.parser")
    
    items_productos = soup.select("#productos-container .item, #productos-container [class*='product-item'], div[class*='producto']") 
    if not items_productos:
        items_productos = soup.select(".item, [class*='product-item'], div[class*='producto']")

    lista_datos = []
    contador_productos = 0
    
    # 💡 Capturamos el momento exacto en que se leen los datos
    fecha_actual_texto = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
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
                        nombre_seguro = limpiar_nombre_archivo(nombre)
                        nombre_archivo_img = f"{nombre_seguro}.jpg"
                        ruta_guardado_img = os.path.join(IMAGENES_DIR, nombre_archivo_img)
                        
                        response_img = requests.get(url_img, headers=HEADERS, timeout=10)
                        if response_img.status_code == 200:
                            with open(ruta_guardado_img, 'wb') as handler:
                                handler.write(response_img.content)
                    except Exception:
                        pass

                lista_datos.append({
                    "Producto": nombre,
                    "Precio": precio_final,
                    "URL Imagen": url_img,
                    "Archivo Imagen Local": nombre_archivo_img,
                    "Fecha Scrap": fecha_actual_texto  # 💡 Agregamos la fecha dentro del Excel
                })
                contador_productos += 1
        except Exception:
            continue

    # ─── GUARDAR EL EXCEL CON LA FECHA EN EL TÍTULO ───
    if lista_datos:
        df = pd.DataFrame(lista_datos).drop_duplicates(subset=["Producto"])
        df = df.head(MAX_PRODUCTOS)
        
        # Generamos la marca de tiempo para el título (Ej: 2026-06-24_23-15)
        timestamp_titulo = datetime.now().strftime("%Y-%m-%d_%H-%M")
        
        # 💡 Modificamos el título para incluir el timestamp dinámico
        nombre_excel = f"{nombre_categoria}_laanonima_{timestamp_titulo}.xlsx"
        ruta_excel_final = os.path.join(OUTPUT_DIR, nombre_excel)
        df.to_excel(ruta_excel_final, index=False)
        
        print(f"💾 [ÉXITO] Categoría '{nombre_categoria}' guardada en: {ruta_excel_final}")
        print(f"🔢 Productos guardados: {len(df)}")
    else:
        print(f"❌ No se lograron extraer datos válidos para la categoría: {nombre_categoria}")

    await page.close()

async def main():
    print("🤖 Iniciando navegador automatizado por lotes...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent=HEADERS["User-Agent"]
        )
        
        for nombre, url in CATEGORIAS_A_SCRAPEAR.items():
            await procesar_categoria(context, nombre, url)
            print("─" * 60)
            
        print("\n🏁 ¡Todo el lote de categorías ha sido procesado con éxito!")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())