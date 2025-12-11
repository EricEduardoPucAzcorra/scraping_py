import time
import random
import pandas as pd
from urllib.parse import urljoin, urlparse, parse_qs, urlunparse
from bs4 import BeautifulSoup as bs, Tag
import undetected_chromedriver as uc
import re
import json
import os
import logging
from urllib.parse import urlparse
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains

# Configurar logging para mensajes informativos
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def safe_get(browser, url, max_retries=3):
    """Intenta cargar una URL con reintentos."""
    for attempt in range(max_retries):
        try:
            browser.get(url)
            time.sleep(random.uniform(2, 5))

            # Detectar antibots o errores comunes de carga en Etsy
            if "Something went wrong" in browser.page_source or "Robot Check" in browser.page_source:
                logging.warning(f"Error o posible bloqueo en intento {attempt + 1} para {url}")
                continue
            
            return True

        except Exception as e:
            logging.error(f"Error al cargar la página: {e}")
            time.sleep(random.uniform(5, 10))
    
    logging.error(f"Fallo al cargar la URL después de {max_retries} intentos: {url}")
    return False

# --------------------------------------------------------------------------------
# FUNCION DE SCRAPING ADAPTADA PARA ETSY
# --------------------------------------------------------------------------------

def scrape_page(html_content, url_base):
    """Extrae datos de productos de Etsy de la página de resultados de búsqueda."""
    soup = bs(html_content, "html.parser")
    products = []
    
    # Selector principal para cada tarjeta de producto
    product_items = soup.find_all("div", class_="v2-listing-card")

    logging.info(f"Encontrados {len(product_items)} productos en la página.")

    for item in product_items:
        product_data = {
            "title": None,
            "url": None,
            "image_url": None,
            "price": None,
            "rating": None,
            "review_count": None,
        }

        # 1. Extraer Título
        title_tag = item.find("h3", class_="v2-listing-card__title")
        if title_tag:
            product_data["title"] = title_tag.get_text().strip()

        # 2. Extraer URL
        link_tag = item.find("a", {"data-listing-link": True})
        if link_tag and 'href' in link_tag.attrs:
            product_data["url"] = link_tag['href'].split("?")[0] # URL limpia

        # 3. Extraer URL de Imagen
        img_tag = item.find("img", class_=lambda c: c and "listing-card-rounded-corners" in c)
        if img_tag:
            product_data["image_url"] = img_tag.get('data-preload-lp-src', img_tag.get('src'))

        # 4. Extraer Precio (Oferta o Precio normal)
        price_container = item.find("div", class_=lambda c: c and "n-listing-card__price" in c)
        if price_container:
            price_value_tag = price_container.find("span", class_="currency-value")
            if price_value_tag:
                try:
                    price_text = re.sub(r'[^\d.,]', '', price_value_tag.get_text()).replace(",", ".").strip()
                    product_data["price"] = float(price_text)
                except ValueError:
                    pass

        # 5. Extraer Rating y Cantidad de Reseñas
        rating_span = item.find("span", class_="wt-text-title-small", string=re.compile(r"^\s*\d\.\d\s*$"))
        if rating_span:
            try:
                product_data["rating"] = float(rating_span.get_text().strip())
                
                review_count_tag = rating_span.find_next("p", class_="wt-text-body-smaller")
                if review_count_tag:
                    review_text = review_count_tag.get_text().strip().replace("(", "").replace(")", "")
                    
                    if "mil" in review_text:
                        num_str = review_text.replace(",", ".").replace(" mil", "")
                        product_data["review_count"] = int(float(num_str) * 1000)
                    else:
                        review_count_clean = re.sub(r'[^\d]', '', review_text)
                        product_data["review_count"] = int(review_count_clean)
            except:
                pass

        # Guardar producto válido
        if product_data["url"] and product_data["title"]:
            products.append(product_data)

    return products

def capturar_imagenes_simple(browser):
    """Versión simple para capturar imágenes."""
    soup = bs(browser.page_source, 'html.parser')
    imagenes = []
    urls_vistas = set()
    
    # 1. Buscar imágenes con data-src-zoom-image (las mejores)
    zoom_images = soup.find_all('img', {'data-src-zoom-image': True})
    for img in zoom_images:
        img_url = img.get('data-src-zoom-image')
        if img_url and img_url not in urls_vistas:
            # Filtrar miniaturas
            if not ('75x75' in img_url or '_75x75' in img_url):
                imagenes.append(img_url)
                urls_vistas.add(img_url)
    
    # 2. Si no hay suficientes, buscar en los paneles
    if len(imagenes) < 3:
        carousel_panes = soup.find_all('li', {'data-carousel-pane': True})
        for pane in carousel_panes:
            img_tag = pane.find('img')
            if img_tag:
                img_url = img_tag.get('data-src-zoom-image') or img_tag.get('src')
                if img_url and img_url not in urls_vistas:
                    # Convertir a tamaño completo
                    if 'il_794xN' in img_url:
                        img_url = img_url.replace('il_794xN', 'il_fullxfull')
                    elif 'il_1588xN' in img_url:
                        img_url = img_url.replace('il_1588xN', 'il_fullxfull')
                    # Filtrar miniaturas
                    elif '75x75' in img_url or '_75x75' in img_url:
                        continue
                    imagenes.append(img_url)
                    urls_vistas.add(img_url)
    
    # 3. Limitar a máximo 10 imágenes
    return imagenes[:10]

def capturar_imagenes_interactivo(browser):
    """Captura imágenes interactuando con la galería."""
    try:
        soup = bs(browser.page_source, 'html.parser')
        imagenes = []
        urls_vistas = set()
        
        # Primero intentar método simple
        imagenes_simples = capturar_imagenes_simple(browser)
        for img in imagenes_simples:
            if img not in urls_vistas:
                imagenes.append(img)
                urls_vistas.add(img)
        
        # Intentar interactuar con miniaturas si hay pocas imágenes
        if len(imagenes) < 5:
            try:
                # Buscar miniaturas
                thumbnails = browser.find_elements(By.CSS_SELECTOR, 'li[data-carousel-pagination-item]')
                
                for i in range(min(5, len(thumbnails))):  # Máximo 5 clicks
                    try:
                        # Hacer clic con JavaScript para evitar intercepción
                        browser.execute_script("arguments[0].click();", thumbnails[i])
                        time.sleep(1)
                        
                        # Capturar imagen actual
                        current_soup = bs(browser.page_source, 'html.parser')
                        active_imgs = current_soup.find_all('img', {'data-src-zoom-image': True})
                        
                        for img_tag in active_imgs:
                            img_url = img_tag.get('data-src-zoom-image')
                            if img_url and img_url not in urls_vistas:
                                # Filtrar miniaturas
                                if not ('75x75' in img_url or '_75x75' in img_url):
                                    imagenes.append(img_url)
                                    urls_vistas.add(img_url)
                    
                    except Exception as e:
                        continue
                        
            except Exception as e:
                # Si falla la interacción, seguir con lo que tenemos
                pass
        
        return list(set(imagenes))[:10]  # Eliminar duplicados y limitar a 10
        
    except Exception as e:
        # Si hay error, usar método simple
        return capturar_imagenes_simple(browser)

# --------------------------------------------------------------------------------
# LÓGICA PRINCIPAL DEL SCRIPT
# --------------------------------------------------------------------------------

if __name__ == "__main__":
    url_base = "https://www.etsy.com/"
    
    while True:
        url_search = input("Ingresa la URL de búsqueda de Etsy (Incluyendo paginacion): ").strip()
        if url_search != "":
            break
        else:
            print("Debes ingresar una URL válida.\n")
            
    max_pages = input("Número máximo de páginas a scrapear (default 1): ").strip()
    max_pages = int(max_pages) if max_pages.isdigit() else 1

    browser = uc.Chrome(version_main=142)
    
    browser.set_page_load_timeout(30)
    all_products = []
    pages_processed = 0 

    # # Analizar la URL base para manipular los parámetros de paginación
    # parsed_url = urlparse(url_search)
    # query_params = parse_qs(parsed_url.query)
    
    # # Construir la URL base (esquema, host, ruta)
    # base_path = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
    
    # clean_query_params = {}

    # for key in ['q']:
    #     if key in query_params:
    #         clean_query_params[key] = query_params[key][0]
            
    # # Bucle para iterar sobre las páginas
    # for page_num in range(1, max_pages + 1):
        
    #     current_query_params = clean_query_params.copy()
        
    #     if page_num > 1 or 'ref' not in query_params or query_params['ref'][0] == 'search_bar':
    #         current_query_params['ref'] = 'pagination'
    #     elif 'ref' in query_params:
    #         current_query_params['ref'] = query_params['ref'][0]
        
    #     current_query_params['page'] = str(page_num)

    #     new_query = '&'.join(f"{key}={value}" for key, value in current_query_params.items())
        
    #     page_url = f"{base_path}?{new_query}"
    # Analizar la URL base para manipular los parámetros de paginación
    
    parsed_url = urlparse(url_search)
    query_params = parse_qs(parsed_url.query)
        
    # Construir la URL base (esquema, host, ruta)
    base_path = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
        
    # Mantener parámetros importantes (puedes agregar más si es necesario)
    parametros_a_mantener = ['q', 'explicit', 'category_id', 'order']
    clean_query_params = {}

    for key in parametros_a_mantener:
        if key in query_params:
            clean_query_params[key] = query_params[key][0]
                
    # Bucle para iterar sobre las páginas
    for page_num in range(1, max_pages + 1):
        
        current_query_params = clean_query_params.copy()
        
        # Manejar ref correctamente
        if page_num == 1:
            current_query_params['ref'] = 'search_bar'
        else:
            current_query_params['ref'] = 'pagination'
        
        current_query_params['page'] = str(page_num)

        new_query = '&'.join(f"{key}={value}" for key, value in current_query_params.items())
        
        page_url = f"{base_path}?{new_query}"
    
        logging.info(f"Raspando página {page_num} de {max_pages}: {page_url}")
        
        if safe_get(browser, page_url):
            html_content = browser.page_source
            page_products = scrape_page(html_content, url_base)
            
            if page_products:
                all_products.extend(page_products)
                pages_processed = page_num 
                time.sleep(random.uniform(5, 10))
            else:
                logging.warning(f"No se encontraron productos en la página {page_num}. Finalizando.")
                break 

    # NO cerrar el navegador aquí
    seen_urls = set()
    unique_products = []
        
    if all_products:
        for product in all_products:
            if product["url"] not in seen_urls:
                seen_urls.add(product["url"])
                unique_products.append(product)

        df = pd.DataFrame(unique_products)
        
        if 'url' in df.columns and 'price' in df.columns:
            urls_df = df[['url', 'price', 'title', 'image_url', 'rating', 'review_count']]
        else:
            urls_df = df 

        print(f"\nScraping completado. Total de páginas procesadas: {pages_processed}")
        print(f"Total de productos únicos encontrados: {len(urls_df)}")
        
        # -----------------------------------------------------------------
        # SCRAPING DE DETALLES DE PRODUCTOS INDIVIDUALES
        # -----------------------------------------------------------------
        
        df_products = pd.DataFrame()
        df_products_v = pd.DataFrame()

        for i, product in enumerate(unique_products, 1):  
            print(f"\n[{i}/{len(unique_products)}] Procesando: {product['title'][:50]}...")
            
            try:
                # -----------------------------------------------------------------
                # FUNCIONES AUXILIARES (definidas aquí para mantener estructura)
                # -----------------------------------------------------------------
                
                def extraer_slug_listing_id(url):
                    path = urlparse(url).path.strip("/")
                    partes = path.split("/")
                    listing_id = None
                    slug = None
                    if "listing" in partes:
                        try:
                            idx = partes.index("listing")
                            if idx + 1 < len(partes):
                                listing_id = partes[idx + 1]
                            if idx + 2 < len(partes):
                                slug = partes[idx + 2]
                        except ValueError:
                            pass
                    return slug, listing_id
                
                def buscar_marca_completa(soup): 
                    marca_tienda = 'Marca no encontrada (Tienda)'
                    materiales_producto = 'No especificado'
                    
                    shop_owner_div = soup.find('div', class_='wt-text-heading-small wt-line-height-tight wt-mb-lg-1')
                    
                    if shop_owner_div:
                        owner_parent = shop_owner_div.find_parent('div')
                        if owner_parent:
                            shop_link = owner_parent.find('a', class_='wt-text-link')
                            if shop_link:
                                marca_tienda = shop_link.get_text(strip=True)
                    
                    material_p = soup.find('p', id='legacy-materials-product-details')
                    
                    if material_p:
                        full_text = material_p.get_text(strip=True)
                        if full_text.lower().startswith("materiales:"):
                            materiales_producto = full_text.replace("Materiales:", "", 1).strip()
                            
                    if marca_tienda == 'Marca no encontrada (Tienda)':
                        designer_link = soup.find('div', class_='how-its-made-label-product-details')
                        if designer_link:
                            link = designer_link.find('a')
                            if link:
                                marca_tienda = link.get_text(strip=True)
                                
                    return marca_tienda, materiales_producto
                
                def extraer_precios_etsy(soup):
                    precio_actual = None
                    precio_original = None

                    price_container = soup.find('div', attrs={'data-buy-box-region': 'price'})
                    
                    if price_container:
                        current_price_tag = price_container.find('p', class_='wt-text-title-larger')
                        
                        if current_price_tag:
                            price_text = current_price_tag.get_text(" ", strip=True)
                            match = re.search(r'([A-Z\$]{2,4}\s*[\d.,]+[+]?)', price_text)
                            if match:
                                precio_actual = match.group(1).strip()
                        
                        original_price_span = price_container.find('span', class_='wt-text-strikethrough')
                        
                        if original_price_span:
                            original_text = original_price_span.get_text(" ", strip=True)
                            match = re.search(r'([A-Z\$]{2,4}\s*[\d.,]+[+]?)', original_text)
                            if match:
                                precio_original = match.group(1).strip()

                    return {'Price': precio_actual, 'Original Price': precio_original}
                
                def extraer_categorias(soup):
                    """Extrae categoría y subcategoría - versión simplificada."""
                    categoria = 'Sin categoría'
                    subcategoria = 'Sin subcategoría'
                    
                    # Intentar encontrar cualquier breadcrumb
                    breadcrumb = None
                    
                    # Primero buscar el nuevo formato
                    breadcrumb = soup.find('div', {'data-taxonomy-breadcrumbs': True})
                    
                    # Si no, buscar el formato antiguo
                    if not breadcrumb:
                        breadcrumb = soup.find('ul', {'data-ui': 'top-nav-category-list'})
                    
                    if breadcrumb:
                        # Extraer todos los textos relevantes
                        texts = []
                        
                        # Buscar todos los elementos con texto
                        for element in breadcrumb.find_all(['a', 'span']):
                            text = element.get_text(strip=True)
                            # Filtrar texto irrelevante
                            if (text and text not in ['/', '>'] and 
                                len(text) > 1 and
                                text.lower() not in ['página de inicio', 'inicio', 'home']):
                                texts.append(text)
                        
                        # Eliminar duplicados consecutivos
                        unique_texts = []
                        for i, text in enumerate(texts):
                            if i == 0 or text != texts[i-1]:
                                unique_texts.append(text)
                        
                        # Asignar categorías
                        if unique_texts:
                            categoria = unique_texts[-1]
                            if len(unique_texts) > 1:
                                subcategoría = unique_texts[-2]
                    
                    return categoria, subcategoria

                def extraer_variantes_adaptada_etsy(soup):
                    variantes_estructuradas = []
                    variation_blocks = soup.find_all('div', attrs={'data-selector': 'listing-page-variation'})
                    
                    for block in variation_blocks:
                        atributo_nombre = ""
                        label_tag = block.find('label', class_='wt-label')
                        if label_tag:
                            span_data_label = label_tag.find('span', attrs={'data-label': True})
                            if span_data_label:
                                atributo_nombre = span_data_label.get_text(strip=True)
                                
                        if not atributo_nombre:
                            atributo_nombre = "Variante Desconocida"
                        
                        selects = block.find_all('select')
                        
                        for select in selects:
                            for option in select.find_all('option'):
                                valor_completo = option.get_text(strip=True)
                                
                                if "Selecciona" in valor_completo:
                                    continue
                                
                                price_match = re.search(r'\((.*?)\)', valor_completo)
                                
                                opcion_nombre = valor_completo
                                precio_variacion = None
                                
                                if price_match:
                                    precio_variacion = price_match.group(1).strip()
                                    opcion_nombre = valor_completo.replace(f'({price_match.group(1)})', '').strip()
                                
                                if opcion_nombre:
                                    variantes_estructuradas.append({
                                        'atributo': atributo_nombre,
                                        'valor': opcion_nombre,
                                        'price': precio_variacion
                                    })
                                    
                    return variantes_estructuradas
                
                # -----------------------------------------------------------------
                # PROCESAR PRODUCTO INDIVIDUAL
                # -----------------------------------------------------------------
                
                browser.get(product['url'])
                time.sleep(random.randint(3, 5))
                soup = bs(browser.page_source, 'lxml')
                
                # Título
                title = soup.find('h1', attrs={'data-buy-box-listing-title': 'true'})
                title = title.get_text(strip=True) if title else product['title']
                
                # Categorías
                # categoria = 'Sin categoría'
                # subcategoria = 'Sin subcategoría'
                # breadcrumb_ul = soup.find('ul', {'data-ui': 'top-nav-category-list'})
                # if breadcrumb_ul:
                #     all_links = breadcrumb_ul.find_all('a', {'data-breadcrumb-link': True})
                #     if len(all_links) >= 2:
                #         categoria = all_links[-1].get_text(strip=True)
                #         if len(all_links) >= 3:
                #             subcategoria = all_links[-2].get_text(strip=True)
                
                categoria, subcategoria = extraer_categorias(soup)

                # Descripción
                descripcion = 'Sin descripción'
                description_tag = soup.find('p', attrs={'data-product-details-description-text-content': True})
                if description_tag:
                    descripcion = description_tag.get_text(separator=' ', strip=True)

                # Capturar imágenes
                print("  Capturando imágenes...")
                imagenes_galeria = capturar_imagenes_interactivo(browser)
                
                if imagenes_galeria:
                    imagenes_str = ", ".join(imagenes_galeria[:100])  # Máximo 10 imágenes
                    print(f"  Imágenes capturadas: {len(imagenes_galeria)}")
                else:
                    imagenes_str = product['image_url'] if product.get('image_url') else ""
                    print(f"  Usando imagen principal")
                
                # Extraer otros datos
                slug, listing_id = extraer_slug_listing_id(product['url'])
                marca_tienda, materiales_producto = buscar_marca_completa(soup)
                prices = extraer_precios_etsy(soup)
                variantes = extraer_variantes_adaptada_etsy(soup)
                
                # Preparar descripción HTML
                descripcion_html = f'<p>{descripcion}</p><p> </p>[marketplace-stores title="g" stores="1"][/marketplace-stores]<p> </p>' if descripcion else None
                
                # Preparar datos base
                base_data = {
                    'ID': listing_id,
                    'Name': title,
                    'Description': descripcion_html,
                    'Slug': slug,
                    'URL': product['url'],
                    'SKU': listing_id,
                    'Categories': f"{categoria}, {subcategoria}",
                    'Status':'published',
                    'Is Featured': 'VERDADERO',
                    'Brand':marca_tienda,
                    'Product Collections': '',
                    'Labels': '',
                    'Taxes': '',
                    'Image': product['image_url'] if product.get('image_url') else "",
                    'Images': imagenes_str,
                    'Price': product['price'] if product['price'] else prices['Price'],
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
                    'Content':descripcion_html,
                    'Tags':'',
                    'Generate License Code':'',
                    'Minimum Order Quantity':'',
                    'Maximum Order Quantity':'',
                    'Product Type':'physical',
                    'Vendor':'Etsy'
                }
                
                # Productos sin variantes
                productos = pd.DataFrame()
                productos_v = pd.DataFrame()
                
                if variantes:
                    s_variant_data = base_data.copy()
                    s_variant_data['Import Type'] = 'product'
                    productos = pd.DataFrame([s_variant_data]) 
                    
                    products_v_data = []
                    for v in variantes:
                        variant_data = base_data.copy()                
                        variant_data['Product Attributes'] = f"{v['atributo']}: {v['valor']}"
                        variant_data['Price Variation'] = v['price'] if v['price'] else 0.00
                        variant_data['Import Type'] = 'variation'
                        products_v_data.append(variant_data)
                    
                    productos_v = pd.DataFrame(products_v_data)
                
                else:
                    s_variant_data = base_data.copy()
                    s_variant_data['Import Type'] = 'product'
                    productos = pd.DataFrame([s_variant_data])
                
                # Agregar a DataFrames finales
                if not productos.empty:
                    df_products = pd.concat([df_products, productos], ignore_index=True)
                
                if not productos_v.empty:
                    df_products_v = pd.concat([df_products_v, productos_v], ignore_index=True)
                
                print(f"  ✓ Producto procesado")
                
            except Exception as e:
                print(f"  ✗ Error: {str(e)[:100]}")
            
            if i < len(unique_products):
                wait_time = random.randint(3, 6)
                time.sleep(wait_time)
        
        # Cerrar navegador
        browser.quit()
        
        # -----------------------------------------------------------------
        # GUARDAR RESULTADOS
        # -----------------------------------------------------------------
        
        while True:
            namefile_sin_variantes = input("\nNombre del archivo de productos SIN variantes (sin extensión): ").strip()
            if namefile_sin_variantes != "":
                break
            else:
                print("Debes ingresar un nombre válido.\n")

        while True:
            namefile_con_variantes = input("Nombre del archivo de productos CON variantes (sin extensión): ").strip()
            if namefile_con_variantes != "":
                break
            else:
                print("Debes ingresar un nombre válido.\n")

        # Guardar CSV
        df_products.to_csv(f'{namefile_sin_variantes}-cv.csv', index=False, sep=';', encoding='utf-16')
        df_products_v.to_csv(f'{namefile_con_variantes}-cv.csv', index=False, sep=';', encoding='utf-16')

        csv_files = []
        if os.path.exists(f"{namefile_sin_variantes}-cv.csv"):
            csv_files.append(f"{namefile_sin_variantes}-cv.csv")
        if os.path.exists(f"{namefile_con_variantes}-cv.csv"):
            csv_files.append(f"{namefile_con_variantes}-cv.csv")

        # Convertir CSV → XLS
        for archivo_csv in csv_files:
            archivo_xls = archivo_csv.replace("-cv.csv", ".xls")
            df = pd.read_csv(archivo_csv, sep=";", encoding="utf-16", engine="python")
            df.to_excel(archivo_xls, index=False, engine="openpyxl", sheet_name="Propiedades")

        # Borrar CSV
        for archivo_csv in csv_files:
            os.remove(archivo_csv)

        print(f"\n¡Archivos generados correctamente!")
        print(f"Productos SIN variantes: {len(df_products)}")
        print(f"Productos CON variantes: {len(df_products_v)}")
        
    else:
        print("\nScraping completado, pero no se encontraron productos.")
        browser.quit()