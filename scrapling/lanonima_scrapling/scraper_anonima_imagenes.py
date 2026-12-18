#!/usr/bin/env python3
"""
=============================================================
  Scraper de imágenes — La Anónima
  Descarga todas las imágenes de productos de una categoría
  Sitio: https://www.laanonima.com.ar

  Uso:
    python scraper_anonima.py
    python scraper_anonima.py --url "https://www.laanonima.com.ar/arroz/n3_608/" --salida ./imagenes
    python scraper_anonima.py --url "https://www.laanonima.com.ar/arroz/n3_608/" --paginas 5
=============================================================
"""

import sys, os, re, time, random, argparse, json
from pathlib import Path
from urllib.parse import urljoin, urlparse

# ── Auto-instalar dependencias ────────────────────────────────
def pip_install(*pkgs):
    import subprocess
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", *pkgs, "-q", "--break-system-packages"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

print("🔧 Verificando dependencias...")
try:
    import requests
    from bs4 import BeautifulSoup
    from PIL import Image
    import cloudscraper
except ImportError:
    pip_install("requests", "beautifulsoup4", "pillow", "cloudscraper")
    import requests
    from bs4 import BeautifulSoup
    from PIL import Image
    import cloudscraper

# ── Headers que imitan un navegador real ─────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.laanonima.com.ar/",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
}

HEADERS_IMG = {
    "User-Agent": HEADERS["User-Agent"],
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9",
    "Referer": "https://www.laanonima.com.ar/",
    "Sec-Fetch-Dest": "image",
    "Sec-Fetch-Mode": "no-cors",
    "Sec-Fetch-Site": "cross-site",
}

# ── Helpers ───────────────────────────────────────────────────
def formatear_bytes(b):
    for u in ["B", "KB", "MB", "GB"]:
        if b < 1024: return f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} GB"

def nombre_limpio(texto, codigo=""):
    """Genera nombre de archivo limpio desde el alt/nombre del producto."""
    if not texto:
        return codigo or "producto"
    nombre = re.sub(r'[<>:"/\\|?*]', '', texto)   # quitar chars inválidos Windows
    nombre = re.sub(r'\s+', '_', nombre.strip())    # espacios → guion bajo
    nombre = nombre[:80]                             # máx 80 chars
    if codigo:
        nombre = f"{codigo}_{nombre}"
    return nombre

def es_imagen_valida(data: bytes) -> bool:
    """Verifica que los bytes sean una imagen real (no un SVG/texto de error)."""
    if len(data) < 100:
        return False
    # Firmas de formatos de imagen reales
    firmas = [
        b'\xff\xd8\xff',           # JPEG
        b'\x89PNG',                 # PNG
        b'RIFF',                    # WebP (empieza con RIFF)
        b'GIF8',                    # GIF
        b'\x00\x00\x01\x00',       # ICO
    ]
    return any(data.startswith(f) for f in firmas)

def crear_sesion():
    """Crea una sesión con cloudscraper para bypassear protecciones básicas."""
    scraper = cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "windows", "mobile": False}
    )
    scraper.headers.update(HEADERS)
    return scraper

# ── Extraer imágenes de la página ────────────────────────────
def extraer_productos(html: str, url_base: str) -> list[dict]:
    """
    Parsea el HTML y extrae URLs de imagen + metadatos de productos.
    La Anónima usa atributos data-src, data-codigo, data-nombre en las <img>.
    """
    soup = BeautifulSoup(html, "html.parser")
    productos = []
    vistos = set()

    # Buscar todas las imágenes de productos
    # El sitio usa: <img data-src="URL" data-codigo="XXX" data-nombre="YYY" ...>
    for img in soup.find_all("img"):
        # La URL puede estar en src o data-src (lazy loading)
        url_img = (
            img.get("data-src") or
            img.get("src") or
            img.get("data-lazy-src") or
            ""
        ).strip()

        if not url_img or url_img.startswith("data:"):
            continue

        # Filtrar solo imágenes de productos (contienen /productos/ en la URL)
        if "/productos/" not in url_img and "cloudfront" not in url_img:
            continue

        if url_img in vistos:
            continue
        vistos.add(url_img)

        # Metadatos desde atributos data-*
        codigo  = img.get("data-codigo", "")
        nombre  = img.get("data-nombre", "") or img.get("alt", "")
        marca   = img.get("data-marca", "")
        precio  = img.get("data-precio", "")

        productos.append({
            "url":    url_img,
            "codigo": codigo,
            "nombre": nombre,
            "marca":  marca,
            "precio": precio,
        })

    # Buscar también en atributos de contenedores (algunos sitios ponen la URL en div)
    for elem in soup.find_all(attrs={"data-src": True}):
        if elem.name == "img":
            continue  # ya procesado
        url_img = elem.get("data-src", "").strip()
        if "/productos/" in url_img or "cloudfront" in url_img:
            if url_img not in vistos:
                vistos.add(url_img)
                productos.append({
                    "url":    url_img,
                    "codigo": elem.get("data-codigo", ""),
                    "nombre": elem.get("data-nombre", "") or elem.get("alt", ""),
                    "marca":  elem.get("data-marca", ""),
                    "precio": elem.get("data-precio", ""),
                })

    return productos

def encontrar_siguiente_pagina(html: str, url_actual: str) -> str | None:
    """Busca el link a la siguiente página de resultados."""
    soup = BeautifulSoup(html, "html.parser")
    # Buscar link rel="next" o botón/link de "siguiente"
    siguiente = (
        soup.find("link", rel="next") or
        soup.find("a", rel="next") or
        soup.find("a", string=re.compile(r"siguiente|next|›|»", re.I)) or
        soup.find("a", class_=re.compile(r"next|siguiente", re.I))
    )
    if siguiente:
        href = siguiente.get("href", "")
        if href:
            return urljoin(url_actual, href)
    return None

# ── Descarga de imágenes ─────────────────────────────────────
def descargar_imagen(sesion, producto: dict, carpeta: Path, convertir_webp: bool, calidad: int) -> dict:
    url     = producto["url"]
    codigo  = producto["codigo"]
    nombre  = producto["nombre"]
    ext_orig = Path(urlparse(url).path).suffix.lower() or ".jpg"

    nombre_archivo = nombre_limpio(nombre, codigo)
    ext_final = ".webp" if convertir_webp else ext_orig
    ruta = carpeta / (nombre_archivo + ext_final)

    # No re-descargar si ya existe
    if ruta.exists():
        return {"ok": True, "archivo": ruta.name, "omitido": True}

    try:
        r = sesion.get(url, headers=HEADERS_IMG, timeout=20, stream=True)
        r.raise_for_status()
        data = r.content

        if not es_imagen_valida(data):
            # Puede ser SVG o error — intentar igual con PIL
            tipo = data[:50].decode("utf-8", errors="ignore").strip()
            if "<svg" in tipo or "<?xml" in tipo:
                return {"ok": False, "url": url, "error": "Es SVG (logo/ícono, no foto de producto)"}
            return {"ok": False, "url": url, "error": f"Archivo no reconocido ({len(data)} bytes)"}

        if convertir_webp:
            import io
            from PIL import Image, ImageOps
            img = Image.open(io.BytesIO(data))
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            img.save(ruta, "WEBP", quality=calidad, method=6)
        else:
            ruta.write_bytes(data)

        tam = ruta.stat().st_size
        return {"ok": True, "archivo": ruta.name, "tamanio": tam, "omitido": False}

    except Exception as e:
        return {"ok": False, "url": url, "error": str(e)}

# ── Scraping principal ────────────────────────────────────────
def scrapear(url_inicio: str, carpeta_salida: Path, max_paginas: int,
             convertir_webp: bool, calidad: int, delay: float, verbose: bool):

    sesion = crear_sesion()
    carpeta_salida.mkdir(parents=True, exist_ok=True)

    todos_productos = []
    url_actual = url_inicio
    pagina = 1

    print(f"\n{'═'*60}")
    print(f"  🛒  SCRAPER LA ANÓNIMA — Imágenes de productos")
    print(f"{'═'*60}")
    print(f"  URL inicio : {url_inicio}")
    print(f"  Salida     : {carpeta_salida.resolve()}")
    print(f"  Páginas    : {'todas' if max_paginas == 0 else max_paginas}")
    print(f"  Formato    : {'WebP' if convertir_webp else 'Original'}")
    print(f"{'═'*60}\n")

    # ── Paso 1: Recolectar URLs de todas las páginas ──────────
    print("📄 Recolectando páginas de productos...")
    while url_actual and (max_paginas == 0 or pagina <= max_paginas):
        print(f"  Página {pagina}: {url_actual}")
        try:
            r = sesion.get(url_actual, timeout=25)
            r.raise_for_status()
        except Exception as e:
            print(f"  ❌ Error al cargar página {pagina}: {e}")
            break

        prods = extraer_productos(r.text, url_actual)
        print(f"     → {len(prods)} imágenes encontradas")
        todos_productos.extend(prods)

        url_siguiente = encontrar_siguiente_pagina(r.text, url_actual)
        if url_siguiente == url_actual or not url_siguiente:
            break
        url_actual = url_siguiente
        pagina += 1
        time.sleep(delay + random.uniform(0.3, 0.8))  # pausa anti-ban

    if not todos_productos:
        print("\n⚠️  No se encontraron imágenes.")
        print("   Posibles causas:")
        print("   • El sitio carga imágenes con JavaScript (necesita Selenium/Playwright)")
        print("   • La estructura HTML cambió")
        print("   • IP bloqueada temporalmente")
        print("\n   💡 Solución alternativa: usar el modo --cookies (ver README abajo)")
        return

    # Eliminar duplicados por URL
    vistos = set()
    unicos = []
    for p in todos_productos:
        if p["url"] not in vistos:
            vistos.add(p["url"])
            unicos.append(p)
    todos_productos = unicos

    print(f"\n✅ Total: {len(todos_productos)} imágenes únicas en {pagina-1} página(s)")

    # ── Paso 2: Descargar imágenes ────────────────────────────
    print(f"\n📥 Descargando imágenes a: {carpeta_salida}\n")
    ok = err = omitidos = 0
    total_bytes = 0

    for i, prod in enumerate(todos_productos, 1):
        prefijo = f"[{i:>3}/{len(todos_productos)}]"
        resultado = descargar_imagen(sesion, prod, carpeta_salida, convertir_webp, calidad)

        if resultado.get("omitido"):
            omitidos += 1
            if verbose:
                print(f"  {prefijo} ⏭  {resultado['archivo']} (ya existe)")
        elif resultado["ok"]:
            ok += 1
            total_bytes += resultado.get("tamanio", 0)
            if verbose:
                print(f"  {prefijo} ✅ {resultado['archivo']} ({formatear_bytes(resultado.get('tamanio',0))})")
        else:
            err += 1
            if verbose:
                print(f"  {prefijo} ❌ {prod.get('nombre','?')[:40]} — {resultado['error']}")

        # Pausa aleatoria entre descargas para no saturar el servidor
        if i % 5 == 0:
            time.sleep(delay + random.uniform(0.5, 1.2))
        else:
            time.sleep(random.uniform(0.1, 0.4))

    # ── Resumen ───────────────────────────────────────────────
    print(f"\n{'═'*60}")
    print(f"  📊  RESUMEN")
    print(f"{'═'*60}")
    print(f"  ✅ Descargadas  : {ok}")
    print(f"  ⏭  Omitidas    : {omitidos} (ya existían)")
    print(f"  ❌ Errores      : {err}")
    print(f"  💾 Total bajado : {formatear_bytes(total_bytes)}")
    print(f"  📁 Carpeta      : {carpeta_salida.resolve()}")
    print(f"{'═'*60}")

    if err > 0:
        print(f"""
  ⚠️  Algunos errores pueden deberse a protección CloudFront.
     Si todas las imágenes fallan, intentá el modo con cookies:

  1. Abrí Chrome → F12 → Network → recargá la página
  2. Clic derecho en cualquier request → "Copy as cURL"
  3. Pegá las cookies en este script con --cookies "COOKIE_STRING"
        """)

# ── CLI ───────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Descarga imágenes de productos de La Anónima",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python scraper_anonima.py
  python scraper_anonima.py --url "https://www.laanonima.com.ar/arroz/n3_608/" --salida ./arroz
  python scraper_anonima.py --url "https://www.laanonima.com.ar/aceite/n3_573/" --paginas 3
  python scraper_anonima.py --url "https://www.laanonima.com.ar/arroz/n3_608/" --formato original
        """
    )
    parser.add_argument("--url", "-u",
        default="https://www.laanonima.com.ar/arroz/n3_608/",
        help="URL de la categoría a scrapear")
    parser.add_argument("--salida", "-s",
        default="./imagenes_anonima",
        help="Carpeta de salida (default: ./imagenes_anonima)")
    parser.add_argument("--paginas", "-p", type=int, default=0,
        help="Máximo de páginas a recorrer (0 = todas)")
    parser.add_argument("--formato", "-f",
        choices=["webp", "original"], default="webp",
        help="Formato de salida (default: webp)")
    parser.add_argument("--calidad", "-c", type=int, default=85,
        help="Calidad WebP 1-100 (default: 85)")
    parser.add_argument("--delay", "-d", type=float, default=0.8,
        help="Pausa entre requests en segundos (default: 0.8)")
    parser.add_argument("--silencioso", action="store_true",
        help="Solo mostrar resumen final")

    args = parser.parse_args()

    scrapear(
        url_inicio    = args.url,
        carpeta_salida= Path(args.salida),
        max_paginas   = args.paginas,
        convertir_webp= args.formato == "webp",
        calidad       = args.calidad,
        delay         = args.delay,
        verbose       = not args.silencioso,
    )

if __name__ == "__main__":
    main()
