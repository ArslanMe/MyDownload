"""El paquete del Descargador.

__version__ es la versión del PROGRAMA. Con ella el programa sabe si hay una más nueva en
GitHub (ver actualizacion_programa.py). Antes de publicar una Release hay que subir este
número y usar el mismo en la etiqueta: versión "0.3.0" -> etiqueta "v0.3.0". Si no
coinciden, GitHub Actions se niega a publicar (ver .github/workflows/construir-exe.yml).

Se usa el formato "semántico" MAYOR.MENOR.PARCHE: el PARCHE sube con arreglos, el MENOR
con funciones nuevas y el MAYOR con cambios grandes.
"""
__version__ = "0.3.0"
__autor__ = "Raudel Camacho"
__licencia__ = "MIT"
__anio__ = "2026"
