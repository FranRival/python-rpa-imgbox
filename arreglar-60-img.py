
import re
from pathlib import Path
from copy import copy
from openpyxl import load_workbook


# ==================================================
# CONFIGURACIÓN
# ==================================================

# 1. UBICACIÓN DEL ARCHIVO EXCEL ORIGINAL
INPUT_EXCEL = r"C:\Users\dell\Desktop\imagenes.xlsx"

# 2. UBICACIÓN Y NOMBRE DEL ARCHIVO EXCEL DE SALIDA
OUTPUT_EXCEL = r"C:\Users\dell\Desktop\resultado\imagenes_dividido.xlsx"

# Límite máximo de imágenes por fila
LIMITE_IMAGENES = 60


# ==================================================
# PATRONES HTML
# ==================================================

# Detecta figuras completas o imágenes individuales.
PATRON_BLOQUES = re.compile(
    r"<figure\b[^>]*>.*?</figure>|<img\b[^>]*>",
    re.IGNORECASE | re.DOTALL
)

PATRON_IMG = re.compile(
    r"<img\b",
    re.IGNORECASE
)


# ==================================================
# CONTAR IMÁGENES
# ==================================================

def contar_imagenes(html):

    if not isinstance(html, str):
        return 0

    return len(PATRON_IMG.findall(html))


# ==================================================
# DIVIDIR HTML EN BLOQUES DE 60 IMÁGENES
# ==================================================

def dividir_html(html, limite=60):

    if not isinstance(html, str):
        return [html]

    bloques = []
    contenido_actual = ""
    imagenes_actuales = 0
    posicion = 0

    coincidencias = list(PATRON_BLOQUES.finditer(html))

    for coincidencia in coincidencias:

        # Conservar el HTML que exista antes del bloque.
        fragmento_previo = html[posicion:coincidencia.start()]

        contenido_actual += fragmento_previo

        bloque = coincidencia.group(0)

        cantidad = contar_imagenes(bloque)

        # No dividir una figura individual.
        if cantidad > limite:

            raise ValueError(
                f"Una figura contiene {cantidad} imágenes. "
                "No es posible dividirla sin modificar su HTML."
            )

        # Si se supera el límite, crear otro bloque.
        if imagenes_actuales + cantidad > limite:

            if imagenes_actuales > 0:

                bloques.append(contenido_actual)

                contenido_actual = ""
                imagenes_actuales = 0

        contenido_actual += bloque

        imagenes_actuales += cantidad

        posicion = coincidencia.end()

    # Conservar todo el HTML restante.
    contenido_actual += html[posicion:]

    if contenido_actual or not bloques:

        bloques.append(contenido_actual)

    # Verificación de los bloques.
    for indice, bloque in enumerate(bloques):

        cantidad = contar_imagenes(bloque)

        if cantidad > limite:

            raise ValueError(
                f"El bloque {indice + 1} contiene "
                f"{cantidad} imágenes."
            )

    return bloques


# ==================================================
# COPIAR FORMATO DE FILAS
# ==================================================

def copiar_estilo(fila_origen, fila_destino, ws):

    for columna in range(1, ws.max_column + 1):

        origen = ws.cell(fila_origen, columna)
        destino = ws.cell(fila_destino, columna)

        if origen.has_style:

            destino._style = copy(origen._style)

        if origen.number_format:

            destino.number_format = origen.number_format

        if origen.alignment:

            destino.alignment = copy(origen.alignment)

        if origen.protection:

            destino.protection = copy(origen.protection)

        if origen.hyperlink:

            destino._hyperlink = copy(origen.hyperlink)

        if origen.comment:

            destino.comment = copy(origen.comment)

    # Copiar altura de fila.
    altura = ws.row_dimensions[fila_origen].height

    if altura is not None:

        ws.row_dimensions[fila_destino].height = altura


# ==================================================
# PROCESAR EXCEL
# ==================================================

def procesar_excel():

    archivo = Path(INPUT_EXCEL)
    salida = Path(OUTPUT_EXCEL)

    # Comprobar que exista el archivo original.
    if not archivo.exists():

        raise FileNotFoundError(
            f"No existe el archivo original:\n{archivo}"
        )

    # Evitar sobrescribir el archivo original.
    if archivo.resolve() == salida.resolve():

        raise ValueError(
            "El archivo de salida no puede ser el mismo "
            "que el archivo original."
        )

    # Crear carpeta de salida si no existe.
    salida.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Comprobar formato.
    if archivo.suffix.lower() not in [".xlsx", ".xlsm"]:

        raise ValueError(
            "El archivo debe ser .xlsx o .xlsm"
        )

    if salida.suffix.lower() != archivo.suffix.lower():

        raise ValueError(
            "El archivo de salida debe conservar "
            "la misma extensión que el original."
        )

    # Abrir Excel.
    es_macro = archivo.suffix.lower() == ".xlsm"

    wb = load_workbook(
        archivo,
        keep_vba=es_macro
    )

    # Trabajar sobre la hoja activa.
    ws = wb.active

    # Buscar encabezados.
    encabezados = {}

    for columna in range(1, ws.max_column + 1):

        valor = ws.cell(1, columna).value

        if valor:

            encabezados[str(valor).strip().lower()] = columna

    # Verificar columnas necesarias.
    for nombre in ["title", "content", "thumb"]:

        if nombre not in encabezados:

            raise ValueError(
                f"No se encontró la columna '{nombre}' "
                "en la primera fila."
            )

    col_title = encabezados["title"]
    col_content = encabezados["content"]
    col_thumb = encabezados["thumb"]

    # Variables de estadísticas.
    trabajos = []

    total_analizadas = 0
    total_imagenes = 0
    total_superiores = 0
    filas_nuevas = 0

    # ==================================================
    # PRIMERA PASADA: ANALIZAR TODAS LAS FILAS
    # ==================================================

    print("\nAnalizando contenido del Excel...\n")

    for fila in range(2, ws.max_row + 1):

        contenido = ws.cell(fila, col_content).value

        if not isinstance(contenido, str):

            continue

        cantidad = contar_imagenes(contenido)

        total_analizadas += 1

        total_imagenes += cantidad

        if cantidad > LIMITE_IMAGENES:

            partes = dividir_html(
                contenido,
                LIMITE_IMAGENES
            )

            # Verificar que no se pierdan imágenes.
            imagenes_divididas = sum(
                contar_imagenes(parte)
                for parte in partes
            )

            if imagenes_divididas != cantidad:

                raise ValueError(
                    f"Error de verificación en la fila {fila}."
                )

            total_superiores += 1

            trabajos.append({
                "fila": fila,
                "partes": partes
            })

            print(
                f"Fila {fila}: {cantidad} imágenes "
                f"-> {len(partes)} bloques"
            )

    # ==================================================
    # SEGUNDA PASADA: CREAR FILAS ADICIONALES
    # ==================================================

    # Procesar de abajo hacia arriba para no alterar
    # las posiciones de las filas pendientes.

    print("\nDividiendo contenido...\n")

    for trabajo in reversed(trabajos):

        fila = trabajo["fila"]

        partes = trabajo["partes"]

        # La fila original conserva las primeras 60 imágenes.
        ws.cell(
            fila,
            col_content
        ).value = partes[0]

        adicionales = len(partes) - 1

        if adicionales <= 0:

            continue

        # Insertar las filas necesarias.
        ws.insert_rows(
            fila + 1,
            adicionales
        )

        # Crear y completar filas nuevas.
        for indice in range(1, len(partes)):

            fila_nueva = fila + indice

            # Copiar todos los valores de la fila original.
            for columna in range(1, ws.max_column + 1):

                origen = ws.cell(fila, columna)

                destino = ws.cell(fila_nueva, columna)

                destino.value = origen.value

            # Copiar formato.
            copiar_estilo(
                fila,
                fila_nueva,
                ws
            )

            # Sustituir únicamente el contenido HTML.
            ws.cell(
                fila_nueva,
                col_content
            ).value = partes[indice]

            filas_nuevas += 1

    # ==================================================
    # GUARDAR RESULTADO
    # ==================================================

    wb.save(salida)

    wb.close()

    # ==================================================
    # REPORTE FINAL
    # ==================================================

    print("\n")
    print("=" * 50)
    print("          RESULTADOS DEL PROCESAMIENTO")
    print("=" * 50)

    print(f"\nArchivo original:")
    print(archivo)

    print(f"\nArchivo generado:")
    print(salida)

    print("\n" + "-" * 50)

    print(f"Entradas analizadas:       {total_analizadas}")

    print(f"Imágenes encontradas:      {total_imagenes}")

    print(f"Entradas con más de 60:    {total_superiores}")

    print(f"Filas nuevas creadas:      {filas_nuevas}")

    print(
        f"Total de filas adicionales: {filas_nuevas}"
    )

    print("-" * 50)

    print("\nPROCESO COMPLETADO CORRECTAMENTE")

    print("=" * 50)


# ==================================================
# EJECUCIÓN
# ==================================================

if __name__ == "__main__":

    try:

        procesar_excel()

    except Exception as error:

        print("\nERROR DURANTE EL PROCESAMIENTO:")
        print(error)

        raise
