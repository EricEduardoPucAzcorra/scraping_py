import time
import random
import pandas as pd
from urllib.parse import urljoin, urlparse, parse_qs, unquote
from bs4 import BeautifulSoup as bs
import undetected_chromedriver as uc
import re
import json
import os

def safe_get(browser, url, max_retries=3):
    """Intentar cargar una URL con reintentos internos"""
    for attempt in range(max_retries):
        try:
            browser.get(url)
            time.sleep(random.uniform(2, 5))

            # Detectar antibots
            if "Robot Check" in browser.page_source:
                raise Exception("Detected as bot")

            return True

        except Exception as e:
            print(f"Intento {attempt + 1} fallido: {str(e)}")

            if attempt < max_retries - 1:
                wait_time = random.uniform(5, 15)
                print(f"Esperando {wait_time:.1f} segundos antes de reintentar...")
                time.sleep(wait_time)
                browser.delete_all_cookies()
            else:
                return False
    return False

def extract_product_data(soup, url_base):
    """Extrae data de productos de Amazon"""
    products = []
    items = soup.find_all(attrs={"role": "listitem"})

    for item in items:
        product_data = {"url": None, "price": 1500.00}

        # Extraer URL del producto
        a_tags = item.find_all("a", href=True)
        for a in a_tags:
            href = a["href"]

            if "click" not in href and "ref=sr_" in href:
                clean = urljoin(url_base, href.split("?")[0])
                product_data["url"] = clean
                break

            elif "click" in href and "url=" in href:
                parsed_url = urlparse(href)
                query_params = parse_qs(parsed_url.query)

                if "url" in query_params:
                    redirected_path = unquote(query_params["url"][0].split("?")[0])
                    full_url = urljoin(url_base, redirected_path)
                    product_data["url"] = full_url
                    break

            # Extraer precio
            price_whole = item.find("span", class_="a-price-whole")
            price_fraction = item.find("span", class_="a-price-fraction")

            if price_whole and price_fraction:
                try:
                    whole = price_whole.get_text().replace(",", "").replace(".", "").strip()
                    fraction = price_fraction.get_text().strip()
                    price = float(f"{whole}.{fraction}")
                    product_data["price"] = price
                except:
                    pass

        # Guardar producto válido
        if product_data["url"]:
            products.append(product_data)

    return products

def extraer_variantes_con_precio(soup):
    # El módulo 're' ya está importado globalmente
    variantes = []

    # Buscar contenedores principales
    contenedores = []
    contenedores.extend(soup.find_all('div', id='twister-plus-inline-twister'))
    contenedores.extend(soup.find_all('div', id=re.compile(r'twisterContainer|variation-container')))
    
    # Buscar filas de variantes si no hay contenedores principales, o dentro de ellos
    if not contenedores:
        contenedores_a_procesar = soup.find_all('div', class_=re.compile(r'inline-twister-row|variation-row'))
    else:
        contenedores_a_procesar = []
        for contenedor in contenedores:
            contenedores_a_procesar.extend(contenedor.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))

    # Procesar cada fila de variantes
    for contenedor in contenedores_a_procesar:
        atributo_nombre = ""

        heading = contenedor.find('div', class_='dimension-heading')
        if heading:
            atributo_nombre = heading.get_text(strip=True).replace('Toca para contraer.', '').replace(':', '').strip()

        if not atributo_nombre and contenedor.get('id'):
            id_parts = contenedor['id'].split('_')
            if len(id_parts) > 1:
                atributo_nombre = id_parts[-1].replace('-', ' ').title()

        if not atributo_nombre:
            atributo_nombre = "Variante"

        # Todas las <li> individuales que contienen variante
        items = contenedor.find_all('li', attrs={'data-asin': True})
        
        for item in items:
            asin = item.get('data-asin', '').strip()

            # EXTRAER NOMBRE DE LA VARIANTE
            nombre_tag = item.find('span', class_=re.compile(r'swatch-title-text'))
            if not nombre_tag:
                nombre = None
            else:
                nombre = nombre_tag.get_text(strip=True)

            # EXTRAER PRECIO DE LA VARIANTE (Intento 1: Precio dentro del item)
            price = 0.0
            price_container = item.find('div', id='apex_price')
            if not price_container:
                # Intento 2: Buscar en la estructura común de precio de swatch
                price_container = item.find('span', class_=re.compile(r'a-price|twisterSwatchPrice'))
            
            if price_container:
                precio_span = price_container.find('span', class_='a-price') or price_container
                if precio_span:
                    price_text = precio_span.get_text(strip=True)
                    price_text = re.sub(r'[^\d.,]', '', price_text)
                    try:
                        # Asegurar que solo hay un punto como separador decimal (e.g. MX$1,234.50 -> 1234.50)
                        if price_text.count('.') > 1:
                            # Eliminar comas y dejar el último punto
                            price_text = price_text.replace(',', '').replace('.', '', price_text.count('.') - 1)
                        elif price_text.count(',') == 1 and price_text.count('.') == 0:
                            # Tratar como separador decimal si solo hay coma
                            price_text = price_text.replace(',', '.')

                        price = float(price_text)
                    except:
                        price = 0.0

            if nombre:
                variantes.append({
                    "atributo": atributo_nombre,
                    "valor": nombre,
                    "asin": asin,
                    "price": price
                })

    return variantes

def extraer_slug_asin(url):
    # Los módulos 'urlparse' y 're' ya están importados globalmente
    path = urlparse(url).path.strip("/")
    partes = path.split("/")

    asin = None
    slug = None

    if "dp" in partes:
        idx = partes.index("dp")
        if idx + 1 < len(partes):
            asin = partes[idx + 1]
        if idx > 0:
            slug = partes[idx - 1]

    elif "product" in partes:
        idx = partes.index("product")
        if idx + 1 < len(partes):
            asin = partes[idx + 1]

    elif "aw" in partes and "d" in partes:
        try:
            idx = partes.index("d")
            asin = partes[idx + 1] if idx + 1 < len(partes) else None
        except ValueError:
            pass
        
    # Último recurso: buscar el ASIN al final del path o en el penúltimo segmento
    if not asin and partes and len(partes[-1]) == 10 and partes[-1].isalnum():
        asin = partes[-1]
    
    if not asin and len(partes) >= 2 and len(partes[-2]) == 10 and partes[-2].isalnum():
        asin = partes[-2]


    return slug, asin
   
def buscar_marca_completa(soup):
    # Claves en minúsculas para comparar
    claves = ['marca', 'fabricante', 'brand']

    # 1. Buscar cualquier elemento con role="presentation"
    candidatos = soup.find_all(attrs={"role": "presentation"})

    for tag in candidatos:
        texto = tag.get_text(" ", strip=True).lower()

        # Si contiene Marca / Fabricante / Brand
        if any(clave in texto for clave in claves):
            
            # <td> siguiente (valor)
            hermano = tag.find_next_sibling()
            if hermano:
                posible_valor = hermano.get_text(" ", strip=True)
                if posible_valor:
                    return posible_valor

            # Caso <tr>
            parent = tag.parent
            if parent.name == 'tr':
                celdas = parent.find_all(['td', 'th'])
                if len(celdas) >= 2:
                    return celdas[1].get_text(" ", strip=True)

    # 2. Fallback: buscar etiquetas clásicas
    etiquetas = soup.find_all(
        lambda el: el.name in ['span', 'td', 'th', 'b', 'strong']
        and any(c in el.get_text(strip=True).lower() for c in claves)
    )

    for e in etiquetas:
        hermano = e.find_next_sibling()
        if hermano and hermano.get_text(strip=True):
            return hermano.get_text(strip=True)

        parent = e.parent
        # Buscar el texto adyacente que no sea la clave (a veces es el mismo parent)
        textos = [t for t in parent.stripped_strings
                if t.lower() not in claves]
        if len(textos) > 1: # Si hay más de un string, el segundo suele ser el valor
             return textos[1]
        elif textos and parent.name != 'div': # Si es el único texto pero no es un div genérico
            return textos[0]

    # 3. Fallback en tablas
    for tabla in soup.find_all('table'):
        for fila in tabla.find_all('tr'):
            celdas = fila.find_all(['td', 'th'])
            if len(celdas) >= 2:
                texto1 = celdas[0].get_text(strip=True).lower()
                if any(c in texto1 for c in claves):
                    return celdas[1].get_text(strip=True)
    
    # 4. Buscar en tabla de especificaciones técnicas (techSpec_section_1)
    tabla_tech = soup.find("table", id="productDetails_techSpec_section_1")
    if tabla_tech:
        filas = tabla_tech.find_all("tr")
        for fila in filas:
            th = fila.find("th")
            td = fila.find("td")
            if not th or not td:
                continue
            titulo = th.get_text(strip=True).lower()
            valor = td.get_text(strip=True)

            if any(clave in titulo for clave in claves):
                return valor
    return None

def capturar_imagenes_galeria_directa(browser, nombre_variante):
    """
    Captura TODAS las imágenes navegando por las miniaturas de la galería principal,
    SIN abrir el modal. (SOLUCIÓN PEDIDA)
    """
    imagenes_capturadas = set()
    
    # Selectores robustos para la miniatura (La corrección final para el input de radio)
    selectores_miniaturas = [
        '#altImages ul li input[type="submit"]',        # MÁS FIABLE: apunta al input real del botón de radio
        '#altImages ul li.a-spacing-small span.a-button-toggle', # La estructura de botón wrapper
        '#altImages ul li.a-spacing-small .a-button-text',       # El span interno (fallback)
        '.imageThumb a'                                         # Vistas antiguas
    ]

    # Selectores para la imagen principal de gran tamaño
    selectores_imagen_principal = [
        '#landingImage',
        '#imgTagWrapperId img',
        '#main-image-container img'
    ]
    
    print(f"      [{nombre_variante}] Capturando imágenes de la galería principal...")

    try:
        # 1. CAPTURAR LA IMAGEN PRINCIPAL ACTIVA (la que se ve antes de hacer clic)
        img_principal_element = None
        for selector in selectores_imagen_principal:
            try:
                img_principal_element = browser.find_element("css selector", selector)
                # Asegurarse de que el elemento tenga un SRC
                if img_principal_element.is_displayed() and img_principal_element.get_attribute('src'):
                    break
            except:
                continue

        if img_principal_element:
            src_principal = img_principal_element.get_attribute('src')
            if src_principal:
                # Normalizar a alta resolución
                if '_SL1500_' not in src_principal:
                    # Intento más robusto de reemplazo
                    src_principal = re.sub(r'_[A-Z]{2}\d{2,4}_', '_SL1500_', src_principal)
                imagenes_capturadas.add(src_principal)
                print(f"        [{nombre_variante}] Imagen principal inicial capturada.")

        # 2. NAVEGAR por TODAS las miniaturas
        miniaturas_a_clic = []
        vistos = set()
        
        # Iterar sobre los selectores para encontrar todos los elementos que se pueden cliquear
        for selector in selectores_miniaturas:
            try:
                elementos = browser.find_elements("css selector", selector)
                for el in elementos:
                    # Usar el ASIN del padre <li> para evitar duplicados, si es posible.
                    try:
                        li_parent = el.find_element("xpath", "./ancestor::li[1]")
                        asin_variante = li_parent.get_attribute('data-asin')
                    except:
                        asin_variante = None
                        
                    identificador = asin_variante or el.get_attribute('id') or el.text
                    
                    # Evitar duplicados y asegurar que es visible
                    if identificador and identificador not in vistos and el.is_displayed():
                        # Evitar el elemento ya seleccionado por defecto (clase "selected" o "a-button-selected")
                        clases = el.get_attribute("class") or ""
                        
                        # Si es un INPUT, el padre <li> puede tener la clase 'a-button-selected'
                        if el.tag_name == 'input':
                            try:
                                if li_parent.get_attribute("class") and "a-button-selected" in li_parent.get_attribute("class"):
                                    continue
                            except:
                                pass

                        if "selected" not in clases and "a-button-selected" not in clases:
                            vistos.add(identificador)
                            miniaturas_a_clic.append(el)
            except Exception as e:
                continue
        
        print(f"        [{nombre_variante}] {len(miniaturas_a_clic)} miniaturas encontradas para clic.")

        # Hacer clic en CADA miniatura y capturar la imagen principal resultante
        for i, miniatura in enumerate(miniaturas_a_clic):
            try:
                # Usar JavaScript para hacer clic, es más robusto
                browser.execute_script("arguments[0].click();", miniatura)
                time.sleep(1.5) # Espera corta para que la imagen principal se actualice
                
                # Recapturar la imagen principal después del clic
                img_actual_element = None
                for selector in selectores_imagen_principal:
                    try:
                        img_actual_element = browser.find_element("css selector", selector)
                        if img_actual_element.is_displayed() and img_actual_element.get_attribute('src'):
                            break
                    except:
                        continue
                        
                if img_actual_element:
                    src_actual = img_actual_element.get_attribute('src')
                    if src_actual:
                        # Convertir a alta resolución
                        if '_SL1500_' not in src_actual:
                            src_actual = re.sub(r'_[A-Z]{2}\d{2,4}_', '_SL1500_', src_actual)
                        
                        if src_actual not in imagenes_capturadas:
                            imagenes_capturadas.add(src_actual)
                            
            except Exception as e:
                print(f"        [{nombre_variante}] Error al hacer clic en miniatura {i+1}: {str(e)}")
                continue
                
    except Exception as e:
        print(f"    [{nombre_variante}] Error general en la captura directa: {str(e)}")
    
    return imagenes_capturadas

def capturar_imagenes_interactivo(browser, url):
    """Navega por variantes y captura imágenes haciendo clic en miniaturas de la GALERÍA."""
    # NOTA: La página ya debe estar cargada por parsear_products
    todas_imagenes = set()
    
    # 1. BUSCAR VARIANTES (para clickearlas)
    selectores_variantes = [
        'li[data-asin] button',
        'li[data-asin] input[type="submit"]',
        '.swatchSelector button',
        '#variation_color_name li button',
        '.twisterSwatchItem button'
    ]
    
    botones_variantes = []
    vistos = set()
    
    for selector in selectores_variantes:
        try:
            elementos = browser.find_elements("css selector", selector)
            for el in elementos:
                # Intentar obtener el ASIN asociado (puede estar en el li padre)
                li_parent = el.find_element("xpath", "./ancestor::li[1]")
                asin_variante = li_parent.get_attribute('data-asin')

                if asin_variante and asin_variante not in vistos:
                    # Usar el elemento encontrado si es visible y no es la variante seleccionada
                    clases = el.get_attribute("class") or ""
                    if el.is_displayed() and el.is_enabled() and "a-button-selected" not in clases:
                        vistos.add(asin_variante)
                        botones_variantes.append(el)
        except Exception as e:
            continue

    print(f"  Encontradas {len(botones_variantes)} variantes únicas para procesar")
    
    # 2. PROCESAR PRODUCTO PRINCIPAL PRIMERO (el que está activo por defecto)
    print("  Iniciando captura interactiva por variantes (sin modal)...")
    imagenes_principales = capturar_imagenes_galeria_directa(browser, "principal")
    todas_imagenes.update(imagenes_principales)
    
    # 3. PROCESAR CADA VARIANTE
    if len(botones_variantes) > 0:
        # Limitar a un número razonable para evitar tiempos de espera excesivos
        for idx, boton_variante in enumerate(botones_variantes[:8]):
            try:
                print(f"  Procesando variante {idx + 1}/{len(botones_variantes)}...")
                
                # Hacer clic en la variante
                browser.execute_script("arguments[0].click();", boton_variante)
                time.sleep(random.uniform(3, 5)) 
                
                # Procesar imágenes de esta variante
                imagenes_variante = capturar_imagenes_galeria_directa(browser, f"variante_{idx+1}")
                
                # Agregar solo si hay imágenes nuevas
                nuevas_imagenes = imagenes_variante - todas_imagenes
                if nuevas_imagenes:
                    todas_imagenes.update(nuevas_imagenes)
                    print(f"    Variante {idx + 1}: {len(nuevas_imagenes)} imágenes NUEVAS capturadas")
                else:
                    print(f"    Variante {idx + 1}: 0 imágenes nuevas (todas repetidas)")
                        
            except Exception as e:
                print(f"  Error procesando variante {idx + 1}: {str(e)}")
                # Intentar recuperar volviendo a la página principal
                try:
                    browser.get(url)
                    time.sleep(3)
                except:
                    continue
    
    # 4. FILTRAR IMÁGENES FINALES (solo alta calidad)
    imagenes_finales = []
    for img_url in todas_imagenes:
        if (img_url and 
            not any(patron in img_url for patron in [
                '_AC_US40_', '_AC_SR38,50_', 'thumbnail', '_SS40_', 
                '_SX38_', '_SY50_', '_US100_', '_AC_US50_', '_US50_'
            ]) and
            any(calidad in img_url for calidad in ['_SL1500_', '_SL1000_', '_SL500_', 'fullscreen'])
        ):
            # Normalizar a _SL1500_ si es posible
            if '_SL' in img_url:
                img_url = re.sub(r'_SL\d+_\.jpg', '_SL1500_.jpg', img_url)
            elif 'AC_SY' in img_url or 'AC_SX' in img_url:
                img_url = img_url.replace('_AC_SY500', '_SL1500').replace('_AC_SX500', '_SL1500')
                
            imagenes_finales.append(img_url)
    
    # Eliminar duplicados finales
    return list(set(imagenes_finales))

def parsear_products(browser, url, price):
    # El módulo 're' ya está importado globalmente
    
    browser.get(url)
    time.sleep(random.randint(3, 5))
    
    # Obtener título y datos básicos
    soup = bs(browser.page_source, 'lxml')
    title = soup.find('span', id='productTitle').get_text(strip=True) if soup.find('span', id='productTitle') else 'Sin título'
    
    # Categorías
    categoria = 'Sin categoría'
    subcategoria = 'Sin subcategoría'

    ranking_section = soup.find('li', string=lambda t: t and 'Clasificación en los más vendidos de Amazon' in t)
    if not ranking_section:
        bullet_list = soup.find('ul', class_='a-unordered-list a-nostyle a-vertical a-spacing-none detail-bullet-list')
        if bullet_list:
            for li in bullet_list.find_all('li'):
                bold = li.find('span', class_='a-text-bold')
                if bold and 'Clasificación en los más vendidos de Amazon' in bold.text:
                    categoria_text = li.get_text(" ", strip=True)
                    match = re.search(r'en ([A-ZÁÉÍÓÚÑa-záéíóúñ ]+)', categoria_text)
                    if match:
                        categoria = match.group(1).strip()
                    sub_ul = li.find('ul')
                    if sub_ul:
                        sub_li = sub_ul.find('li')
                        if sub_li:
                            sub_link = sub_li.find('a')
                            if sub_link:
                                subcategoria = sub_link.get_text(strip=True)
                    break 

    # Obtener descripción
    descripcion = None
    tag = soup.find(id='productDescription')
    if tag:
        descripcion = tag.get_text(strip=True)
    
    if not descripcion:
        feature = soup.find(id="feature-bullets")
        if feature:
            lis = feature.find_all("li")
            if lis:
                descripcion = " ".join(li.get_text(strip=True) for li in lis)

    # Obtener detalles (feature-bullets o similar)
    detalles_html = None
    
    feature = soup.find(id="feature-bullets")
    if feature:
        lis = feature.find_all("li")
        detalles = [f"<li>{li.get_text(' ', strip=True)}</li>" for li in lis if li.get_text(strip=True)]
        if detalles:
            detalles_html = f"<ul>{''.join(detalles)}</ul>"
    
    # Preparar descripción HTML
    descripcion_html = f'<p>{descripcion}</p><p> </p>[marketplace-stores title="g" stores="1"][/marketplace-stores]<p> </p>' if descripcion else None
    
    # Obtener variantes
    variantes = extraer_variantes_con_precio(soup)
    
    # CAPTURAR IMÁGENES INTERACTIVAMENTE (Usa la función sin modal)
    print("  Iniciando captura interactiva por variantes (sin modal)...")
    imagenes_finales = capturar_imagenes_interactivo(browser, url)
    
    imagen_principal = imagenes_finales[0] if imagenes_finales else None
    imagenes_str = ",".join(imagenes_finales) if imagenes_finales else None
    
    slug, asin = extraer_slug_asin(url)
    marca = buscar_marca_completa(soup)
    
    # Preparar DataFrames
    base_data = {
        'ID': asin,
        'Name': title,
        'Description': descripcion_html,
        'Slug': slug,
        'URL': url,
        'SKU': asin,
        'Categories': f"{categoria}, {subcategoria}",
        'Status':'published',
        'Is Featured': 'VERDADERO',
        'Brand':marca,
        'Product Collections': '',
        'Labels': '',
        'Taxes': '',
        'Image': imagen_principal,
        'Images': imagenes_str,
        'Price': price,
        'Is Variation Default':'',
        'Stock Status':'in_stock',
        'With Storehouse Management':'',
        'Quantity':'',
        'Allow Checkout When Out Of Stock':'',
        'Sale Price':'',
        'Start Date Sale Price':'',
        'End Date Sale Price':'',
        'Weight':'',
        'Length':'',
        'Wide':'',
        'Height':'',
        'Cost Per Item':'',
        'Barcode':'',
        'Content':detalles_html,
        'Tags':'',
        'Generate License Code':'',
        'Minimum Order Quantity':'',
        'Maximum Order Quantity':'',
        'Product Type':'physical',
        'Vendor':'Amazon'
    }
    
    productos = pd.DataFrame()
    productos_v = pd.DataFrame()
    
    if variantes:
        # Si tiene variantes
        products_v_data = []
        for v in variantes:
            variant_data = base_data.copy()
            variant_data['Product Attributes'] = f"{v['atributo']}: {v['valor']}"
            variant_data['Price Variation'] = v['price'] if v['price'] and v['price'] > 0 else base_data['Price'] # Usar precio base si la variante no tiene precio específico
            variant_data['Import Type'] = 'variation'
            products_v_data.append(variant_data)
        
        # Producto principal (padre de las variantes)
        base_data['Product Attributes'] = ''
        base_data['Price'] = 0.00
        base_data['Import Type'] = 'product'
        products_v_data.insert(0, base_data)

        productos_v = pd.DataFrame(products_v_data)
        
    else:
        # Si no tiene variantes
        s_variant_data = base_data.copy()
        s_variant_data['Import Type'] = 'product'
        productos = pd.DataFrame([s_variant_data])
    
    print(f"  Total imágenes capturadas: {len(imagenes_finales)}")
    return productos, productos_v

if __name__ == "__main__":
    
    while True:
        url_search = input("Ingresa la URL base de Amazon (incluyendo paginación): ").strip()
        
        if url_search != "":
            break
        else:
            print("Debes ingresar una URL válida.\n")
            
    url_base = "https://www.amazon.com.mx"
    max_pages = input("Número máximo de páginas a scrapear (default 1): ").strip()
    max_pages = int(max_pages) if max_pages.isdigit() else 1

    browser = uc.Chrome()
    browser.set_page_load_timeout(60) # Aumentar timeout a 60s

    all_products = []
    page = 1
    base_url = url_search

    # --- FASE 1: SCRAPING DE LA LISTA DE PRODUCTOS ---
    while page <= max_pages:
        print(f"\nVisitando página {page} de {max_pages}...")

        # REINTENTOS para cargar la página
        intentos = 0
        while intentos < 3:
            if safe_get(browser, base_url):
                break
            else:
                intentos += 1
                print(f"Error al cargar página {page}. Reintentando... ({intentos}/3)")
                time.sleep(random.uniform(4, 8))

        # Si falla 3 veces → abortar scraping
        if intentos == 3:
            print(f"No se logró cargar la página {page} después de 3 intentos. Abortando scraping de lista.")
            break

        time.sleep(random.uniform(3, 7))

        # Detectar CAPTCHA
        if "Ingresa los caracteres que veas a continuación" in browser.page_source or "enter the characters you see below" in browser.page_source.lower():
            print("CAPTCHA detectado. Resuélvelo manualmente...")
            input("Presiona Enter después de resolverlo...")
            browser.refresh()
            time.sleep(5)

        # Procesar contenido HTML
        soup = bs(browser.page_source, 'html.parser')
        products = extract_product_data(soup, url_base)

        print(f"Productos encontrados en la página: {len(products)}")
        all_products.extend(products)

        # Buscar botón "Siguiente página"
        next_page_link = soup.select_one('a.s-pagination-next')

        if next_page_link and "href" in next_page_link.attrs and not next_page_link.has_attr('aria-disabled'):
            next_url_suffix = next_page_link["href"]
            base_url = urljoin(url_base, next_url_suffix)
            page += 1
            time.sleep(random.uniform(5, 10))
        else:
            print("No hay más páginas disponibles.")
            break
            
    # Cerrar navegador para abrir uno nuevo limpio para la fase 2
    browser.quit()

    # Eliminar URLs duplicadas
    seen_urls = set()
    unique_products = []

    for product in all_products:
        if product["url"] not in seen_urls:
            seen_urls.add(product["url"])
            unique_products.append(product)

    # Convertir a DataFrame solo para resumen
    urls_df = pd.DataFrame(unique_products)
    urls_df.columns = ['url', 'price']

    # Mostrar resumen
    print(f"\n--- Resumen de la Fase 1: Listado de Productos ---")
    print(f"Scraping completado. Total de páginas procesadas: {page - 1}")
    print(f"Total de productos únicos encontrados: {len(urls_df)}")
    print("----------------------------------------------------\n")

    # --- FASE 2: SCRAPING DE DETALLES DE CADA PRODUCTO ---
    # Reabrir navegador para la fase de detalle
    browser = uc.Chrome()
    browser.set_page_load_timeout(60)

    # DataFrames finales
    df_products = pd.DataFrame()  # Solo productos SIN variantes
    df_products_v = pd.DataFrame()  # Productos CON variantes (incluye padre)

    # Procesar cada URL
    for i, product in enumerate(unique_products, 1):  
        print(f"\nProcesando {i}/{len(unique_products)}: {product['url']}")
        
        try:
            productos, productos_v = parsear_products(browser, product['url'], product['price'])
            
            # Solo agregar si hay datos
            if not productos.empty:
                df_products = pd.concat([df_products, productos], ignore_index=True)
            
            if not productos_v.empty:
                df_products_v = pd.concat([df_products_v, productos_v], ignore_index=True)
            
        except Exception as e:
            print(f"Error al procesar {product['url']}: {str(e)}")
        
        time.sleep(random.randint(3, 6))

    # Cerrar el navegador al finalizar la fase 2
    browser.quit()
    
    # --- FASE 3: GUARDADO DE ARCHIVOS ---

    # Pedir nombre del archivo SIN variantes
    while True:
        namefile_sin_variantes = input("Nombre del archivo de productos SIN variantes (sin extensión): ").strip()
        
        if namefile_sin_variantes != "":
            break
        else:
            print("Debes ingresar un nombre válido.\n")


    # Pedir nombre del archivo CON variantes
    while True:
        namefile_con_variantes = input("Nombre del archivo de productos CON variantes (sin extensión): ").strip()
        
        if namefile_con_variantes != "":
            break
        else:
            print("Debes ingresar un nombre válido.\n")

    
    # 1. Guardar CSV (como paso intermedio para evitar problemas de encoding)
    df_products.to_csv(f'{namefile_sin_variantes}-cv.csv', index=False, sep=';', encoding='utf-16')
    df_products_v.to_csv(f'{namefile_con_variantes}-cv.csv', index=False, sep=';', encoding='utf-16')

    # 2. Crear lista SOLO con archivos realmente generados
    csv_files = []

    if os.path.exists(f"{namefile_sin_variantes}-cv.csv"):
        csv_files.append(f"{namefile_sin_variantes}-cv.csv")

    if os.path.exists(f"{namefile_con_variantes}-cv.csv"):
        csv_files.append(f"{namefile_con_variantes}-cv.csv")

    # 3. Convertir CSV → XLS
    for archivo_csv in csv_files:
        archivo_xls = archivo_csv.replace("-cv.csv", ".xls")

        df = pd.read_csv(
            archivo_csv,
            sep=";",
            encoding="utf-16",
            engine="python"
        )

        df.to_excel(
            archivo_xls,
            index=False,
            engine="openpyxl",
            sheet_name="Propiedades"
        )

    # 4. Borrar SOLO los CSV convertidos
    for archivo_csv in csv_files:
        os.remove(archivo_csv)

    print("\n¡Archivos generados correctamente!")