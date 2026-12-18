@echo off
cd /d "%~dp0"
echo Iniciando servidor local para SuperPrecios...
"C:\Users\pablo\AppData\Local\Programs\Python\Python314\python.exe" -c "import http.server, socketserver, webbrowser, threading; srv=http.server.ThreadingHTTPServer(('127.0.0.1', 8000), http.server.SimpleHTTPRequestHandler); print('Servidor listo en http://127.0.0.1:8000'); threading.Timer(0.5, lambda: webbrowser.open('http://127.0.0.1:8000')).start(); srv.serve_forever()"
if errorlevel 1 (
    echo.
    echo Error al iniciar en el puerto 8000. Probando con python del sistema...
    python -m http.server 8000
    pause
)
