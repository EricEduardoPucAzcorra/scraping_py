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
    #url_search = input("Ingresa la URL base de Amazon (incluyendo paginación): ")
    while True:
        url_search = input("Ingresa la URL base de Amazon (incluyendo paginación): ").strip()
        
        if url_search != "":
            break
        else:
            print("Debes ingresar una URL válida.\n")
    #https://www.amazon.com.mx/s?i=electronics&rh=n%3A9482558011&s=popularity-rank&fs=true
    url_base = "https://www.amazon.com.mx"
    max_pages = input("Número máximo de páginas a scrapear (default 1): ").strip()
    max_pages = int(max_pages) if max_pages.isdigit() else 1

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
    
    def extraer_variantes_con_precio(soup):
        import re
        variantes = []

        # Buscar contenedores como en tu función original
        contenedores = []
        contenedores.extend(soup.find_all('div', id='twister-plus-inline-twister'))
        contenedores.extend(soup.find_all('div', id=re.compile(r'twisterContainer|variation-container')))
        
        if not contenedores:
            contenedores.extend(soup.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
        else:
            nuevos_contenedores = []
            for contenedor in contenedores:
                nuevos_contenedores.extend(contenedor.find_all('div', class_=re.compile(r'inline-twister-row|variation-row')))
            contenedores = nuevos_contenedores

        # Procesar cada fila de variantes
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

                # EXTRAER PRECIO DE LA VARIANTE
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
                    variantes.append({
                        "atributo": atributo_nombre,
                        "valor": nombre,
                        "asin": asin,
                        "price": price
                    })

        return variantes

    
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
    
    def capturar_imagenes_interactivo(browser, url):
        """Navega por variantes y captura imágenes haciendo clic en miniaturas del modal"""
        # print("  Iniciando captura interactiva...")
        todas_imagenes = set()
        
        # 1. Cargar página principal
        browser.get(url)
        time.sleep(3)
        
        # 2. BUSCAR VARIANTES
        selectores_variantes = [
            'li[data-asin] button',
            'li[data-asin] input[type="submit"]',
            '.swatchSelector button',
            '#variation_color_name li button',
            '.twisterSwatchItem button'
        ]
        
        botones_variantes = []
        for selector in selectores_variantes:
            try:
                botones = browser.find_elements("css selector", selector)
                for boton in botones:
                    if boton.is_displayed() and boton.is_enabled():
                        if "a-button-selected" not in boton.get_attribute("class"):
                            botones_variantes.append(boton)
            except:
                continue
        
        # Eliminar duplicados
        botones_unicos = []
        vistos = set()
        for boton in botones_variantes:
            html = boton.get_attribute('outerHTML')
            if html not in vistos:
                vistos.add(html)
                botones_unicos.append(boton)
        
        # print(f"  Encontradas {len(botones_unicos)} variantes")
        
        # 3. PROCESAR PRODUCTO PRINCIPAL PRIMERO
        # print("  Procesando producto principal...")
        imagenes_principales = procesar_modal_imagenes(browser, "principal")
        todas_imagenes.update(imagenes_principales)
        # print(f"    Producto principal: {len(imagenes_principales)} imágenes capturadas")
        
        # 4. PROCESAR CADA VARIANTE
        if len(botones_unicos) > 0:
            for idx, boton_variante in enumerate(botones_unicos[:8]):
                try:
                    # print(f"  Procesando variante {idx + 1}/{len(botones_unicos)}...")
                    
                    # Hacer clic en la variante
                    browser.execute_script("arguments[0].click();", boton_variante)
                    time.sleep(4)  # Más tiempo para que cargue completamente la variante
                    
                    # Verificar que la variante cambió
                    try:
                        # Buscar algún indicador de que cambió (precio, imagen, etc.)
                        soup_temp = bs(browser.page_source, 'lxml')
                        img_actual = soup_temp.find('img', id='landingImage')
                        if img_actual and img_actual.get('src'):
                            print(f"    Variante {idx + 1} cargada correctamente")
                    except:
                        print(f"    Advertencia: No se pudo verificar cambio en variante {idx + 1}")
                    
                    # Procesar imágenes de esta variante específica
                    imagenes_variante = procesar_modal_imagenes(browser, f"variante_{idx+1}")
                    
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
        
        # 5. FILTRAR IMÁGENES FINALES (solo alta calidad)
        imagenes_finales = []
        for img_url in todas_imagenes:
            if (img_url and 
                not any(patron in img_url for patron in [
                    '_AC_US40_', '_AC_SR38,50_', 'thumbnail', '_SS40_', 
                    '_SX38_', '_SY50_', '_US100_', '_AC_US50_', '_US50_'
                ]) and
                any(calidad in img_url for calidad in ['_SL1500_', '_SL1000_', '_SL500_', 'fullscreen'])
            ):
                imagenes_finales.append(img_url)
        
        # print(f"  Captura completada: {len(imagenes_finales)} imágenes únicas de alta calidad")
        return imagenes_finales

    def procesar_modal_imagenes(browser, nombre_variante):
        """Abre el modal y captura TODAS las imágenes navegando por las miniaturas"""
        imagenes_capturadas = set()
        
        try:
            # Abrir modal
            selectores_imagen_modal = [
                '#landingImage',
                '#main-image-container img',
                '#imgTagWrapperId img',
                '.a-button-front img'
            ]
            
            modal_abierto = False
            for selector in selectores_imagen_modal:
                try:
                    img_element = browser.find_element("css selector", selector)
                    if img_element.is_displayed():
                        print(f"      [{nombre_variante}] Abriendo modal...")
                        browser.execute_script("arguments[0].click();", img_element)
                        time.sleep(3)
                        modal_abierto = True
                        break
                except:
                    continue
            
            if not modal_abierto:
                print(f"      [{nombre_variante}] No se pudo abrir el modal")
                return imagenes_capturadas
            
            # Capturar PRIMERA imagen del modal
            soup_modal = bs(browser.page_source, 'lxml')
            img_principal = soup_modal.find('img', class_='fullscreen')
            
            if img_principal and img_principal.get('src'):
                src_principal = img_principal['src']
                # Convertir a alta resolución si es necesario
                if '_SL1500_' not in src_principal:
                    src_principal = src_principal.replace('_SX', '_SL1500_').replace('_SY', '_SL1500_').replace('_AC_', '_SL1500_')
                imagenes_capturadas.add(src_principal)
                print(f"      [{nombre_variante}] Imagen principal: {os.path.basename(src_principal)}")
            
            # Buscar TODAS las miniaturas
            miniaturas = browser.find_elements("css selector", '.ivThumb')
            # print(f"      [{nombre_variante}] {len(miniaturas)} miniaturas encontradas")
            
            # Navegar por CADA miniatura
            for i, miniatura in enumerate(miniaturas):
                try:
                    if miniatura.is_displayed() and miniatura.is_enabled():
                        # Hacer clic en la miniatura
                        browser.execute_script("arguments[0].click();", miniatura)
                        time.sleep(2.5)
                        
                        # Capturar imagen actual
                        soup_actual = bs(browser.page_source, 'lxml')
                        img_actual = soup_actual.find('img', class_='fullscreen')
                        
                        if img_actual and img_actual.get('src'):
                            src_actual = img_actual['src']
                            # Convertir a alta resolución
                            if '_SL1500_' not in src_actual:
                                src_actual = src_actual.replace('_SX', '_SL1500_').replace('_SY', '_SL1500_').replace('_AC_', '_SL1500_')
                            
                            if src_actual not in imagenes_capturadas:
                                imagenes_capturadas.add(src_actual)
                                print(f"        [{nombre_variante}] Miniatura {i+1}: NUEVA - {os.path.basename(src_actual)}")
                            else:
                                print(f"        [{nombre_variante}] Miniatura {i+1}: REPETIDA")
                        else:
                            print(f"        [{nombre_variante}] Miniatura {i+1}: Sin imagen")
                            
                except Exception as e:
                    print(f"        [{nombre_variante}] Error miniatura {i+1}: {str(e)}")
                    continue
            
            # Cerrar modal
            try:
                cerrar = browser.find_element("css selector", '.a-button-close, .a-icon-close')
                browser.execute_script("arguments[0].click();", cerrar)
                time.sleep(1)
            except:
                pass
                    
        except Exception as e:
            print(f"    [{nombre_variante}] Error en modal: {str(e)}")
        
        return imagenes_capturadas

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
        # variantes = extraer_variantes(soup)
        variantes = extraer_variantes_con_precio(soup)
        
        # CAPTURAR IMÁGENES INTERACTIVAMENTE (NAVEGANDO POR VARIANTES Y MODALES)
        print("  Iniciando captura interactiva por variantes...")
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
        
        # DataFrame base (solo productos SIN variantes)
        productos = pd.DataFrame()
        
        # DataFrame variantes (solo productos CON variantes)
        productos_v = pd.DataFrame()
        
        if variantes:
            # Si tiene variantes, va solo a df_products_v
            products_v_data = []
            for v in variantes:
                variant_data = base_data.copy()
                variant_data['Product Attributes'] = f"{v['atributo']}: {v['valor']}"
                variant_data['Price Variation'] = v['price'] if v['price'] else 0
                # variant_data['Price Variation'] = 0.00
                # variant_data['Product Attributes'] = variante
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
    
    # namefile_sin_variantes = input("Nombre del archivo de productos SIN variantes (sin extensión): ")
    # namefile_con_variantes = input("Nombre del archivo de productos CON variantes (sin extensión): " )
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