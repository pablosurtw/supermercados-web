import os
import re

carpeta = r"D:/proyecto_supermercados_paginaweb/images/laanonima"

for nombre in os.listdir(carpeta):

    # Elimina los números iniciales y el primer "_"
    nuevo_nombre = re.sub(r'^\d+_', '', nombre)

    if nuevo_nombre != nombre:
        origen = os.path.join(carpeta, nombre)
        destino = os.path.join(carpeta, nuevo_nombre)
        os.rename(origen, destino)
        print(f"{nombre} -> {nuevo_nombre}")

print("Proceso finalizado.")