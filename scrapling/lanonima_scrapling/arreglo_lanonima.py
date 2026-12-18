import json
import pandas as pd
from scrapling.fetchers import DynamicFetcher

URL = "https://www.laanonimaonline.com/aceites"

fetcher = DynamicFetcher(
    auto_match=False,
    headless=False,
    network_idle=False
)

print("Descargando página...")

page = fetcher.get(
    URL,
    timeout=90000
)

productos = []

scripts = page.css('script[type="application/ld+json"]')

print(f"Scripts JSON encontrados: {len(scripts)}")

for script in scripts:

    try:
        contenido = script.text

        if not contenido:
            continue

        data = json.loads(contenido)

        if isinstance(data, dict) and data.get("@type") == "ItemList":

            for item in data.get("itemListElement", []):

                producto = item.get("item", {})

                nombre = producto.get("name", "").strip()

                imagen = producto.get("image", "")

                precio = None

                offers = producto.get("offers", {})

                if isinstance(offers, dict):
                    precio = offers.get("price")

                if not nombre or precio is None:
                    continue

                productos.append({
                    "Producto": nombre,
                    "Precio": float(precio),
                    "Imagen": imagen
                })

    except Exception as e:
        print("Error leyendo JSON:", e)

print(f"Productos encontrados: {len(productos)}")

df = pd.DataFrame(productos)

df = df.sort_values("Precio")

df.to_excel(
    "productos_laanonima.xlsx",
    index=False
)

print("Archivo generado correctamente")