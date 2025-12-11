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

    def extraer_variantes_con_imagenes2(soup):
        """Extrae variantes con sus imágenes principales"""
        import re
        
        variantes_data = []
        
        # Buscar el contenedor principal de variantes
        twister_container = soup.find('div', id='twister-plus-inline-twister')
        if not twister_container:
            return variantes_data
        
        # Procesar cada fila de variantes (tamaño, color, estilo, etc.)
        rows = twister_container.find_all('div', class_='inline-twister-row')
        
        for row in rows:
            # Obtener tipo de variante
            tipo_element = row.find('span', class_='a-color-secondary')
            tipo = tipo_element.get_text(strip=True).replace(':', '') if tipo_element else "Variante"
            
            # Buscar todas las opciones de variantes
            opciones = row.find_all('li', class_=re.compile(r'swatch-list-item-text'))
            
            for opcion in opciones:
                # Obtener datos de la variante
                variante_info = {
                    'tipo': tipo,
                    'valor': '',
                    'asin': opcion.get('data-asin', ''),
                    'imagen_principal': '',
                    'disponible': 'a-button-unavailable' not in opcion.get('class', [])
                }
                
                # Obtener el valor/texto de la variante
                texto_element = opcion.find('span', class_='swatch-title-text-display')
                if texto_element:
                    variante_info['valor'] = texto_element.get_text(strip=True)
                
                # Obtener precio si está disponible
                precio_element = opcion.find('span', class_='a-price')
                if precio_element:
                    precio_texto = precio_element.get_text(strip=True)
                    variante_info['precio'] = precio_texto
                
                # Buscar imagen específica de esta variante
                # Las imágenes de variantes suelen estar en data attributes o scripts
                img_element = opcion.find('img')
                if img_element and img_element.get('src'):
                    variante_info['imagen_principal'] = img_element['src']
                
                variantes_data.append(variante_info)
        
        return variantes_data

    def extraer_imagenes_alta_resolucion2(soup):
        """Extrae todas las imágenes en alta resolución, no miniaturas"""
        import re
        import json
        
        # FUNCIONES AUXILIARES PRIMERO
        def es_miniatura(url):
            patrones_miniatura = [
                r'_AC_US\d+_', r'_AC_SR\d+', r'_AC_SX\d+_', r'_AC_SY\d+_',
                r'_SL\d+_', r'thumbs', r'thumbnail', r'_SS40_', r'_US40_'
            ]
            return any(re.search(patron, url) for patron in patrones_miniatura)
        
        def es_alta_resolucion(url):
            patrones_alta_res = [
                r'_AC_SL1500_', r'_AC_SL1000_', r'_SL1000_', r'_SL1500_',
                r'hiRes', r'large', r'_AC_', r'_.*\.jpg'
            ]
            return any(re.search(patron, url) for patron in patrones_alta_res)
        
        imagenes_data = {
            'main_image': '',
            'all_images': [],
            'variant_images': []
        }
        
        # 1. EXTRAER IMAGEN PRINCIPAL ACTUAL EN ALTA RESOLUCIÓN
        main_img = soup.find('img', id='landingImage')
        if main_img:
            # Obtener la imagen de mayor resolución del atributo data-a-dynamic-image
            if main_img.get('data-a-dynamic-image'):
                try:
                    dynamic_images = json.loads(main_img['data-a-dynamic-image'])
                    # Ordenar por tamaño (asumiendo que la última es la más grande)
                    urls_ordenadas = list(dynamic_images.keys())
                    if urls_ordenadas:
                        # Tomar la URL que parece ser de mayor resolución
                        mayor_resolucion = max(urls_ordenadas, key=lambda x: len(x))
                        imagenes_data['main_image'] = mayor_resolucion
                        imagenes_data['all_images'].extend(urls_ordenadas)
                except Exception as e:
                    print(f"Error procesando imágenes dinámicas: {e}")
            
            # Si no se pudo obtener de dynamic-images, usar src directo
            if not imagenes_data['main_image'] and main_img.get('src'):
                # Convertir a alta resolución si es miniatura
                src = main_img['src']
                if '_AC_SX' in src or '_AC_SY' in src:
                    # Reemplazar por tamaño máximo conocido
                    src = re.sub(r'_AC_SX\d+_', '_AC_SL1500_', src)
                    src = re.sub(r'_AC_SY\d+_', '_AC_SL1500_', src)
                imagenes_data['main_image'] = src
                if src not in imagenes_data['all_images']:
                    imagenes_data['all_images'].append(src)
        
        # 2. EXTRAER IMÁGENES DE VARIANTES DESDE LOS SCRIPTS
        scripts = soup.find_all('script', type='text/javascript')
        for script in scripts:
            script_text = script.string or ''
            
            # Buscar data de colorImages
            if 'colorImages' in script_text:
                try:
                    # Extraer el objeto JSON completo
                    match = re.search(r'colorImages\s*:\s*({.*?})\s*,\s*colorToAsin', script_text, re.DOTALL)
                    if match:
                        json_str = match.group(1)
                        color_data = json.loads(json_str)
                        
                        if 'initial' in color_data:
                            for img_data in color_data['initial']:
                                # Priorizar hiRes, luego large, luego thumb
                                if img_data.get('hiRes'):
                                    imagenes_data['variant_images'].append(img_data['hiRes'])
                                    if img_data['hiRes'] not in imagenes_data['all_images']:
                                        imagenes_data['all_images'].append(img_data['hiRes'])
                                elif img_data.get('large'):
                                    imagenes_data['variant_images'].append(img_data['large'])
                                    if img_data['large'] not in imagenes_data['all_images']:
                                        imagenes_data['all_images'].append(img_data['large'])
                except Exception as e:
                    print(f"Error procesando colorImages: {e}")
            
            # Buscar data de imageBlockData
            if 'imageBlockData' in script_text:
                try:
                    match = re.search(r'imageBlockData\s*=\s*({.*?});', script_text, re.DOTALL)
                    if match:
                        image_data = json.loads(match.group(1))
                        # Procesar diferentes estructuras de imageBlockData
                        if 'allImages' in image_data:
                            for img_info in image_data['allImages']:
                                if 'hiRes' in img_info:
                                    imagenes_data['all_images'].append(img_info['hiRes'])
                                elif 'large' in img_info:
                                    imagenes_data['all_images'].append(img_info['large'])
                except Exception as e:
                    print(f"Error procesando imageBlockData: {e}")
        
        # 3. FILTRAR SOLO IMÁGENES DE ALTA RESOLUCIÓN
        imagenes_filtradas = []
        
        for img_url in imagenes_data['all_images']:
            if not es_miniatura(img_url) and es_alta_resolucion(img_url):
                imagenes_filtradas.append(img_url)
        
        imagenes_data['all_images'] = list(set(imagenes_filtradas))  # Eliminar duplicados
        
        return imagenes_data
    
    def extraer_imagenes_alta_resolucion(soup):
        """Mejorada: devuelve {'main_image': str, 'all_images': [...], 'variant_images': [...]}"""
        import re, json
        imagenes_data = {'main_image': '', 'all_images': [], 'variant_images': []}
        imgs_set = set()
        var_set = set()

        # 1) landingImage (data-a-dynamic-image o atributos hi-res)
        main_img = soup.find('img', id=re.compile(r'landingImage|imgTagWrapperId|main-image', re.I))
        if main_img:
            # dynamic images JSON
            dyn = main_img.get('data-a-dynamic-image') or main_img.get('data-a-dynamic-image-old')
            if dyn:
                try:
                    dyn_j = json.loads(dyn)
                    for u in dyn_j.keys():
                        if u:
                            imgs_set.add(u)
                    # heurística: tomar la URL "más larga" como main
                    imagenes_data['main_image'] = max(dyn_j.keys(), key=len)
                except Exception:
                    pass
            # atributos comunes
            for attr in ('data-old-hires','data-a-hires','data-src','src'):
                v = main_img.get(attr)
                if v:
                    imgs_set.add(v)
                    if not imagenes_data['main_image']:
                        imagenes_data['main_image'] = v

        # 2) altImages thumbnails
        alt_container = soup.find('div', id='altImages') or soup.find('ul', class_=re.compile(r'regularAltImageViewLayout|alternateImage'))
        if alt_container:
            for img in alt_container.find_all('img', src=True):
                src = img.get('src')
                hires = img.get('data-old-hires') or img.get('data-a-hires') or img.get('data-src')
                if hires:
                    imgs_set.add(hires)
                if src:
                    imgs_set.add(src)

        # 3) immersive view thumbs (ivThumbs) -> style background:url(...)
        for div in soup.select('#ivThumbs .ivThumbImage, .ivThumbImage'):
            style = div.get('style') or ''
            m = re.search(r'url\((?:&quot;|\'|")?(.*?)(?:&quot;|\'|")?\)', style)
            if m:
                url = m.group(1)
                if url:
                    imgs_set.add(url)
                    # intentar generar versión SL1000 / SL1500
                    hd = url.replace('_AC_US40_AA50_','_AC_SL1000_').replace('_AC_US40_','_AC_SL1000_')
                    imgs_set.add(hd)

        # 4) buscar en scripts: imageBlockData y colorImages y cualquier URL m.media-amazon
        scripts = soup.find_all('script')
        for s in scripts:
            text = s.string or s.get_text() or ''
            if not text:
                continue

            # imageBlockData = {...};
            if 'imageBlockData' in text:
                m = re.search(r'imageBlockData\s*=\s*({.*?});', text, re.DOTALL)
                if m:
                    try:
                        jb = json.loads(m.group(1))
                        # buscar posibles claves
                        # estructuras variadas: mainImages | allImages | images
                        imgs_list = []
                        if isinstance(jb, dict):
                            if 'allImages' in jb:
                                imgs_list = jb['allImages']
                            elif 'images' in jb:
                                imgs_list = jb['images']
                            elif 'mainImages' in jb:
                                imgs_list = jb['mainImages']
                        for it in imgs_list:
                            if isinstance(it, dict):
                                for key in ('hiRes','large'):
                                    v = it.get(key)
                                    if v:
                                        imgs_set.add(v)
                                # si main es dict: keys son urls
                                maind = it.get('main')
                                if isinstance(maind, dict):
                                    for k in maind.keys():
                                        imgs_set.add(k)
                    except Exception:
                        # fallback regex
                        for url in re.findall(r'https?://m\.media-amazon\.com/[^\'"\s]+', text):
                            imgs_set.add(url)

            # colorImages: tolerant parsing
            if 'colorImages' in text:
                # intentar extraer objeto JSON-liken
                # buscar "colorImages" : { ... }
                m = re.search(r'colorImages\s*:\s*({.*?})\s*(?:,|\})', text, re.DOTALL)
                if m:
                    try:
                        obj = json.loads(m.group(1))
                        # obj suele ser { variantKey: [ {hiRes, large, main}, ... ], ... }
                        if isinstance(obj, dict):
                            for key, arr in obj.items():
                                if isinstance(arr, list):
                                    for imgobj in arr:
                                        if isinstance(imgobj, dict):
                                            if imgobj.get('hiRes'):
                                                var_set.add(imgobj['hiRes'])
                                                imgs_set.add(imgobj['hiRes'])
                                            elif imgobj.get('large'):
                                                var_set.add(imgobj['large'])
                                                imgs_set.add(imgobj['large'])
                                            elif isinstance(imgobj.get('main'), dict):
                                                for u in imgobj['main'].keys():
                                                    var_set.add(u); imgs_set.add(u)
                    except Exception:
                        # fallback regex for urls
                        for url in re.findall(r'https?://m\.media-amazon\.com/[^\'"\s]+', m.group(1)):
                            imgs_set.add(url)

            # general m.media-amazon urls in scripts
            for url in re.findall(r'https?://m\.media-amazon\.com/[^\'"\s]+', text):
                imgs_set.add(url)

        # 5) limpiar/reducir y normalizar miniaturas a versiones SL cuando aplique
        normalized = set()
        for u in imgs_set:
            if not u:
                continue
            uu = u
            # heurísticas: convertir thumbnails US40/SS40 y AC_SX etc a SL1500
            if re.search(r'_AC_US\d+_|_US40_|_SS40_', uu):
                uu = re.sub(r'(_AC_US\d+_|_US40_|_SS40_).*', '_AC_SL1500_.jpg', uu)
            elif re.search(r'_AC_SX\d+_|_AC_SY\d+_', uu):
                uu = re.sub(r'_AC_SX\d+_|_AC_SY\d+_.*', '_AC_SL1500_.jpg', uu)
            normalized.add(uu)

        imagenes_data['all_images'] = list(normalized)
        imagenes_data['variant_images'] = list(var_set)
        if not imagenes_data['main_image'] and imagenes_data['all_images']:
            imagenes_data['main_image'] = imagenes_data['all_images'][0]

        return imagenes_data

    def extraer_variantes_con_imagenes(soup):
        """
        Extrae variantes con estructura similar a la tuya:
        devuelve lista de dicts con keys:
        - tipo
        - valor
        - asin
        - imagen_principal (si se encuentra)
        - imagenes (lista hi-res)
        - disponible (bool)
        """
        import re, json
        variantes_data = []

        # Primero intentar leer colorImages + colorToAsin desde scripts (la forma más fiable)
        scripts = soup.find_all('script')
        color_images_obj = None
        color_to_asin = None

        for s in scripts:
            txt = s.string or s.get_text() or ''
            if not txt:
                continue

            if 'colorImages' in txt and color_images_obj is None:
                m = re.search(r'colorImages\s*:\s*({.*?})\s*,\s*colorToAsin', txt, re.DOTALL)
                if m:
                    try:
                        color_images_obj = json.loads(m.group(1))
                    except:
                        # try more tolerant: find substring between first { after colorImages and the matching }
                        pass

            if 'colorToAsin' in txt and color_to_asin is None:
                m2 = re.search(r'colorToAsin\s*:\s*({.*?})\s*[,}]', txt, re.DOTALL)
                if m2:
                    try:
                        color_to_asin = json.loads(m2.group(1))
                    except:
                        pass

        # Si encontramos color_images_obj, recorrer sus claves (variante keys)
        if color_images_obj and isinstance(color_images_obj, dict):
            for key, arr in color_images_obj.items():
                # key suele ser el nombre literal de la variante (o un token)
                opcion = {
                    'tipo': 'Variante',
                    'valor': key,
                    'asin': None,
                    'imagen_principal': '',
                    'imagenes': [],
                    'disponible': True
                }
                if color_to_asin and key in color_to_asin:
                    opcion['asin'] = color_to_asin[key]

                if isinstance(arr, list):
                    for imgobj in arr:
                        if isinstance(imgobj, dict):
                            if imgobj.get('hiRes'):
                                opcion['imagenes'].append(imgobj['hiRes'])
                                if not opcion['imagen_principal']:
                                    opcion['imagen_principal'] = imgobj['hiRes']
                            elif imgobj.get('large'):
                                opcion['imagenes'].append(imgobj['large'])
                                if not opcion['imagen_principal']:
                                    opcion['imagen_principal'] = imgobj['large']
                            elif isinstance(imgobj.get('main'), dict):
                                for u in imgobj['main'].keys():
                                    opcion['imagenes'].append(u)
                                    if not opcion['imagen_principal']:
                                        opcion['imagen_principal'] = u
                variantes_data.append(opcion)

        # Si no encontramos via scripts, fallback a parsear twister DOM (tu lógica original)
        if not variantes_data:
            twister = soup.find('div', id='twister-plus-inline-twister') or soup.find_all('div', id=re.compile(r'twisterContainer|variation-container'))
            rows = []
            if isinstance(twister, list):
                for t in twister:
                    rows.extend(t.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
            elif twister:
                rows = twister.find_all('div', class_=re.compile(r'inline-twister-row|variation-row'))

            for row in rows:
                tipo_el = row.find('div', class_='dimension-text') or row.find('span', class_='a-color-secondary')
                tipo = tipo_el.get_text(strip=True).replace(':','') if tipo_el else 'Variante'
                opciones = row.find_all('li', class_=re.compile(r'swatch-list-item-text')) or row.find_all('li')
                for opcion_li in opciones:
                    texto_el = opcion_li.find('span', class_=re.compile(r'swatch-title-text-display|swatch-title-text'))
                    valor = texto_el.get_text(strip=True) if texto_el else opcion_li.get('data-value') or opcion_li.get_text(strip=True)
                    asin = opcion_li.get('data-asin') or ''
                    disponible = 'a-button-unavailable' not in ' '.join(opcion_li.get('class') or [])
                    img_el = opcion_li.find('img')
                    imagen_principal = img_el.get('src') if img_el and img_el.get('src') else ''
                    variantes_data.append({
                        'tipo': tipo,
                        'valor': valor,
                        'asin': asin,
                        'imagen_principal': imagen_principal,
                        'imagenes': [imagen_principal] if imagen_principal else [],
                        'disponible': disponible
                    })

        # eliminar duplicados por (tipo, valor)
        seen = set()
        out = []
        for v in variantes_data:
            key = (v.get('tipo'), v.get('valor'))
            if key in seen:
                continue
            seen.add(key)
            out.append(v)

        return out


    def parsear_products(url, price):
        import re
        
        browser.get(url)
        time.sleep(random.randint(3, 5))
        
        # Obtener título y datos básicos
        soup = bs(browser.page_source, 'lxml')
        title = soup.find('span', id='productTitle').get_text(strip=True) if soup.find('span', id='productTitle') else 'Sin título'
        
        #categorias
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
        
        # CAPTURAR IMÁGENES INTERACTIVAMENTE
        todas_las_imagenes = set()
        
        # 1. Capturar imágenes iniciales
        imagenes_data = extraer_imagenes_alta_resolucion(soup)
        if imagenes_data['all_images']:
            todas_las_imagenes.update(imagenes_data['all_images'])
        
        # 2. Interactuar con variantes de colores (si existen)
        try:
            # Buscar botones de variantes de color - MÉTODO CORREGIDO
            color_buttons = browser.find_elements("css selector", 'li[data-asin] button, li[data-asin] input[type="submit"]')
            
            for i, button in enumerate(color_buttons):
                try:
                    # Hacer clic en la variante
                    browser.execute_script("arguments[0].click();", button)
                    time.sleep(random.randint(2, 4))
                    
                    # Capturar imágenes después del cambio
                    soup_temp = bs(browser.page_source, 'lxml')
                    imagenes_temp = extraer_imagenes_alta_resolucion(soup_temp)
                    
                    if imagenes_temp['all_images']:
                        todas_las_imagenes.update(imagenes_temp['all_images'])
                        print(f"  Variante {i+1}: {len(imagenes_temp['all_images'])} imágenes capturadas")
                    
                    # Volver a hacer clic en la primera variante para resetear
                    if i == 0:
                        first_button = color_buttons[0]
                        browser.execute_script("arguments[0].click();", first_button)
                        time.sleep(1)
                        
                except Exception as e:
                    print(f"  Error al interactuar con variante {i+1}: {str(e)}")
                    continue
                    
        except Exception as e:
            print(f"  Error interactuando con variantes: {str(e)}")
        
        # 3. Navegar por las miniaturas de imágenes
        try:
            thumbnails = browser.find_elements("css selector", 'ul.a-button-list img[src]')
            
            for i, thumb in enumerate(thumbnails):
                try:
                    # Hacer clic en la miniatura
                    browser.execute_script("arguments[0].click();", thumb)
                    time.sleep(1)
                    
                    # Capturar imagen actual
                    soup_temp = bs(browser.page_source, 'lxml')
                    main_img = soup_temp.find('img', id='landingImage')
                    if main_img and main_img.get('src'):
                        todas_las_imagenes.add(main_img['src'])
                    
                    # Extraer de data-a-dynamic-image
                    if main_img and main_img.get('data-a-dynamic-image'):
                        try:
                            dynamic_images = json.loads(main_img['data-a-dynamic-image'])
                            for img_url in dynamic_images.keys():
                                todas_las_imagenes.add(img_url)
                        except:
                            pass
                            
                except Exception as e:
                    print(f"  Error al navegar miniatura {i+1}: {str(e)}")
                    continue
                    
        except Exception as e:
            print(f"  Error navegando miniaturas: {str(e)}")
        
        # Convertir set a lista y filtrar
        imagenes_finales = []
        for img_url in todas_las_imagenes:
            if img_url and not any(patron in img_url for patron in ['_AC_US40_', '_AC_SR38,50_', 'thumbnail']):
                imagenes_finales.append(img_url)
        
        imagenes_str = ",".join(imagenes_finales) if imagenes_finales else None
        imagen_principal = imagenes_finales[0] if imagenes_finales else None
        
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
        
        print(f"  Total imágenes capturadas: {len(imagenes_finales)}")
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