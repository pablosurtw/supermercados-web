# ══════════════════════════════════════════════════════════
#  EJECUTOR MAESTRO - LA ANONIMA  (todos los scrapers en secuencia)
#  Corre un script, espera, corre el siguiente...
#  Sin saturar el servidor de VEA
# ══════════════════════════════════════════════════════════

import subprocess
import time
import datetime
import random
import sys
import os

# ──────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────

# Carpeta donde están los scripts (ajustá si es necesario)
CARPETA_SCRIPTS = r"D:/python/scrapling/lanonima_scrapling"

# Pausa MÍNIMA y MÁXIMA entre scripts (en segundos)
# Random para parecer más humano y no saturar el servidor
PAUSA_MIN = 45    # 45 segundos mínimo
PAUSA_MAX = 90    # 90 segundos máximo

# Lista de scripts en orden de ejecución
SCRIPTS = [
    
    "anonima_aceites_corto.py",
    "anonima_mascotas_perros.py",
    "anonima_arroz_corto.py",
    "anonima_aguas_singas_corto.py",
    "anonima_alimentacion_bebe.py",
    "anonima_alimentos_gatos.py",
    "anonima_carne_vacuna_corto.py",
    "anonima_cervezas_corto.py",
    "anonima_fernet_aperitivos_corto.py",
    "anonima_frutas_congeladas_corto.py",
    "anonima_gaseosas_diet_corto.py",
    "anonima_hamburguesas_corto.py",
    "anonima_isotonicas_corto.py",
    "anonima_leches_corto.py",
    "anonima_pollos_corto.py",
    "anonima_quesos_corto.py",
    "anonima_sintacc_corto.py",
    "anonima_panales.py",
    "anonima_cereales_corto.py",
    "anonima_sal.py",
    "anonima_fiambres.py",
    "anonima_papeles.py",
    "anonima_limpieza.py",
    "anonima_harinas_trigo_corto.py",


    

]

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

def log(msg: str):
    hora = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{hora}] {msg}")

def barra_progreso(segundos: int):
    """Muestra cuenta regresiva visual mientras espera."""
    for restante in range(segundos, 0, -1):
        sys.stdout.write(f"\r  ⏳ Próximo script en {restante:3d} segundos...  ")
        sys.stdout.flush()
        time.sleep(1)
    sys.stdout.write("\r" + " " * 50 + "\r")  # limpiar línea
    sys.stdout.flush()

# ──────────────────────────────────────────────
# EJECUCIÓN
# ──────────────────────────────────────────────

inicio_total = datetime.datetime.now()
resultados   = []   # (script, éxito/error, duración)

log("=" * 60)
log(f"INICIO - Ejecutor maestro VEA")
log(f"Scripts a ejecutar : {len(SCRIPTS)}")
log(f"Pausa entre scripts: {PAUSA_MIN}-{PAUSA_MAX} segundos")
log("=" * 60)

for idx, script in enumerate(SCRIPTS, 1):
    ruta_script = os.path.join(CARPETA_SCRIPTS, script)

    log(f"\n[{idx}/{len(SCRIPTS)}] ▶ Ejecutando: {script}")

    # Verificar que el archivo existe
    if not os.path.exists(ruta_script):
        log(f"  ❌ Archivo no encontrado: {ruta_script}")
        resultados.append((script, "❌ No encontrado", 0))
        continue

    inicio = time.time()

    try:
        # Ejecutar el script con el mismo Python que está corriendo este script
        resultado = subprocess.run(
            [sys.executable, ruta_script],
            capture_output=False,   # Muestra output en tiempo real
            text=True,
            cwd=CARPETA_SCRIPTS     # Directorio de trabajo = carpeta de scripts
        )

        duracion = round(time.time() - inicio)

        if resultado.returncode == 0:
            log(f"  ✓ Completado en {duracion}s")
            resultados.append((script, "✓ OK", duracion))
        else:
            log(f"  ⚠ Terminó con error (código {resultado.returncode}) en {duracion}s")
            resultados.append((script, f"⚠ Error código {resultado.returncode}", duracion))

    except Exception as e:
        duracion = round(time.time() - inicio)
        log(f"  ❌ Excepción: {e}")
        resultados.append((script, f"❌ {e}", duracion))

    # Pausa entre scripts (excepto después del último)
    if idx < len(SCRIPTS):
        pausa = random.randint(PAUSA_MIN, PAUSA_MAX)
        log(f"  💤 Pausa de {pausa}s antes del siguiente...")
        barra_progreso(pausa)

# ──────────────────────────────────────────────
# RESUMEN FINAL
# ──────────────────────────────────────────────
duracion_total = datetime.datetime.now() - inicio_total
minutos        = int(duracion_total.total_seconds() // 60)
segundos       = int(duracion_total.total_seconds() % 60)

print()
log("=" * 60)
log(f"RESUMEN FINAL")
log("=" * 60)

ok      = sum(1 for _, estado, _ in resultados if estado.startswith("✓"))
errores = len(resultados) - ok

for script, estado, dur in resultados:
    log(f"  {estado:<25} {script:<40} ({dur}s)")

log("-" * 60)
log(f"  Exitosos : {ok}/{len(SCRIPTS)}")
log(f"  Errores  : {errores}/{len(SCRIPTS)}")
log(f"  Duración : {minutos}m {segundos}s")
log("=" * 60)