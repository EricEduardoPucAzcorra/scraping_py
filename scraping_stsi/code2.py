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
from selenium.webdriver.support.ui import Select
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, WebDriverException
import requests

# Configurar logging para mensajes informativos
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraping_etsy.log'),
        logging.StreamHandler()
    ]
)

# Desactivar logs demasiado verbosos
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('selenium').setLevel(logging.WARNING)
logging.getLogger('undetected_chromedriver').setLevel(logging.WARNING)

def safe_get(browser, url, max_retries=3):
    """Intenta cargar una URL con reintentos."""
    for attempt in range(max_retries):
        try:
            browser.get(url)
            time.sleep(random.uniform(2, 4))  # Reducido ligeramente

            # Detectar antibots o errores comunes de carga en Etsy
            if "Something went wrong" in browser.page_source or "Robot Check" in browser.page_source:
                logging.warning(f"Error o posible bloqueo en intento {attempt + 1} para {url}")
                time.sleep(random.uniform(10, 15))  # Esperar más si hay bloqueo
                continue
            
            return True

        except Exception as e:
            logging.error(f"Error al cargar la página (intento {attempt + 1}): {e}")
            time.sleep(random.uniform(8, 12))  # Esperar más entre reintentos
    
    logging.error(f"Fallo al cargar la URL después de {max_retries} intentos: {url}")
    return False

def verificar_conexion_browser(browser):
    """Verifica si el navegador sigue funcionando."""
    try:
        # Intentar obtener el título actual
        browser.title
        return True
    except:
        return False

def reiniciar_browser_si_necesario(browser, version_main=142):
    """Reinicia el navegador si hay problemas de conexión."""
    try:
        browser.quit()
    except:
        pass
    
    time.sleep(5)
    
    # Configurar opciones para mayor estabilidad
    options = uc.ChromeOptions()
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-extensions')
    options.add_argument('--disable-popup-blocking')
    options.add_argument('--ignore-certificate-errors')
    options.add_argument('--disable-web-security')
    options.add_argument('--allow-running-insecure-content')
    
    nuevo_browser = uc.Chrome(
        version_main=version_main,
        options=options,
        driver_executable_path=r'C:\Users\Usuario\appdata\roaming\undetected_chromedriver\undetected_chromedriver.exe'
    )
    
    nuevo_browser.set_page_load_timeout(45)  # Aumentar timeout
    nuevo_browser.set_script_timeout(30)
    
    return nuevo_browser

# --------------------------------------------------------------------------------
# FUNCIONES PARA CAPTURAR IMÁGENES POR VARIANTE
# --------------------------------------------------------------------------------

def buscar_imagen_por_variante_static(soup, nombre_variante):
    """
    Busca la imagen específica para una variante sin interactuar con la página.
    """
    try:
        nombre_variante_lower = nombre_variante.lower()
        
        # 1. Buscar en thumbnails que tienen etiquetas descriptivas
        thumbnails = soup.find_all('li', {'data-carousel-pagination-item': True})
        
        for thumb in thumbnails:
            img_tag = thumb.find('img')
            if img_tag:
                alt_text = img_tag.get('alt', '').lower()
                aria_label = thumb.get('aria-label', '').lower()
                
                # Verificar si el nombre de la variante aparece en el texto
                if (nombre_variante_lower in alt_text or 
                    nombre_variante_lower in aria_label or
                    f" {nombre_variante_lower} " in f" {alt_text} " or
                    f" {nombre_variante_lower} " in f" {aria_label} "):
                    
                    # Obtener data-index del thumbnail
                    data_index = thumb.get('data-index', '')
                    if data_index:
                        # Buscar el pane correspondiente
                        carousel_pane = soup.find('li', {
                            'data-carousel-pane': True,
                            'data-index': data_index
                        })
                        
                        if carousel_pane:
                            img_main = carousel_pane.find('img')
                            if img_main:
                                img_url = img_main.get('data-src-zoom-image') or img_main.get('src')
                                if img_url:
                                    # Convertir a tamaño completo
                                    if 'il_794xN' in img_url:
                                        img_url = img_url.replace('il_794xN', 'il_fullxfull')
                                    elif 'il_1588xN' in img_url:
                                        img_url = img_url.replace('il_1588xN', 'il_fullxfull')
                                    return img_url
        
        # 2. Buscar directamente en paneles por texto en alt
        carousel_panes = soup.find_all('li', {'data-carousel-pane': True})
        
        for pane in carousel_panes:
            img_tag = pane.find('img')
            if img_tag:
                alt_text = img_tag.get('alt', '').lower()
                if nombre_variante_lower in alt_text:
                    img_url = img_tag.get('data-src-zoom-image') or img_tag.get('src')
                    if img_url:
                        # Convertir a tamaño completo
                        if 'il_794xN' in img_url:
                            img_url = img_url.replace('il_794xN', 'il_fullxfull')
                        elif 'il_1588xN' in img_url:
                            img_url = img_url.replace('il_1588xN', 'il_fullxfull')
                        return img_url
        
        return None
        
    except Exception as e:
        logging.error(f"Error en búsqueda estática para {nombre_variante}: {e}")
        return None

def buscar_imagen_interactivamente(browser, nombre_variante, max_intentos=2):
    """
    Busca imagen interactuando con el selector de variantes.
    """
    for intento in range(max_intentos):
        try:
            # Verificar conexión antes de proceder
            if not verificar_conexion_browser(browser):
                logging.warning("Navegador no responde, saltando búsqueda interactiva")
                return None
            
            # Guardar estado actual
            current_url = browser.current_url
            
            # Buscar el select de variantes con reintentos
            variation_select_element = None
            try:
                variation_select_element = browser.find_element(By.CSS_SELECTOR, 'select[id*="variation-selector"]')
            except:
                try:
                    variation_select_element = browser.find_element(By.CSS_SELECTOR, 'select.wt-select__element')
                except:
                    logging.info(f"No se encontró selector de variantes para {nombre_variante}")
                    return None
            
            if not variation_select_element:
                return None
            
            # Crear objeto Select
            select = Select(variation_select_element)
            
            # Encontrar y seleccionar la opción
            selected_option = None
            option_to_select = None
            
            for option in select.options:
                option_text = option.text.strip()
                if nombre_variante.lower() in option_text.lower() and option_text:
                    option_value = option.get_attribute('value')
                    if option_value:  # Asegurarse de que no sea la opción vacía
                        option_to_select = option_value
                        selected_option = option_text
                        break
            
            if not option_to_select:
                return None
            
            # Seleccionar la opción usando JavaScript (más estable)
            try:
                browser.execute_script(f"""
                    var select = arguments[0];
                    select.value = arguments[1];
                    var event = new Event('change', {{ bubbles: true }});
                    select.dispatchEvent(event);
                """, variation_select_element, option_to_select)
            except:
                # Fallback a método tradicional
                select.select_by_value(option_to_select)
            
            # Esperar a que se actualice la imagen (con timeout)
            time.sleep(2.5)  # Reducido de 3 a 2.5 segundos
            
            # Buscar imagen actualizada
            new_soup = bs(browser.page_source, 'lxml')
            
            # Buscar pane visible (sin wt-display-none)
            visible_panes = new_soup.find_all('li', {
                'data-carousel-pane': True,
                'class': lambda x: not x or 'wt-display-none' not in x
            })
            
            for pane in visible_panes:
                img_tag = pane.find('img')
                if img_tag:
                    img_url = img_tag.get('data-src-zoom-image') or img_tag.get('src')
                    if img_url:
                        # Convertir a tamaño completo
                        if 'il_794xN' in img_url:
                            img_url = img_url.replace('il_794xN', 'il_fullxfull')
                        elif 'il_1588xN' in img_url:
                            img_url = img_url.replace('il_1588xN', 'il_fullxfull')
                        
                        # Volver a la página original (más rápido)
                        try:
                            browser.execute_script("window.history.back();")
                            time.sleep(1)
                        except:
                            try:
                                browser.get(current_url)
                                time.sleep(1)
                            except:
                                pass
                        
                        return img_url
            
            # Si no se encontró, volver a la página original
            try:
                browser.get(current_url)
                time.sleep(1.5)
            except:
                pass
            
            return None
            
        except Exception as e:
            logging.warning(f"Intento {intento + 1} fallado para {nombre_variante}: {type(e).__name__}")
            if intento < max_intentos - 1:
                time.sleep(3)
                continue
            else:
                logging.error(f"Error en búsqueda interactiva para {nombre_variante}: {e}")
                return None
    
    return None

def extraer_variantes_con_imagenes(browser, soup, max_variantes_interactivas=2):
    """
    Extrae variantes con sus imágenes asociadas.
    """
    try:
        variantes = []
        
        # 1. Buscar selectores de variantes
        variation_selects = soup.find_all('select', class_='wt-select__element')
        
        if not variation_selects:
            return []
        
        # Usar el primer selector (generalmente es el de color)
        variation_select = variation_selects[0]
        
        # Determinar nombre del atributo
        atributo_nombre = "Color"  # Por defecto
        label_tag = variation_select.find_previous('label', class_='wt-label')
        if label_tag:
            span_label = label_tag.find('span', attrs={'data-label': True})
            if span_label:
                atributo_nombre = span_label.get_text(strip=True)
            else:
                atributo_nombre = label_tag.get_text(strip=True).replace(':', '')
        
        # Obtener todas las opciones
        options = variation_select.find_all('option')
        
        # Limitar el número de opciones a procesar para no sobrecargar
        options_limitadas = options[:15]  # Máximo 15 opciones
        
        variantes_procesadas = 0
        variantes_con_imagen_interactiva = 0
        
        for option in options_limitadas:
            option_text = option.get_text(strip=True)
            option_value = option.get('value', '')
            
            # Saltar opciones vacías o de selección
            if (not option_text or not option_value or 
                option_text.lower() in ['selecciona una opción', 'select an option', 'elige una opción']):
                continue
            
            # Extraer precio si está en paréntesis
            price_match = re.search(r'\((.*?)\)', option_text)
            if price_match:
                precio_variacion = price_match.group(1).strip()
                opcion_nombre = option_text.replace(f'({price_match.group(1)})', '').strip()
            else:
                precio_variacion = None
                opcion_nombre = option_text
            
            # Buscar imagen asociada estáticamente
            imagen_variante = buscar_imagen_por_variante_static(soup, opcion_nombre)
            
            # Solo intentar interactivamente si:
            # 1. No se encontró imagen estática
            # 2. No es la opción seleccionada por defecto
            # 3. No hemos excedido el límite de interacciones
            if (not imagen_variante and 
                option.get('selected') is None and
                variantes_con_imagen_interactiva < max_variantes_interactivas):
                
                logging.info(f"Intentando búsqueda interactiva para: {opcion_nombre}")
                imagen_variante = buscar_imagen_interactivamente(browser, opcion_nombre)
                if imagen_variante:
                    variantes_con_imagen_interactiva += 1
            
            variantes.append({
                'atributo': atributo_nombre,
                'valor': opcion_nombre,
                'precio': precio_variacion,
                'imagen': imagen_variante,
                'option_value': option_value
            })
            
            variantes_procesadas += 1
            
            # Pequeña pausa para no sobrecargar
            if variantes_procesadas % 5 == 0:
                time.sleep(0.5)
        
        logging.info(f"Variantes procesadas: {len(variantes)} (interactivas: {variantes_con_imagen_interactiva})")
        return variantes
        
    except Exception as e:
        logging.error(f"Error extrayendo variantes con imágenes: {e}")
        return []

def capturar_imagenes_producto_inteligente(browser, soup):
    """
    Captura imágenes del producto de forma inteligente.
    Maneja todos los casos: con galería, sin galería, con variantes, sin variantes.
    """
    try:
        imagenes = []
        urls_vistas = set()
        
        # 1. Primero verificar si hay galería (carrusel)
        tiene_galeria = False
        
        # Verificar elementos de galería
        carousel_panes = soup.find_all('li', {'data-carousel-pane': True})
        thumbnails = soup.find_all('li', {'data-carousel-pagination-item': True})
        
        if carousel_panes or thumbnails:
            tiene_galeria = True
        
        if tiene_galeria:
            # Caso 1: Producto con galería
            # Buscar en los paneles del carrusel
            for pane in carousel_panes:
                img_tag = pane.find('img')
                if img_tag:
                    img_url = img_tag.get('data-src-zoom-image') or img_tag.get('src')
                    
                    if img_url and img_url not in urls_vistas:
                        # Convertir a tamaño completo si es posible
                        if 'il_794xN' in img_url:
                            full_url = img_url.replace('il_794xN', 'il_fullxfull')
                        elif 'il_1588xN' in img_url:
                            full_url = img_url.replace('il_1588xN', 'il_fullxfull')
                        else:
                            full_url = img_url
                        
                        # Filtrar miniaturas
                        if not ('75x75' in full_url or '_75x75' in full_url):
                            imagenes.append(full_url)
                            urls_vistas.add(full_url)
            
            # Si hay pocas imágenes, buscar en otros lugares
            if len(imagenes) < 3:
                # Buscar imágenes con data-src-zoom-image directamente
                zoom_images = soup.find_all('img', {'data-src-zoom-image': True})
                for img in zoom_images:
                    img_url = img.get('data-src-zoom-image')
                    if img_url and img_url not in urls_vistas:
                        if not ('75x75' in img_url or '_75x75' in img_url):
                            imagenes.append(img_url)
                            urls_vistas.add(img_url)
        
        else:
            # Caso 2: Producto SIN galería (imagen única o simple)
            logging.info("  Producto sin galería, buscando imagen principal...")
            
            # 1. Buscar imagen principal
            main_image_selectors = [
                'img[data-perf-group="main-product-image"]',
                'img.wt-max-width-full',
                'img.carousel-image',
                'img[alt*="100%"]',
                'img[alt*="Algodón"]',
                'div[data-carousel-pane] img',
                'div.listing-page-image-carousel img'
            ]
            
            # Intentar diferentes selectores
            for selector in main_image_selectors:
                if not imagenes:
                    img_tags = soup.select(selector)
                    for img_tag in img_tags:
                        img_url = img_tag.get('src') or img_tag.get('data-src')
                        if img_url and img_url not in urls_vistas:
                            # Convertir a tamaño completo
                            if 'il_794xN' in img_url:
                                full_url = img_url.replace('il_794xN', 'il_fullxfull')
                            elif 'il_1588xN' in img_url:
                                full_url = img_url.replace('il_1588xN', 'il_fullxfull')
                            elif 'il_570xN' in img_url:
                                full_url = img_url.replace('il_570xN', 'il_fullxfull')
                            else:
                                full_url = img_url
                            
                            if not ('75x75' in full_url or '_75x75' in full_url):
                                imagenes.append(full_url)
                                urls_vistas.add(full_url)
                                break
            
            # 2. Si aún no hay imágenes, buscar cualquier imagen grande
            if not imagenes:
                all_imgs = soup.find_all('img')
                for img_tag in all_imgs:
                    img_url = img_tag.get('src')
                    if img_url and img_url not in urls_vistas:
                        # Filtrar miniaturas y logos pequeños
                        if (not '75x75' in img_url and 
                            not '_75x75' in img_url and
                            not 'etsystatic.com/images/small' in img_url and
                            not 'profile' in img_url.lower() and
                            not 'avatar' in img_url.lower() and
                            not 'logo' in img_url.lower()):
                            
                            # Convertir a tamaño completo si es posible
                            if 'il_794xN' in img_url:
                                full_url = img_url.replace('il_794xN', 'il_fullxfull')
                            elif 'il_1588xN' in img_url:
                                full_url = img_url.replace('il_1588xN', 'il_fullxfull')
                            else:
                                full_url = img_url
                            
                            imagenes.append(full_url)
                            urls_vistas.add(full_url)
                            break
        
        # 3. Si todavía no hay imágenes, usar imagen de la búsqueda
        if not imagenes:
            # Buscar cualquier imagen con data-src-zoom-image como último recurso
            last_resort_imgs = soup.find_all('img', {'data-src-zoom-image': True})
            for img_tag in last_resort_imgs:
                img_url = img_tag.get('data-src-zoom-image')
                if img_url and img_url not in urls_vistas:
                    imagenes.append(img_url)
                    urls_vistas.add(img_url)
                    break
        
        # 4. Limitar a máximo 10 imágenes
        return list(imagenes)[:10]
        
    except Exception as e:
        logging.error(f"Error capturando imágenes del producto: {e}")
        return []

# --------------------------------------------------------------------------------
# FUNCION DE SCRAPING ADAPTADA PARA ETSY (simplificada)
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

# --------------------------------------------------------------------------------
# FUNCIONES AUXILIARES (mantenidas igual)
# --------------------------------------------------------------------------------

def extraer_slug_listing_id(url):
    """Extrae slug e ID del listing desde la URL."""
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
    """Busca la marca/tienda del producto."""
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
    """Extrae precios actuales y originales."""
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
    """Extrae categoría y subcategoría."""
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
                subcategoria = unique_texts[-2]
    
    return categoria, subcategoria

# --------------------------------------------------------------------------------
# LÓGICA PRINCIPAL DEL SCRIPT - CON MANEJO DE ERRORES MEJORADO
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

    # Inicializar navegador con opciones optimizadas
    print("Inicializando navegador...")
    options = uc.ChromeOptions()
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-extensions')
    
    browser = uc.Chrome(
        version_main=142,
        options=options,
        driver_executable_path=r'C:\Users\Usuario\appdata\roaming\undetected_chromedriver\undetected_chromedriver.exe'
    )
    
    browser.set_page_load_timeout(45)
    browser.set_script_timeout(30)
    
    all_products = []
    pages_processed = 0 

    # Analizar la URL base para manipular los parámetros de paginación
    parsed_url = urlparse(url_search)
    query_params = parse_qs(parsed_url.query)
        
    # Construir la URL base (esquema, host, ruta)
    base_path = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
        
    # Mantener parámetros importantes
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
                time.sleep(random.uniform(4, 8))  # Reducido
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
        
        # Variable para controlar reinicios
        productos_procesados_exitosamente = 0
        max_productos_sin_reinicio = 15  # Reiniciar después de 15 productos
        
        for i, product in enumerate(unique_products, 1):  
            print(f"\n[{i}/{len(unique_products)}] Procesando: {product['title'][:50]}...")
            
            # Verificar si necesitamos reiniciar el navegador
            if productos_procesados_exitosamente >= max_productos_sin_reinicio:
                print("  Reiniciando navegador para mayor estabilidad...")
                browser = reiniciar_browser_si_necesario(browser, version_main=142)
                productos_procesados_exitosamente = 0
            
            try:
                # Intentar cargar la página con manejo de errores
                for intento in range(2):
                    try:
                        browser.get(product['url'])
                        time.sleep(random.uniform(2, 4))  # Reducido
                        break
                    except Exception as e:
                        if intento == 0:
                            logging.warning(f"Error cargando producto (intento {intento + 1}): {e}")
                            time.sleep(5)
                        else:
                            raise
                
                soup = bs(browser.page_source, 'lxml')
                
                # Título
                title = soup.find('h1', attrs={'data-buy-box-listing-title': 'true'})
                title = title.get_text(strip=True) if title else product['title']
                
                # Categorías
                categoria, subcategoria = extraer_categorias(soup)

                # Descripción
                descripcion = 'Sin descripción'
                description_tag = soup.find('p', attrs={'data-product-details-description-text-content': True})
                if description_tag:
                    descripcion = description_tag.get_text(separator=' ', strip=True)

                # Extraer variantes con imágenes (modo seguro)
                print("  Extrayendo variantes...")
                variantes = []
                try:
                    if verificar_conexion_browser(browser):
                        variantes = extraer_variantes_con_imagenes(browser, soup, max_variantes_interactivas=1)  # Reducido a 1
                    else:
                        logging.warning("Navegador no responde, saltando extracción de variantes")
                except Exception as e:
                    logging.error(f"Error extrayendo variantes: {e}")
                
                # Determinar si hay imágenes diferentes por variante
                tiene_variantes_con_imagenes = False
                imagenes_por_variante = {}
                
                if variantes:
                    # Verificar si hay imágenes diferentes por variante
                    imagenes_variantes = [v.get('imagen') for v in variantes if v.get('imagen')]
                    imagenes_unicas = [img for img in imagenes_variantes if img]
                    
                    if len(set(imagenes_unicas)) > 1:  # Si hay al menos 2 imágenes diferentes
                        tiene_variantes_con_imagenes = True
                    
                    # Crear diccionario de imágenes por variante
                    for variante in variantes:
                        if variante.get('imagen'):
                            imagenes_por_variante[variante['valor']] = variante['imagen']
                
                # Capturar imágenes del producto de forma inteligente
                print("  Capturando imágenes...")
                imagenes_galeria = []
                try:
                    imagenes_galeria = capturar_imagenes_producto_inteligente(browser, soup)
                except Exception as e:
                    logging.error(f"Error capturando imágenes: {e}")
                
                # Preparar cadena de imágenes para la columna Images
                if imagenes_galeria:
                    imagenes_str = ", ".join(imagenes_galeria[:10])  # Máximo 10 imágenes
                    print(f"  Imágenes capturadas: {len(imagenes_galeria)}")
                else:
                    # Usar imagen de la búsqueda como respaldo
                    imagenes_str = product['image_url'] if product.get('image_url') else ""
                    print(f"  Usando imagen principal de búsqueda")
                
                # Extraer otros datos
                slug, listing_id = extraer_slug_listing_id(product['url'])
                marca_tienda, materiales_producto = buscar_marca_completa(soup)
                prices = extraer_precios_etsy(soup)
                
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
                    'Image': product['image_url'] if product.get('image_url') else (imagenes_galeria[0] if imagenes_galeria else ""),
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
                
                if variantes and tiene_variantes_con_imagenes:
                    # Producto padre (sin variantes)
                    s_variant_data = base_data.copy()
                    s_variant_data['Import Type'] = 'product'
                    productos = pd.DataFrame([s_variant_data]) 
                    
                    # Variantes con imágenes específicas
                    products_v_data = []
                    for v in variantes:
                        variant_data = base_data.copy()                
                        variant_data['Product Attributes'] = f"{v['atributo']}: {v['valor']}"
                        variant_data['Price Variation'] = v['precio'] if v['precio'] else 0.00
                        variant_data['Import Type'] = 'variation'
                        
                        # Usar imagen específica de la variante si existe
                        if v.get('imagen'):
                            variant_data['Image'] = v['imagen']
                            variant_data['Images'] = v['imagen']
                        else:
                            # Usar primera imagen de la galería
                            variant_data['Images'] = imagenes_galeria[0] if imagenes_galeria else ""
                        
                        products_v_data.append(variant_data)
                    
                    productos_v = pd.DataFrame(products_v_data)
                
                elif variantes:  # Variantes pero sin imágenes diferentes
                    # Producto padre
                    s_variant_data = base_data.copy()
                    s_variant_data['Import Type'] = 'product'
                    productos = pd.DataFrame([s_variant_data])
                    
                    # Variantes (todas con las mismas imágenes)
                    products_v_data = []
                    for v in variantes:
                        variant_data = base_data.copy()                
                        variant_data['Product Attributes'] = f"{v['atributo']}: {v['valor']}"
                        variant_data['Price Variation'] = v['precio'] if v['precio'] else 0.00
                        variant_data['Import Type'] = 'variation'
                        products_v_data.append(variant_data)
                    
                    productos_v = pd.DataFrame(products_v_data)
                
                else:  # Sin variantes
                    s_variant_data = base_data.copy()
                    s_variant_data['Import Type'] = 'product'
                    productos = pd.DataFrame([s_variant_data])
                
                # Agregar a DataFrames finales
                if not productos.empty:
                    df_products = pd.concat([df_products, productos], ignore_index=True)
                
                if not productos_v.empty:
                    df_products_v = pd.concat([df_products_v, productos_v], ignore_index=True)
                
                print(f"  ✓ Producto procesado (Variantes: {len(variantes)}, Imágenes: {len(imagenes_galeria)})")
                productos_procesados_exitosamente += 1
                
            except Exception as e:
                print(f"  ✗ Error procesando producto: {str(e)[:100]}")
                logging.error(f"Error detallado: {e}")
                
                # Intentar reiniciar el navegador si hay errores graves
                if "ConnectionResetError" in str(e) or "NewConnectionError" in str(e):
                    print("  Error de conexión detectado, reiniciando navegador...")
                    try:
                        browser = reiniciar_browser_si_necesario(browser, version_main=142)
                        productos_procesados_exitosamente = 0
                    except:
                        pass
            
            # Pausa entre productos
            if i < len(unique_products):
                wait_time = random.randint(2, 4)  # Reducido
                time.sleep(wait_time)
        
        # Cerrar navegador
        try:
            browser.quit()
        except:
            pass
        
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
        try:
            df_products.to_csv(f'{namefile_sin_variantes}-cv.csv', index=False, sep=';', encoding='utf-16')
            df_products_v.to_csv(f'{namefile_con_variantes}-cv.csv', index=False, sep=';', encoding='utf-16')
        except Exception as e:
            logging.error(f"Error guardando archivos: {e}")
            # Intentar guardar con encoding alternativo
            df_products.to_csv(f'{namefile_sin_variantes}-cv.csv', index=False, sep=';', encoding='utf-8')
            df_products_v.to_csv(f'{namefile_con_variantes}-cv.csv', index=False, sep=';', encoding='utf-8')

        csv_files = []
        if os.path.exists(f"{namefile_sin_variantes}-cv.csv"):
            csv_files.append(f"{namefile_sin_variantes}-cv.csv")
        if os.path.exists(f"{namefile_con_variantes}-cv.csv"):
            csv_files.append(f"{namefile_con_variantes}-cv.csv")

        # Convertir CSV → XLS
        for archivo_csv in csv_files:
            try:
                archivo_xls = archivo_csv.replace("-cv.csv", ".xls")
                df = pd.read_csv(archivo_csv, sep=";", encoding="utf-16", engine="python")
                df.to_excel(archivo_xls, index=False, engine="openpyxl", sheet_name="Propiedades")
            except:
                try:
                    df = pd.read_csv(archivo_csv, sep=";", encoding="utf-8", engine="python")
                    df.to_excel(archivo_xls, index=False, engine="openpyxl", sheet_name="Propiedades")
                except Exception as e:
                    logging.error(f"Error convirtiendo {archivo_csv}: {e}")

        # Borrar CSV
        for archivo_csv in csv_files:
            try:
                os.remove(archivo_csv)
            except:
                pass

        print(f"\n¡Archivos generados correctamente!")
        print(f"Productos SIN variantes: {len(df_products)}")
        print(f"Productos CON variantes: {len(df_products_v)}")
        
    else:
        print("\nScraping completado, pero no se encontraron productos.")
        try:
            browser.quit()
        except:
            pass