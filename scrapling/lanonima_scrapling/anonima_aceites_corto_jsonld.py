# =============================================================================
# SCRAPLING - LA ANONIMA - ACEITES
# Extrae productos, ordena por menor precio y genera CSV/XLSX con imagenes.
# =============================================================================

import datetime
import json
import os
import re
import sys

try:
    import pandas as pd
    import requests
    from openpyxl import load_workbook
    from openpyxl.drawing.image import Image as ExcelImage
    from playwright.sync_api import Page
    from scrapling.fetchers import DynamicFetcher
except ModuleNotFoundError as exc:
    modulo = exc.name or str(exc)
    print(f"\nERROR: falta instalar el modulo '{modulo}'.")
    print("\nEn PowerShell, desde la carpeta del proyecto, ejecuta:")
    print(r"  .\.venv\Scripts\pip.exe install scrapling playwright requests openpyxl pandas")
    print(r"  .\.venv\Scripts\playwright.exe install chromium")
    print("\nLuego vuelve a ejecutar este archivo.")
    sys.exit(1)


MAX_PRODUCTOS = 10
CATEGORIA = "aceites"
URL = "https://www.laanonima.com.ar/aceite/n3_604/"
CODIGO_POSTAL = "9100"
IMAGENES_DIR = "D:/python/scrapling/imagenes_productos_laanonima"
OUTPUT_DIR = r"d:/python/supermercados/laanonima/2026 la anonima"
NUM_SCROLLS = 15
IMAGEN_SIZE_PX = 55


_session = requests.Session()
_session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://www.laanonima.com.ar/",
})


def extraer_valor_numerico(precio_str) -> float:
    try:
        if precio_str is None:
            return float("inf")
        texto = str(precio_str).strip()
        limpio = re.sub(r"[^\d,.]", "", texto)
        if "," in limpio:
            limpio = limpio.replace(".", "").replace(",", ".")
        return float(limpio)
    except (ValueError, AttributeError):
        return float("inf")


def formatear_precio(precio) -> str:
    valor = extraer_valor_numerico(precio)
    if valor == float("inf"):
        return "No disponible"
    entero, decimal = f"{valor:.2f}".split(".")
    entero = f"{int(entero):,}".replace(",", ".")
    return f"${entero},{decimal}"


def descargar_imagen(url_img: str, ruta: str) -> bool:
    try:
        resp = _session.get(url_img, timeout=15)
        if resp.status_code == 200 and resp.content:
            with open(ruta, "wb") as f:
                f.write(resp.content)
            return True
        print(f"    X HTTP {resp.status_code} para {url_img[:80]}")
    except Exception as e:
        print(f"    X Error imagen: {e}")
    return False


def get_texto(elemento, selector: str) -> str:
    try:
        nodos = elemento.css(f"{selector} ::text")
        if nodos:
            return nodos.get("").strip()
        nodos = elemento.css(selector)
        if nodos:
            return (nodos[0].text or "").strip()
    except Exception:
        pass
    return ""


def normalizar_url(url: str) -> str:
    if not url:
        return ""
    url = str(url).strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return "https://www.laanonima.com.ar" + url
    return url


def extraer_imagen_url(producto) -> str:
    if not producto.css("img"):
        return ""

    atributos = (
        "src", "data-src", "data-lazy", "data-lazy-src", "data-original",
        "data-url", "data-image", "data-img", "srcset", "data-srcset",
    )

    for attr in atributos:
        valor = producto.css(f"img::attr({attr})").get("").strip()
        if not valor or valor.startswith("data:image"):
            continue
        if attr in ("srcset", "data-srcset"):
            valor = valor.split(",")[0].split(" ")[0].strip()
        return normalizar_url(valor)

    return ""


def extension_desde_url(url: str) -> str:
    partes = url.split("?")[0].lower()
    for ext in (".webp", ".png", ".gif", ".jpeg", ".jpg"):
        if partes.endswith(ext):
            return ext
    return ".jpg"


def nombre_archivo_seguro(texto: str, fallback: str) -> str:
    nombre = re.sub(r"[^\w\s-]", "", texto or "", flags=re.UNICODE).strip()
    nombre = re.sub(r"\s+", " ", nombre)
    return nombre[:40] or fallback


def obtener_html(page) -> str:
    for metodo in ("get_content", "html_content", "body"):
        try:
            valor = getattr(page, metodo)
            return valor() if callable(valor) else str(valor)
        except Exception:
            pass
    return str(page)


def iterar_json_ld(obj):
    if isinstance(obj, list):
        for item in obj:
            yield from iterar_json_ld(item)
        return
    if not isinstance(obj, dict):
        return
    yield obj
    if obj.get("@graph"):
        yield from iterar_json_ld(obj["@graph"])


def extraer_productos_json_ld(html_content: str) -> list[dict]:
    datos = []
    scripts_json = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_content,
        re.IGNORECASE | re.DOTALL,
    )
    print(f"JSON-LD encontrados: {len(scripts_json)}")

    for script in scripts_json:
        try:
            data = json.loads(script.strip())
        except json.JSONDecodeError:
            continue

        for bloque in iterar_json_ld(data):
            tipo = bloque.get("@type")
            es_item_list = "ItemList" in tipo if isinstance(tipo, list) else tipo == "ItemList"
            if not es_item_list:
                continue

            productos_json = bloque.get("itemListElement", [])
            print(f"Productos en JSON-LD: {len(productos_json)}")

            for prod in productos_json:
                item = prod.get("item", prod) if isinstance(prod, dict) else {}
                if not isinstance(item, dict):
                    continue

                nombre = str(item.get("name", "")).strip()
                imagen = item.get("image", "")
                offers = item.get("offers", {})
                precio = None

                if isinstance(imagen, list):
                    imagen = imagen[0] if imagen else ""

                if isinstance(offers, dict):
                    precio = offers.get("price") or offers.get("lowPrice")
                elif isinstance(offers, list) and offers:
                    oferta = offers[0]
                    if isinstance(oferta, dict):
                        precio = oferta.get("price") or oferta.get("lowPrice")

                if not nombre or precio is None:
                    continue

                datos.append({
                    "Producto": nombre,
                    "Precio": formatear_precio(precio),
                    "imagen_url": normalizar_url(imagen),
                    "_valor": extraer_valor_numerico(precio),
                })

    return datos


def extraer_productos_por_selectores(page) -> list[dict]:
    productos = page.css("div.cuerpo.item")
    print(f"Intento 1 (div.cuerpo.item): {len(productos)} productos")

    if not productos:
        productos = page.css('[class*="producto"]')
        print(f"Intento 2 (class*=producto): {len(productos)} productos")
    if not productos:
        productos = page.css("div.item")
        print(f"Intento 3 (div.item): {len(productos)} productos")
    if not productos:
        productos = page.css('article[class*="product"]')
        print(f"Intento 4 (article product): {len(productos)} productos")

    datos = []
    for idx, producto in enumerate(productos):
        titulo = (
            get_texto(producto, '[class*="titulo"]')
            or get_texto(producto, "h2")
            or get_texto(producto, "h3")
            or get_texto(producto, "h4")
            or get_texto(producto, "a")
            or f"Producto_{idx}"
        )

        precio_texto = (
            get_texto(producto, '[class*="precio"]')
            or get_texto(producto, '[class*="price"]')
            or get_texto(producto, '[id*="price"]')
        )

        if not precio_texto:
            for span in producto.css("span"):
                texto = span.text or ""
                if "$" in texto:
                    precio_texto = texto.strip()
                    break

        if not precio_texto:
            match = re.search(
                r"\$\s*[\d]{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?",
                producto.text or "",
            )
            if match:
                precio_texto = match.group()

        encontrados = re.findall(r"\$[\s]*[\d\.,]+", precio_texto or "")
        precio = encontrados[0].strip() if encontrados else "No disponible"

        datos.append({
            "Producto": titulo,
            "Precio": precio,
            "imagen_url": extraer_imagen_url(producto),
            "_valor": extraer_valor_numerico(precio),
        })

    return datos


def accion_pagina(page: Page) -> Page:
    try:
        page.wait_for_selector('xpath=//*[@id="btnCerrarNotificacion"]/img', timeout=6000)
        page.click('xpath=//*[@id="btnCerrarNotificacion"]/img')
        print("  Popup cerrado")
        page.wait_for_timeout(1500)
    except Exception:
        print("  Popup no aparecio")

    print(f"  Ingresando CP {CODIGO_POSTAL}...")
    try:
        page.wait_for_selector("#idCodigoPostalUnificado", timeout=8000)
        campo = page.locator("#idCodigoPostalUnificado")
        campo.fill(CODIGO_POSTAL)
        campo.press("Enter")
        print(f"  CP '{CODIGO_POSTAL}' ingresado")
        page.wait_for_timeout(3000)
    except Exception as e:
        print(f"  No se pudo ingresar CP: {e}")

    print("  Recargando pagina...")
    page.reload()
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(3000)

    print(f"  Haciendo {NUM_SCROLLS} scrolls...")
    for i in range(NUM_SCROLLS):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(2000)
        print(f"    Scroll {i + 1}/{NUM_SCROLLS}")

    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(1500)
    return page


print(f"Iniciando Scrapling - LA ANONIMA ({CATEGORIA.upper()})")
print(f"URL: {URL}\n")

page = DynamicFetcher.fetch(
    URL,
    headless=True,
    network_idle=True,
    page_action=accion_pagina,
)

print(f"\nStatus: {getattr(page, 'status', 'sin status')}\n")
html_content = obtener_html(page)

datos_crudos = extraer_productos_json_ld(html_content)

if datos_crudos:
    print(f"\nProductos encontrados por JSON-LD: {len(datos_crudos)}")
else:
    print("\nNo hubo productos por JSON-LD. Probando selectores HTML...")
    datos_crudos = extraer_productos_por_selectores(page)
    print(f"Productos encontrados por selectores: {len(datos_crudos)}")

if not datos_crudos:
    debug_path = os.path.abspath("debug_laanonima.html")
    with open(debug_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print("\nERROR: no se encontraron productos.")
    print(f"Se guardo HTML de depuracion en: {debug_path}")
    sys.exit(1)

datos_ordenados = sorted(datos_crudos, key=lambda x: x["_valor"])
datos_top = datos_ordenados[:MAX_PRODUCTOS]

for d in datos_top:
    del d["_valor"]

print(f"\n{'=' * 60}")
print(f"TOP {MAX_PRODUCTOS} productos (menor a mayor precio)")
print(f"{'=' * 60}")
for i, d in enumerate(datos_top, 1):
    print(f"  {i:02d}. {d['Producto'][:45]:<45} | {d['Precio']}")

print(f"\nDescargando imagenes del TOP {MAX_PRODUCTOS}...")
os.makedirs(IMAGENES_DIR, exist_ok=True)
imagenes_ok = 0
imagenes_no = 0

for idx, d in enumerate(datos_top):
    imagen_url = d.pop("imagen_url", "")
    imagen_path = "No disponible"

    if imagen_url and imagen_url.startswith("http") and "data:image" not in imagen_url:
        ext = extension_desde_url(imagen_url)
        nombre_limpio = nombre_archivo_seguro(d["Producto"], f"producto_{idx}")
        ruta_img = os.path.join(IMAGENES_DIR, f"{nombre_limpio}{ext}")

        if descargar_imagen(imagen_url, ruta_img):
            imagen_path = ruta_img
            imagenes_ok += 1
            print(f"  OK {d['Producto'][:45]}")
        else:
            imagenes_no += 1
            print(f"  X  {d['Producto'][:45]}")
    else:
        imagenes_no += 1
        print(f"  Sin URL: {d['Producto'][:45]}")

    d["Imagen"] = imagen_path

print(f"\nImagenes descargadas: {imagenes_ok}/{len(datos_top)}")
print(f"Imagenes fallidas:    {imagenes_no}/{len(datos_top)}")

os.makedirs(OUTPUT_DIR, exist_ok=True)

df = pd.DataFrame(datos_top)
fecha = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
csv_path = os.path.join(OUTPUT_DIR, f"anonima_{CATEGORIA}_{fecha}.csv")
excel_path = os.path.join(OUTPUT_DIR, f"anonima_{CATEGORIA}_{fecha}.xlsx")

df.to_csv(csv_path, index=False, sep=";", encoding="utf-8-sig")
print(f"\nCSV guardado:   {csv_path}")

df.to_excel(excel_path, index=False, engine="openpyxl")

try:
    wb = load_workbook(excel_path)
    ws = wb.active
    ws.column_dimensions["A"].width = 50
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 15

    imagenes_insertadas = 0
    for fila, row_data in enumerate(datos_top, start=2):
        ws.row_dimensions[fila].height = IMAGEN_SIZE_PX
        img_path = row_data["Imagen"]

        if img_path != "No disponible" and os.path.exists(img_path):
            try:
                img = ExcelImage(img_path)
                img.width = IMAGEN_SIZE_PX
                img.height = IMAGEN_SIZE_PX
                ws.add_image(img, f"C{fila}")
                imagenes_insertadas += 1
            except Exception as e:
                print(f"  Error insertando imagen fila {fila}: {e}")

    wb.save(excel_path)
    print(f"Excel guardado: {excel_path}")
    print(f"Imagenes insertadas: {imagenes_insertadas}/{len(datos_top)}")
except Exception as e:
    print(f"Error Excel: {e}")

print(f"\n{'=' * 60}")
print(f"Completado - LA ANONIMA ({CATEGORIA.upper()})")
print(f"{'=' * 60}")
print(f"Productos : {len(datos_top)}")
print("Orden     : menor a mayor precio")
print(f"CSV       : {csv_path}")
print(f"XLSX      : {excel_path}")
print(f"Imgs      : {IMAGENES_DIR}/")
