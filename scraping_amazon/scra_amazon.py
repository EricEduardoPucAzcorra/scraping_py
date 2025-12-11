import time
import random
import pandas as pd
from urllib.parse import urljoin, urlparse, parse_qs, unquote
from bs4 import BeautifulSoup as bs
import undetected_chromedriver as uc
import re
import json
import os

if __name__ == "__main__":
    url_search = input("Ingresa la URL base de Amazon (incluyendo paginación): ")
    #https://www.amazon.com.mx/s?i=electronics&rh=n%3A9482558011&s=popularity-rank&fs=true
    url_base = "https://www.amazon.com.mx"
    max_pages = 1

    browser = uc.Chrome()
    browser.set_page_load_timeout(30)

    def safe_get(url, max_retries=3):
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

    def extract_product_data(soup):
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

    all_products = []
    page = 1
    base_url = url_search

    while page <= max_pages:
        # print(f"\nVisitando página {page} de {max_pages}...")

        # REINTENTOS para cargar la página
        intentos = 0
        while intentos < 3:
            if safe_get(base_url):
                break
            else:
                intentos += 1
                print(f"Error al cargar página {page}. Reintentando... ({intentos}/3)")
                time.sleep(random.uniform(4, 8))

        # Si falla 3 veces → abortar scraping
        if intentos == 3:
            print(f"No se logró cargar la página {page} después de 3 intentos. Abortando scraping.")
            break

        time.sleep(random.uniform(3, 7))

        # Detectar CAPTCHA
        if "Ingresa los caracteres que veas a continuación" in browser.page_source:
            print("CAPTCHA detectado. Resuélvelo manualmente...")
            input("Presiona Enter después de resolverlo...")
            browser.refresh()
            time.sleep(5)

        # Procesar contenido HTML
        soup = bs(browser.page_source, 'html.parser')
        products = extract_product_data(soup)

        print(f"Productos encontrados: {len(products)} - Página: {page}")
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

    # Cerrar navegador
    browser.quit()

    # Eliminar URLs duplicadas
    seen_urls = set()
    unique_products = []

    for product in all_products:
        if product["url"] not in seen_urls:
            seen_urls.add(product["url"])
            unique_products.append(product)

    # Convertir a DataFrame
    urls = pd.DataFrame(unique_products)
    urls.columns = ['url', 'price']

    # Mostrar resumen
    print(f"\nScraping completado. Total de páginas procesadas: {page - 1}")
    print(f"Total de productos únicos encontrados: {len(urls)}")

    # print(urls.head())
    
    def extraer_variantes(soup):
        import re
        variantes = []
        
        # 1. Buscar todos los posibles contenedores de variantes
        contenedores = []
        
        # Contenedores principales conocidos
        contenedores.extend(soup.find_all('div', id='twister-plus-inline-twister'))
        contenedores.extend(soup.find_all('div', id=re.compile(r'twisterContainer|variation-container')))
        
        # Si no encontramos contenedores principales, buscar directamente las filas
        if not contenedores:
            contenedores.extend(soup.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
        else:
            # Para cada contenedor principal, buscar sus filas de variantes
            nuevos_contenedores = []
            for contenedor in contenedores:
                nuevos_contenedores.extend(contenedor.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
            contenedores = nuevos_contenedores
        
        # 2. Procesar cada contenedor de variantes encontrado
        for contenedor in contenedores:
            # Obtener el nombre del atributo (color, talla, etc.)
            atributo_nombre = ""
            
            # Intento 1: Desde el heading de dimensión
            heading = contenedor.find('div', class_='dimension-heading')
            if heading:
                atributo_nombre = heading.get_text(strip=True).replace('Toca para contraer.', '').replace(':', '').strip()
            
            # Intento 2: Desde el ID del contenedor
            if not atributo_nombre and contenedor.get('id'):
                id_parts = contenedor['id'].split('_')
                if len(id_parts) > 1:
                    atributo_nombre = id_parts[-1].replace('-', ' ').title()
            
            # Intento 3: Desde el label más cercano
            if not atributo_nombre:
                label = contenedor.find_previous(['label', 'span', 'div'], class_=re.compile(r'label|title|name'))
                if label:
                    atributo_nombre = label.get_text(strip=True).replace(':', '').strip()
            
            # Si aún no tenemos nombre, usar un genérico
            if not atributo_nombre:
                atributo_nombre = "Variante"
            
            # 3. Buscar los valores de las variantes según el tipo
            
            # Tipo A: Variantes con imágenes (colores)
            opciones = []
            imagenes = contenedor.find_all('img', class_=re.compile(r'swatch-image|variation-image'))
            for img in imagenes:
                if img.get('alt'):
                    valor = img['alt']
                    # Limpiar valores como "Playera (Negro)" -> "Negro"
                    if '(' in valor and ')' in valor:
                        valor = valor.split('(')[1].split(')')[0].strip()
                    opciones.append(valor)
            
            # Tipo B: Variantes de texto (tallas, etc.)
            if not opciones:
                spans_texto = contenedor.find_all('span', class_=re.compile(r'swatch-title|variation-text'))
                for span in spans_texto:
                    valor = span.get_text(strip=True)
                    if valor and len(valor) < 50:  # Filtramos textos muy largos
                        opciones.append(valor)
            
            # Tipo C: Variantes en selects/dropdowns
            if not opciones:
                selects = contenedor.find_all('select')
                for select in selects:
                    for option in select.find_all('option'):
                        valor = option.get_text(strip=True)
                        if valor and "--" not in valor and "Selecciona" not in valor:
                            opciones.append(valor)
            
            # Tipo D: Variantes en botones/radios
            if not opciones:
                buttons = contenedor.find_all(['button', 'input'], type=['button', 'radio', 'submit'])
                for btn in buttons:
                    if btn.get('value'):
                        opciones.append(btn['value'])
                    elif btn.get_text(strip=True):
                        opciones.append(btn.get_text(strip=True))
            
            # 4. Agregar las variantes encontradas
            for valor in opciones:
                if valor and "Selecciona" not in valor and "Seleccionar" not in valor:
                    variantes.append(f"{atributo_nombre}: {valor}")
        
        # 5. Eliminar duplicados manteniendo el orden
        seen = set()
        return [x for x in variantes if not (x in seen or seen.add(x))]

    def extraer_imagenes(soup):
        import re
        # Diccionario para almacenar las imágenes
        imagenes_data = {
            'main_image': None,
            'all_images': []
        }
        
        # 1. Extraer la imagen principal
        main_image_container = soup.find('div', id='main-image-container')
        if main_image_container:
            main_img = main_image_container.find('img', id='landingImage')
            if main_img and main_img.get('src'):
                imagenes_data['main_image'] = main_img['src']
                imagenes_data['all_images'].append(main_img['src'])
                
                # Extraer imágenes alternativas del atributo data-a-dynamic-image
                if main_img.get('data-a-dynamic-image'):
                    try:
                        import json
                        dynamic_images = json.loads(main_img['data-a-dynamic-image'])
                        for img_url in dynamic_images.keys():
                            if img_url not in imagenes_data['all_images']:
                                imagenes_data['all_images'].append(img_url)
                    except:
                        pass
        
        # 2. Extraer miniaturas (thumbnails)
        thumbnails = soup.find('ul', class_=re.compile(r'a-button-list.*regularAltImageViewLayout'))
        if thumbnails:
            for thumb in thumbnails.find_all('img', src=True):
                # Convertir la miniatura a URL de imagen grande
                if '_AC_SR38,50_' in thumb['src']:
                    large_img_url = thumb['src'].replace('_AC_SR38,50_', '_AC_')
                    if large_img_url not in imagenes_data['all_images']:
                        imagenes_data['all_images'].append(large_img_url)
                elif thumb['src'] not in imagenes_data['all_images']:
                    imagenes_data['all_images'].append(thumb['src'])
        
        # 3. Extraer imágenes de variantes (si existen)
        variant_images = set()
        
        # Buscar en el script que contiene datos de imágenes por variante
        scripts = soup.find_all('script', type='text/javascript')
        for script in scripts:
            if 'colorImages' in script.text:
                try:
                    import json
                    # Extraer el JSON del script
                    script_text = script.text
                    json_str = re.search(r'(\{"initial":.*?\})', script_text)
                    if json_str:
                        color_data = json.loads(json_str.group(1))
                        if 'initial' in color_data.get('colorImages', {}):
                            for img_data in color_data['colorImages']['initial']:
                                if 'hiRes' in img_data and img_data['hiRes']:
                                    variant_images.add(img_data['hiRes'])
                                if 'large' in img_data and img_data['large']:
                                    variant_images.add(img_data['large'])
                                if 'main' in img_data and isinstance(img_data['main'], dict):
                                    for img_url in img_data['main'].keys():
                                        variant_images.add(img_url)
                except Exception as e:
                    print(f"Error procesando imágenes de variantes: {str(e)}")
        
        # Agregar imágenes de variantes a la lista general
        for img_url in variant_images:
            if img_url not in imagenes_data['all_images']:
                imagenes_data['all_images'].append(img_url)
        
        # Eliminar posibles URLs None o vacías
        imagenes_data['all_images'] = [img for img in imagenes_data['all_images'] if img]
        
        # Si no hay imágenes en all_images pero hay main_image, asegurarnos de incluirla
        if not imagenes_data['all_images'] and imagenes_data['main_image']:
            imagenes_data['all_images'] = [imagenes_data['main_image']]
        
        return imagenes_data

    def extraer_slug_asin(url):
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
            # no hay slug en esta estructura normalmente

        elif "aw" in partes and "d" in partes:
            try:
                idx = partes.index("d")
                asin = partes[idx + 1] if idx + 1 < len(partes) else None
            except ValueError:
                pass
            # no hay slug tampoco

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
                        return posible_valor     # << devuelve Chemical Guys

                # Caso <tr>
                parent = tag.parent
                if parent.name == 'tr':
                    celdas = parent.find_all(['td', 'th'])
                    if len(celdas) >= 2:
                        return celdas[1].get_text(" ", strip=True)

                # Caso dentro del mismo contenedor
                spans = tag.find_all("span")
                if len(spans) >= 2:
                    return spans[1].get_text(strip=True)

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
            textos = [t for t in parent.stripped_strings
                    if t.lower() not in claves]
            if textos:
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


    #--------------------------------------------------------------------------------------------------------------------------------------------------------
   
    #------------------------------------------------------------------------------------------------------------------------------------------------
    def parsear_products(url, price):
        import re
        
        browser.get(url)
        time.sleep(random.randint(2, 4))
        html = browser.page_source
        soup = bs(html, 'lxml')
        
        # Obtener título
        title = soup.find('span', id='productTitle').get_text(strip=True) if soup.find('span', id='productTitle') else 'Sin título'
        
        #categorias
        
        categoria = 'Sin categoría'
        subcategoria = 'Sin subcategoría'

        ranking_section = soup.find('li', string=lambda t: t and 'Clasificación en los más vendidos de Amazon' in t)

        if not ranking_section:
            # Busca por clase si el string no funciona (más confiable en general)
            bullet_list = soup.find('ul', class_='a-unordered-list a-nostyle a-vertical a-spacing-none detail-bullet-list')
            if bullet_list:
                for li in bullet_list.find_all('li'):
                    bold = li.find('span', class_='a-text-bold')
                    if bold and 'Clasificación en los más vendidos de Amazon' in bold.text:
                        categoria_text = li.get_text(" ", strip=True)
                        # Extraer texto como "nº1,197 en Belleza"
                        import re
                        match = re.search(r'en ([A-ZÁÉÍÓÚÑa-záéíóúñ ]+)', categoria_text)
                        if match:
                            categoria = match.group(1).strip()

                        # Buscar subcategoría dentro del <ul> anidado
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
        
        ##Lista acerca de
        if not descripcion:
            feature = soup.find(id="feature-bullets")
            if feature:
                lis = feature.find_all("li")
                if lis:
                    descripcion = " ".join(li.get_text(strip=True) for li in lis)

        if not descripcion:
            posibles_claves = ['Descripción del producto', 'Product description', 
                            'Acerca del producto', 'Acerca de este artículo', 
                            'About this item']

            for clave in posibles_claves:
                h2 = soup.find('h2', string=lambda x: x and clave.lower() in x.lower())
                if h2:
                    parent = h2.find_parent()
                    if parent:
                        lis = parent.find_all("li")
                        if lis:
                            descripcion = " ".join(li.get_text(strip=True) for li in lis)
                            break

        # if not descripcion:
        #     posibles = soup.find_all(['div', 'p', 'span'], string=re.compile(r'[A-Z][^.]{30,}\.'))
        #     for p in posibles:
        #         texto = p.get_text(strip=True)
        #         if len(texto) > 60:
        #             descripcion = texto
        #             break
        
        # Obtener detalles
        
        detalles_html = None
        keywords = [
            'acerca de este artículo',
            'detalles del producto',
            'información del producto',
            'características',
            'características del producto',
            'información importante'
        ]

        for keyword in keywords:
            match = soup.find(string=re.compile(keyword, re.IGNORECASE))
            if match:
                contenedor = match.find_parent()
                if contenedor:
                    ul = contenedor.find_next('ul')
                    if ul:
                        items = ul.find_all('li')
                        detalles = [f"<li>{li.get_text(' ', strip=True)}</li>" for li in items if li.get_text(strip=True)]
                        if detalles:
                            detalles_html = f"<ul>{''.join(detalles)}</ul>"
                            break

                    elementos = contenedor.find_all_next(['div', 'span', 'p'], limit=15)
                    detalles_parrafos = []
                    for el in elementos:
                        texto = el.get_text(" ", strip=True)
                        if texto and len(texto.split()) > 5 and not re.search(r'^\s*$', texto):
                            detalles_parrafos.append(f"<p>{texto}</p>")
                    if detalles_parrafos:
                        detalles_html = ''.join(detalles_parrafos)
                        break

                    largo = contenedor.find_next(['div', 'p'], string=re.compile(r'\w{5,}'))
                    if largo:
                        texto = largo.get_text(" ", strip=True)
                        if texto and len(texto.split()) > 5:
                            detalles_html = f"<p>{texto}</p>"
                            break
        
        # Preparar descripción HTML
        descripcion_html = f'<p>{descripcion}</p><p> </p>[marketplace-stores title="g" stores="1"][/marketplace-stores]<p> </p>' if descripcion else None
        
        # Obtener variantes
        variantes = extraer_variantes(soup)
        
        imagenes_data = extraer_imagenes(soup)
        
        #  # Obtener variantes con sus imágenes
        # variantes = extraer_variantes_con_imagenes(soup)
        
        # # Obtener todas las imágenes en alta resolución
        # imagenes = extraer_imagenes_alta_resolucion(soup)
        
        imagenes_str = ",".join(imagenes_data['all_images']) if imagenes_data['all_images'] else None
        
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
            'Image': imagenes_data['main_image'],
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
        
        # DataFrame base (solo productos SIN variantes)
        productos = pd.DataFrame()
        
        # DataFrame variantes (solo productos CON variantes)
        productos_v = pd.DataFrame()
        
        if variantes:
            # Si tiene variantes, va solo a df_products_v
            products_v_data = []
            for variante in variantes:
                variant_data = base_data.copy()
                variant_data['Product Attributes'] = variante
                variant_data['Import Type'] = 'variation'
                products_v_data.append(variant_data)
            productos_v = pd.DataFrame(products_v_data)
        else:
            products_sv_data = []
            s_variant_data = base_data.copy()
            s_variant_data['Import Type'] = 'product'
            products_sv_data.append(s_variant_data)
            # Si no tiene variantes, va solo a df_products
            productos = pd.DataFrame(products_sv_data)
        
        return productos, productos_v

    browser = uc.Chrome()

    # DataFrames finales
    df_products = pd.DataFrame()  # Solo productos SIN variantes
    df_products_v = pd.DataFrame()  # Solo productos CON variantes

    # Procesar cada URL
    for i, product in enumerate(unique_products, 1):  
        print(f"\nProcesando {i}/{len(unique_products)}: {product['url']}")
        
        try:
            # Pasar solo el string de la URL, no el diccionario completo
            productos, productos_v = parsear_products(product['url'], product['price'])  # Aquí está el cambio clave
            
            # Solo agregar si hay datos
            if not productos.empty:
                df_products = pd.concat([df_products, productos], ignore_index=True)
            
            if not productos_v.empty:
                df_products_v = pd.concat([df_products_v, productos_v], ignore_index=True)
            
        except Exception as e:
            print(f"Error al procesar {product['url']}: {str(e)}")
        
        time.sleep(random.randint(3, 6))

    # Cerrar el navegador al finalizar
    browser.quit()
    
    namefile_sin_variantes = input("Nombre del archivo de productos SIN variantes (sin extensión): ")
    namefile_con_variantes = input("Nombre del archivo de productos CON variantes (sin extensión): " )
    
    # 1. Guardar CSV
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

    print("¡Archivos generados correctamente!")