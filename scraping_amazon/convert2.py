import pandas as pd

# Configuración importante para tu CSV
archivo_csv = "productos-cv.csv"  # Cambia esto por la ruta de tu archivo
archivo_xls = "sv_products.xls"   # Nombre del archivo de salida

# Leer el CSV con las características específicas de tu archivo
df = pd.read_csv(
    archivo_csv,
    sep=";",                   # Separador es punto y coma
    encoding="utf-16",          # Codificación (cámbialo a "latin1" si hay problemas con acentos)
    decimal=".",               # Decimales con punto (opcional)
    quotechar='"',             # Carácter para citas textuales
    engine="python"            # Motor para evitar warnings
)

# Guardar como XLS (formato Excel antiguo)
df.to_excel(
    archivo_xls,
    index=False,               # No incluir números de fila
    engine="openpyxl",         # Motor para XLS
    sheet_name="Propiedades"   # Nombre de la hoja
)

print(f"¡Conversión exitosa! Archivo guardado como: {archivo_xls}")