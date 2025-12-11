import time
import random
import pandas as pd
from urllib.parse import urljoin, urlparse, parse_qs, unquote
from bs4 import BeautifulSoup as bs
import undetected_chromedriver as uc
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
import re
import json
import os

# --- FUNCIONES DE EXTRACCIÓN OPTIMIZADAS ---

def obtener_miniaturas_galeria(browser):
    """
    Obtiene TODAS las miniaturas de la galería principal, FILTRANDO videos.
    """
    try:
        # Selectores ajustados para evitar videos y elementos ocultos
        selectores_miniaturas = [
            'li.imageThumbnail',  # Específico para imágenes
            'li[class*="imageThumbnail"]',
            '#altImages li.item:not(.videoThumbnail)', # Excluir videos explícitamente
            '.a-button-thumbnail:not(.a-button-toggle)' 
        ]
        
        miniaturas = []
        elementos_vistos = set()

        for selector in selectores_miniaturas:
            elementos = browser.find_elements(By.CSS_SELECTOR, selector)
            for elem in elementos:
                try:
                    # Verificar si es visible y NO es un video
                    clases = elem.get_attribute("class") or ""
                    if elem.is_displayed() and "videoThumbnail" not in clases and "aok-hidden" not in clases:
                        
                        # Intentar encontrar el input/button clicable dentro
                        clicable = elem
                        try:
                            btn = elem.find_element(By.CSS_SELECTOR, "input, button, .a-button-input")
                            if btn: clicable = btn
                        except:
                            pass

                        # Evitar duplicados por posición en pantalla
                        identificador = f"{elem.location['x']}-{elem.location['y']}"
                        if identificador not in elementos_vistos:
                            miniaturas.append(clicable)
                            elementos_vistos.add(identificador)
                except:
                    continue
        
        return miniaturas
        
    except Exception as e:
        print(f"    Error obteniendo miniaturas: {str(e)}")
        return []

def extraer_imagen_principal_actual(browser):
    """
    Extrae la URL de la imagen principal buscando la resolución máxima real
    leyendo el JSON de Amazon data-a-dynamic-image.
    """
    try:
        img_element = None
        # Buscamos la imagen principal visible
        try:
            img_element = browser.find_element(By.CSS_SELECTOR, "#landingImage, #main-image-container img.a-dynamic-image, #imgTagWrapperId img")
        except:
            pass

        if not img_element:
            return None

        # 1. Prioridad ABSOLUTA: Parsear el JSON de data-a-dynamic-image
        dynamic_data = img_element.get_attribute('data-a-dynamic-image')
        if dynamic_data:
            try:
                data = json.loads(dynamic_data)
                max_pixels = 0
                best_url = None
                
                for url, dim in data.items():
                    # dim es [ancho, alto], calculamos pixeles totales
                    pixels = dim[0] * dim[1]
                    if pixels > max_pixels:
                        max_pixels = pixels
                        best_url = url
                
                if best_url:
                    return best_url
            except:
                pass

        # 2. Segunda Prioridad: data-old-hires
        old_hires = img_element.get_attribute('data-old-hires')
        if old_hires and "http" in old_hires:
            return old_hires

        # 3. Fallback: src limpio de modificaciones
        src = img_element.get_attribute('src')
        if src:
            # Intentar quitar los sufijos de tamaño de Amazon (ej: ._AC_SX679_)
            clean_src = re.sub(r'\._AC_.*?\.', '.', src)
            return clean_src

    except Exception as e:
        print(f"    Error extrayendo imagen principal: {str(e)}")
    
    return None

def procesar_galeria_principal(browser, nombre_variante):
    """
    Navega por la galería y extrae imágenes evitando errores de referencia (StaleElement).
    """
    imagenes_capturadas = []
    urls_vistas = set()

    try:
        miniaturas = obtener_miniaturas_galeria(browser)
        print(f"      [{nombre_variante}] {len(miniaturas)} imágenes detectadas en galería")

        # 1. Capturar la primera imagen que ya está cargada
        img_inicial = extraer_imagen_principal_actual(browser)
        if img_inicial:
            imagenes_capturadas.append(img_inicial)
            urls_vistas.add(img_inicial)

        # 2. Si hay galería, navegar por ella
        if len(miniaturas) > 1:
            # Usamos range para poder re-buscar elementos en cada vuelta
            for i in range(len(miniaturas)):
                try:
                    # RE-CONSULTAR miniaturas para evitar "Stale Element Reference"
                    minis_actuales = obtener_miniaturas_galeria(browser)
                    
                    if i >= len(minis_actuales): 
                        break
                    
                    miniatura = minis_actuales[i]
                    
                    # Scroll suave
                    browser.execute_script("arguments[0].scrollIntoView({block: 'center'});", miniatura)
                    time.sleep(0.5)

                    # Intentar Hover + Click
                    try:
                        actions = ActionChains(browser)
                        actions.move_to_element(miniatura).click().perform()
                    except:
                        browser.execute_script("arguments[0].click();", miniatura)
                    
                    time.sleep(1.5) # Espera carga alta resolución

                    url_imagen = extraer_imagen_principal_actual(browser)
                    if url_imagen and url_imagen not in urls_vistas:
                        imagenes_capturadas.append(url_imagen)
                        urls_vistas.add(url_imagen)
                        print(f"        [{nombre_variante}] Foto {i+1} capturada OK")
                    
                except Exception as e:
                    continue

    except Exception as e:
        print(f"    [{nombre_variante}] Error en galería: {str(e)}")

    return imagenes_capturadas

def encontrar_variantes_reales(browser):
    """
    Encuentra variantes (colores, estilos) soportando:
    1. Botones estándar
    2. Imágenes clicables (ropa/zapatos)
    3. Elementos de lista 'li' interactivos
    """
    print("  Buscando variantes reales...")
    
    # Palabras clave a ignorar
    textos_ignorar = [
        'select', 'size', 'chart', 'guide', 'tabla', 'talla', 
        'guía', 'unavailable', 'agotado', 'out of stock'
    ]
    
    variantes_reales = []
    nombres_vistos = set()
    
    # Selectores específicos de Amazon para variantes (Color, Estilo, Patrón)
    # Excluimos explícitamente Size (Talla) a veces porque no siempre cambia la foto, 
    # pero para ropa a veces sí cambia el modelo. Lo incluimos con precaución.
    selectores_contenedores = [
        '#variation_color_name li',
        '#variation_style_name li',
        '#variation_pattern_name li',
        '#variation_size_name li',  # A veces cambiar talla cambia vendedor/foto
        '.swatchAvailable',
        'li[data-csa-c-type="widget"]' # Nuevo formato Amazon
    ]
    
    for selector in selectores_contenedores:
        elementos = browser.find_elements(By.CSS_SELECTOR, selector)
        
        for elem in elementos:
            try:
                if not elem.is_displayed():
                    continue
                
                # Intentar obtener el nombre/valor de la variante
                texto_variante = ""
                
                # 1. Buscar imagen con alt (común en colores)
                try:
                    imgs = elem.find_elements(By.CSS_SELECTOR, "img")
                    if imgs:
                        texto_variante = imgs[0].get_attribute("alt")
                except: pass
                
                # 2. Si no hay imagen, buscar texto directo
                if not texto_variante:
                    texto_variante = elem.text.strip()
                
                # 3. Limpieza y validación
                if texto_variante:
                    texto_variante = texto_variante.strip()
                    # Limpiar prefijos comunes como "Seleccionar "
                    
                    if (len(texto_variante) > 1 and 
                        len(texto_variante) < 50 and 
                        texto_variante.lower() not in textos_ignorar and
                        texto_variante not in nombres_vistos):
                        
                        # Determinar el elemento exacto para hacer clic
                        elemento_clicable = elem
                        # Si hay un botón o input dentro, preferimos eso
                        try:
                            btn = elem.find_element(By.CSS_SELECTOR, "button, input, a")
                            if btn: elemento_clicable = btn
                        except: pass
                        
                        variantes_reales.append({
                            'elemento': elemento_clicable,
                            'texto': texto_variante,
                            'origen': selector
                        })
                        nombres_vistos.add(texto_variante)
            except Exception as e:
                continue

    # Filtrar variantes que parezcan ser solo etiquetas de encabezado
    variantes_filtradas = [v for v in variantes_reales if "nombre" not in v['texto'].lower() and "color" != v['texto'].lower()]
    
    print(f"  Encontradas {len(variantes_filtradas)} variantes interactivas.")
    for v in variantes_filtradas:
        print(f"    -> Detectada: {v['texto']}")
        
    return variantes_filtradas

def capturar_imagenes_galeria_principal(browser, url):
    """Captura imágenes navegando por variantes y galería"""
    print("  Iniciando captura de imágenes...")
    todas_imagenes = {}
    
    # 1. Cargar página
    browser.get(url)
    time.sleep(4)
    
    # 2. Capturar imágenes del producto cargado por defecto
    imagenes_principales = procesar_galeria_principal(browser, "principal")
    todas_imagenes['principal'] = imagenes_principales
    
    # 3. Buscar variantes clicables
    variantes_reales = encontrar_variantes_reales(browser)
    
    if len(variantes_reales) > 0:
        for idx, variante in enumerate(variantes_reales):
            try:
                print(f"  --> Clickeando variante {idx + 1}/{len(variantes_reales)}: {variante['texto']}")
                
                # Intentar clic robusto
                try:
                    # Scroll al elemento
                    browser.execute_script("arguments[0].scrollIntoView({block: 'center'});", variante['elemento'])
                    time.sleep(0.5)
                    # Click JS
                    browser.execute_script("arguments[0].click();", variante['elemento'])
                except:
                    # Fallback click nativo
                    variante['elemento'].click()
                    
                time.sleep(3)  # Esperar carga AJAX de Amazon
                
                # Capturar galería de esta variante
                imagenes_variante = procesar_galeria_principal(browser, f"variante_{variante['texto']}")
                
                if imagenes_variante:
                    todas_imagenes[f"variante_{variante['texto']}"] = imagenes_variante
                else:
                    todas_imagenes[f"variante_{variante['texto']}"] = imagenes_principales
                        
            except Exception as e:
                print(f"  Error variante {variante['texto']}: {str(e)}")
                continue
    
    return todas_imagenes


# --- LOGICA PRINCIPAL DEL SCRIPT ---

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
    browser.set_page_load_timeout(30)

    def safe_get(url, max_retries=3):
        for attempt in range(max_retries):
            try:
                browser.get(url)
                time.sleep(random.uniform(2, 5))
                if "Robot Check" in browser.page_source:
                    raise Exception("Detected as bot")
                return True
            except Exception as e:
                print(f"Intento {attempt + 1} fallido: {str(e)}")
                if attempt < max_retries - 1:
                    wait_time = random.uniform(5, 15)
                    time.sleep(wait_time)
                    browser.delete_all_cookies()
                else:
                    return False
        return False

    def extract_product_data(soup):
        products = []
        items = soup.find_all(attrs={"role": "listitem"})
        for item in items:
            product_data = {"url": None, "price": 1500.00}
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
            if product_data["url"]:
                products.append(product_data)
        return products

    # --- BUCLE DE PAGINACIÓN ---
    all_products = []
    page = 1
    base_url = url_search

    while page <= max_pages:
        intentos = 0
        while intentos < 3:
            if safe_get(base_url):
                break
            else:
                intentos += 1
                print(f"Error al cargar página {page}. Reintentando... ({intentos}/3)")
                time.sleep(random.uniform(4, 8))

        if intentos == 3:
            print(f"No se logró cargar la página {page}. Abortando.")
            break

        time.sleep(random.uniform(3, 7))
        if "Ingresa los caracteres que veas a continuación" in browser.page_source:
            input("CAPTCHA detectado. Resuélvelo y presiona Enter...")
            browser.refresh()
            time.sleep(5)

        soup = bs(browser.page_source, 'html.parser')
        products = extract_product_data(soup)
        print(f"Productos encontrados: {len(products)} - Página: {page}")
        all_products.extend(products)

        next_page_link = soup.select_one('a.s-pagination-next')
        if next_page_link and "href" in next_page_link.attrs and not next_page_link.has_attr('aria-disabled'):
            base_url = urljoin(url_base, next_page_link["href"])
            page += 1
            time.sleep(random.uniform(5, 10))
        else:
            print("No hay más páginas disponibles.")
            break

    # --- PROCESAMIENTO DE PRODUCTOS ---
    seen_urls = set()
    unique_products = []
    for product in all_products:
        if product["url"] not in seen_urls:
            seen_urls.add(product["url"])
            unique_products.append(product)

    print(f"\nTotal de productos únicos a procesar: {len(unique_products)}")
    
    def extraer_variantes_con_precio(soup):
        # Esta función extrae la info "estática" para el CSV, 
        # independientemente de la navegación visual de Selenium
        variantes = []
        contenedores = []
        contenedores.extend(soup.find_all('div', id='twister-plus-inline-twister'))
        contenedores.extend(soup.find_all('div', id=re.compile(r'twisterContainer|variation-container')))
        if not contenedores:
            contenedores.extend(soup.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
        else:
            nuevos = []
            for c in contenedores:
                nuevos.extend(c.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
            contenedores = nuevos

        for contenedor in contenedores:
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

            items = contenedor.find_all('li', attrs={'data-asin': True})
            for item in items:
                asin = item.get('data-asin', '').strip()
                nombre_tag = item.find('span', class_=re.compile(r'swatch-title-text'))
                if not nombre_tag:
                     # Fallback para imgs
                     img = item.find('img')
                     nombre = img.get('alt') if img else None
                else:
                    nombre = nombre_tag.get_text(strip=True)
                
                price = 0.0
                price_container = item.find('div', id='apex_price')
                if price_container:
                    precio_span = price_container.find('span', class_='a-price')
                    if precio_span:
                        price_text = precio_span.get_text(strip=True)
                        price_text = re.sub(r'[^\d.,]', '', price_text)
                        try:
                            price = float(price_text.replace(',', '').replace('$', ''))
                        except:
                            price = 0.0
                if nombre:
                    variantes.append({"atributo": atributo_nombre, "valor": nombre, "asin": asin, "price": price})
        return variantes

    def extraer_slug_asin(url):
        path = urlparse(url).path.strip("/")
        partes = path.split("/")
        asin, slug = None, None
        if "dp" in partes:
            idx = partes.index("dp")
            if idx + 1 < len(partes): asin = partes[idx + 1]
            if idx > 0: slug = partes[idx - 1]
        elif "product" in partes:
            idx = partes.index("product")
            if idx + 1 < len(partes): asin = partes[idx + 1]
        return slug, asin
   
    def buscar_marca_completa(soup):
        claves = ['marca', 'fabricante', 'brand']
        candidatos = soup.find_all(attrs={"role": "presentation"})
        for tag in candidatos:
            texto = tag.get_text(" ", strip=True).lower()
            if any(clave in texto for clave in claves):
                hermano = tag.find_next_sibling()
                if hermano: return hermano.get_text(" ", strip=True)
        for tabla in soup.find_all('table'):
            for fila in tabla.find_all('tr'):
                celdas = fila.find_all(['td', 'th'])
                if len(celdas) >= 2:
                    if any(c in celdas[0].get_text(strip=True).lower() for c in claves):
                        return celdas[1].get_text(strip=True)
        return None

    def parsear_products(url, price):
        if browser.current_url != url:
            browser.get(url)
            time.sleep(random.randint(3, 5))
        
        soup = bs(browser.page_source, 'lxml')
        title = soup.find('span', id='productTitle').get_text(strip=True) if soup.find('span', id='productTitle') else 'Sin título'
        
        categoria, subcategoria = 'Sin categoría', 'Sin subcategoría'
        # Intento de extraer categoría (simplificado)
        cat_node = soup.find('a', class_='a-link-normal a-color-tertiary')
        if cat_node: categoria = cat_node.get_text(strip=True)
        
        descripcion = None
        tag = soup.find(id='productDescription')
        if tag: descripcion = tag.get_text(strip=True)
        if not descripcion:
            feature = soup.find(id="feature-bullets")
            if feature:
                lis = feature.find_all("li")
                if lis: descripcion = " ".join(li.get_text(strip=True) for li in lis)

        detalles_html = None
        descripcion_html = f'<p>{descripcion}</p>' if descripcion else None
        
        slug, asin = extraer_slug_asin(url)
        marca = buscar_marca_completa(soup)
        variantes = extraer_variantes_con_precio(soup)
        
        # 2. CAPTURA ROBUSTA DE IMÁGENES CON LA NUEVA LÓGICA DE VARIANTES
        resultado_imagenes = capturar_imagenes_galeria_principal(browser, url)
        
        # 3. Construir DataFrames
        base_data = {
            'ID': asin, 'Name': title, 'Description': descripcion_html, 'Slug': slug,
            'URL': url, 'SKU': asin, 'Categories': f"{categoria}, {subcategoria}",
            'Status':'published', 'Is Featured': 'VERDADERO', 'Brand':marca,
            'Price': price, 'Stock Status':'in_stock', 'Product Type':'physical', 'Vendor':'Amazon'
        }
        
        productos = pd.DataFrame()
        productos_v = pd.DataFrame()
        
        if variantes:
            products_v_data = []
            for v in variantes:
                variant_data = base_data.copy()
                variant_data['Product Attributes'] = f"{v['atributo']}: {v['valor']}"
                variant_data['Price Variation'] = v['price'] if v['price'] else 0
                variant_data['Import Type'] = 'variation'
                
                # Buscar imágenes específicas de la variante
                # Se busca por coincidencia parcial en el texto de la variante
                clave_variante = v['valor'].lower()
                
                imgs_encontradas = []
                
                # Buscamos en las claves del diccionario de imágenes (que son "variante_Blanco", etc.)
                for k, val in resultado_imagenes.items():
                    if clave_variante in k.lower() or k.lower() in clave_variante:
                        imgs_encontradas = val
                        break
                
                if not imgs_encontradas:
                    imgs_encontradas = resultado_imagenes.get('principal', [])

                variant_data['Image'] = imgs_encontradas[0] if imgs_encontradas else None
                variant_data['Images'] = ",".join(imgs_encontradas) if imgs_encontradas else None
                products_v_data.append(variant_data)
            
            productos_v = pd.DataFrame(products_v_data)
        else:
            products_sv_data = []
            s_variant_data = base_data.copy()
            s_variant_data['Import Type'] = 'product'
            imgs = resultado_imagenes.get('principal', [])
            s_variant_data['Image'] = imgs[0] if imgs else None
            s_variant_data['Images'] = ",".join(imgs) if imgs else None
            products_sv_data.append(s_variant_data)
            productos = pd.DataFrame(products_sv_data)

        return productos, productos_v

    # --- EJECUCIÓN DEL BUCLE DE PRODUCTOS ---
    df_products = pd.DataFrame()
    df_products_v = pd.DataFrame()

    for i, product in enumerate(unique_products, 1):  
        print(f"\n--- Procesando producto {i}/{len(unique_products)} ---")
        print(f"URL: {product['url']}")
        try:
            prod, prod_v = parsear_products(product['url'], product['price'])
            if not prod.empty: df_products = pd.concat([df_products, prod], ignore_index=True)
            if not prod_v.empty: df_products_v = pd.concat([df_products_v, prod_v], ignore_index=True)
        except Exception as e:
            print(f"ERROR FATAL procesando {product['url']}: {str(e)}")
        
        time.sleep(random.randint(2, 5))

    browser.quit()
    
    # --- GUARDADO ---
    while True:
        namefile_sin = input("Nombre archivo SIN variantes (sin extensión): ").strip()
        if namefile_sin: break
    while True:
        namefile_con = input("Nombre archivo CON variantes (sin extensión): ").strip()
        if namefile_con: break

    if not df_products.empty:
        df_products.to_csv(f'{namefile_sin}-cv.csv', index=False, sep=';', encoding='utf-16')
    if not df_products_v.empty:
        df_products_v.to_csv(f'{namefile_con}-cv.csv', index=False, sep=';', encoding='utf-16')

    # Conversión a Excel
    csv_files = []
    if os.path.exists(f"{namefile_sin}-cv.csv"): csv_files.append(f"{namefile_sin}-cv.csv")
    if os.path.exists(f"{namefile_con}-cv.csv"): csv_files.append(f"{namefile_con}-cv.csv")

    for archivo_csv in csv_files:
        try:
            archivo_xls = archivo_csv.replace("-cv.csv", ".xlsx")
            df = pd.read_csv(archivo_csv, sep=";", encoding="utf-16", engine="python")
            df.to_excel(archivo_xls, index=False, engine="openpyxl", sheet_name="Propiedades")
            os.remove(archivo_csv)
        except Exception as e:
            print(f"Error convirtiendo a Excel {archivo_csv}: {e}")

    print("¡Proceso finalizado!")