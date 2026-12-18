# ══════════════════════════════════════════════════════════
#  EJECUTOR MAESTRO - VEA  (todos los scrapers en secuencia)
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
CARPETA_SCRIPTS = r"D:/python/scrapling/carrefour_scrapling"

# Pausa MÍNIMA y MÁXIMA entre scripts (en segundos)
# Random para parecer más humano y no saturar el servidor
PAUSA_MIN = 45    # 45 segundos mínimo
PAUSA_MAX = 90    # 90 segundos máximo

# Lista de scripts en orden de ejecución
SCRIPTS = [
    
    "carrefour_aceites_corto.py",
    "carrefour_aguas_corto.py",
    "carrefour_arroz_corto.py",
    "carrefour_carnevacuna_corto.py",
    "carrefour_cervezas_corto.py",
    "carrefour_fernet_corto.py",
    "carrefour_gaseosas_corto.py",
    "carrefour_hamburguesas_corto.py",
    "carrefour_harinas_corto.py",
    "carrefour_isotonicas_corto.py",
    "carrefour_jugos_corto.py",
    "carrefour_leches_corto.py",
    "carrefour_panales_corto.py",
    "carrefour_pollos_corto.py",
    "carrefour_quesos_corto.py",
    "carrefour_snacks_corto.py",
    "carrefour_yogur_corto.py",
    "carrefour_cereales.py",
    "carrefour_mascotas_gatos.py",
    "carrefour_mascotas_perros.py",
    "carrefour_sal.py",
    "carrefour_fiambres.py",
    "carrefour_papeles.py",
    "carrefour_limpieza.py",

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