
"""
Bot de Scraping de Ofertas Laborales - Versión Simplificada y Configurable
Enfoque: URLs fácilmente modificables + Logging detallado + Modo debug visual

Requisitos:
pip install selenium webdriver-manager requests pandas openpyxl
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import json
import pandas as pd
from datetime import datetime
import requests
from pathlib import Path

# ==================== CONFIGURACIÓN CENTRALIZADA ====================
# ⚠️ MODIFICA ESTAS URLs FÁCILMENTE ⚠️

PORTAL_URLS = {
    'indeed': {
        'base_url': 'https://www.indeed.com/jobs',
        'params': '?q={keywords}&l=Guatemala',
        'enabled': True
    },
    'linkedin': {
        'base_url': 'https://www.linkedin.com/jobs/search/',
        'params': '?keywords={keywords}&location=Guatemala',
        'enabled': True  # Cambiar a False para desactivar
    },
    'computrabajo': {
        'base_url': 'https://gt.computrabajo.com/trabajo-de-{keywords}',
        'params': '',
        'enabled': True
    },
    'tecoloco': {
        'base_url': 'https://www.tecoloco.com.gt/empleos',
        'params': '?Keywords={keywords}&autosuggestEndpoint=%2Fautosuggest&Categoria=1&PaisId=29&btnSubmit=+',
        'enabled': True
    },
    'getonbrd': {
        'base_url': 'https://www.getonbrd.com/empleos-{keywords}',
        'params': '',
        'enabled': True
    },
    'weworkremotely': {
        'base_url': 'https://weworkremotely.com/remote-jobs/search',
        'params': '?search_uuid=&sort=&term={keywords}&categories_chosen=&countries_chosen=&chosen-salary_range=&skills_chosen=',
        'enabled': True
    },
    'remotive': {
        'base_url': 'https://remotive.com/remote-jobs/software-dev',
        'params': '?query={keywords}',
        'enabled': True
    }
}

# Configuración de debug y paginación
DEBUG_MODE = False  # Modo visual por defecto para facilitar debug
PAUSE_BETWEEN_PORTALS = 3  # Segundos entre cada portal
PAUSE_FOR_LOADING = 5  # Segundos para que cargue cada página
MAX_PAGES_PER_PORTAL = 4  # Paginación: máximo de páginas por portal


class AdvancedJobBot:
    def __init__(self, keywords, location="Guatemala", headless=True, debug=False, keyword_set: str | None = None):
        self.keywords = keywords
        self.location = location
        self.jobs_db = Path("jobs_database.json")
        self.seen_jobs = self.load_jobs()
        self.debug = debug or DEBUG_MODE
        self.keyword_set = keyword_set or "Default"
        self.driver = self._setup_driver(headless and not self.debug)
        
    def _setup_driver(self, headless):
        """Configura Selenium WebDriver"""
        chrome_options = Options()
        if headless:
            chrome_options.add_argument("--headless")
            print("🔧 Modo: Headless (sin ventana visible)")
        else:
            print("🔧 Modo: Visual (verás el navegador) - útil para debugging")
        
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        
        service = Service(ChromeDriverManager().install())
        return webdriver.Chrome(service=service, options=chrome_options)
    
    def load_jobs(self):
        """Carga base de datos de trabajos"""
        if self.jobs_db.exists():
            with open(self.jobs_db, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def save_jobs(self):
        """Guarda base de datos"""
        with open(self.jobs_db, 'w', encoding='utf-8') as f:
            json.dump(self.seen_jobs, f, indent=2, ensure_ascii=False)
    
    def _generate_id(self, title, company):
        """Genera ID único"""
        return f"{company}_{title}".lower().replace(" ", "_").replace(",", "").replace(".", "")[:100]
    
    def _debug_log(self, message):
        """Log para debugging"""
        if self.debug:
            print(f"  🐛 DEBUG: {message}")
    
    def _format_keywords_for(self, portal_name: str, kw_string: str | None = None) -> str:
        """Formatea la(s) palabra(s) clave(s) para un portal específico."""
        raw = kw_string if kw_string is not None else " ".join(self.keywords)
        raw = raw.strip()
        if portal_name in ("computrabajo", "getonbrd"):
            # Slug con guiones para rutas tipo '/trabajo-de-python-django' o '/empleos-django'
            return "-".join(raw.split())
        else:
            # Por defecto: querystring con '+'
            return "+".join(raw.split())

    def _build_url(self, portal_name, kw_string: str | None = None):
        """Construye URL desde configuración"""
        if portal_name not in PORTAL_URLS:
            return None
        
        config = PORTAL_URLS[portal_name]
        if not config['enabled']:
            return None
        
        keywords_formatted = self._format_keywords_for(portal_name, kw_string)
        url = config['base_url']
        
        if '{keywords}' in url:
            url = url.format(keywords=keywords_formatted)
        
        if config['params']:
            params = config['params'].format(keywords=keywords_formatted)
            url += params
        
        return url
    
    # ==================== INDEED (EL QUE FUNCIONA) ====================
    def scrape_indeed(self):
        """Indeed - Portal que SÍ funciona actualmente"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 INDEED")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                base_url = self._build_url('indeed', kw_string=query)
                if not base_url:
                    print("⚠️  Indeed desactivado en configuración")
                    continue
                print(f"  🔎 Query: {query} → {base_url}")
                for page in range(MAX_PAGES_PER_PORTAL):
                    page_url = base_url
                    sep = '&' if '?' in base_url else '?'
                    offset = page * 10
                    if offset:
                        page_url = f"{base_url}{sep}start={offset}"

                    print(f"    → Página {page+1}: {page_url}")
                    self.driver.get(page_url)
                    self._debug_log(f"Navegado a {page_url}")
                    time.sleep(PAUSE_FOR_LOADING)

                    if self.debug and page == 0:
                        self.driver.save_screenshot("debug_indeed.png")
                        print("    📸 Screenshot guardado: debug_indeed.png")

                    try:
                        WebDriverWait(self.driver, 15).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, "div.job_seen_beacon, td.resultContent, div.cardOutline"))
                        )
                    except Exception as e:
                        print(f"    ⏱️ Timeout esperando resultados en página {page+1}: {e}")
                        if page == 0:
                            break
                        else:
                            break

                    selectors_to_try = [
                        "div.job_seen_beacon",
                        "td.resultContent",
                        "div.cardOutline",
                        "div.slider_container div.job_seen_beacon"
                    ]

                    job_cards = []
                    for selector in selectors_to_try:
                        job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                        if job_cards:
                            print(f"    ✅ Selector funcionó: '{selector}' → {len(job_cards)} tarjetas")
                            break
                        else:
                            self._debug_log(f"Selector falló: '{selector}'")

                    if not job_cards:
                        print("    ❌ No se encontraron tarjetas en esta página. Deteniendo paginación para esta query.")
                        break

                    print(f"    📊 Procesando {len(job_cards)} tarjetas...")
                    page_new = 0
                    for i, card in enumerate(job_cards[:25], 1):
                        try:
                            title = None
                            for ts in ["h2.jobTitle", "span.jobTitle", "a.jcs-JobTitle"]:
                                try:
                                    title_elem = card.find_element(By.CSS_SELECTOR, ts)
                                    title = title_elem.text.strip()
                                    if title:
                                        break
                                except:
                                    continue

                            company = None
                            for cs in ["span[data-testid='company-name']", "span.companyName", "div.companyName"]:
                                try:
                                    company_elem = card.find_element(By.CSS_SELECTOR, cs)
                                    company = company_elem.text.strip()
                                    if company:
                                        break
                                except:
                                    continue

                            link = None
                            try:
                                link_elem = card.find_element(By.CSS_SELECTOR, "h2.jobTitle a, a.jcs-JobTitle")
                                link = link_elem.get_attribute("href")
                            except:
                                pass

                            if title and company and link:
                                job_id = self._generate_id(title, company)
                                if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                    jobs.append({
                                        'id': job_id,
                                        'title': title,
                                        'company': company,
                                        'link': link,
                                        'source': 'Indeed',
                                        'found_date': datetime.now().isoformat(),
                                        'keyword_set': self.keyword_set,
                                        'query': query
                                    })
                                    page_new += 1
                        except Exception as e:
                            self._debug_log(f"Error en tarjeta {i}: {e}")
                            continue

                    print(f"    ➕ Nuevas en esta página: {page_new}")
                    total_new += page_new
                    if page_new == 0:
                        # Si no hay nuevas en esta página, es probable que no haya más
                        break

            print(f"  🎯 Total nuevas Indeed: {total_new}")

        except Exception as e:
            print(f"  ❌ Error en Indeed: {e}")
            if self.debug:
                import traceback
                traceback.print_exc()

        return jobs
    
    # ==================== COMPUTRABAJO GUATEMALA ====================
    def scrape_computrabajo(self):
        """Computrabajo Guatemala"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 COMPUTRABAJO GT")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                base = self._build_url('computrabajo', kw_string=query)
                if not base:
                    print("⚠️  Computrabajo desactivado")
                    continue
                base = base.replace('+', '-')
                print(f"  🔎 Query: {query} → {base}")

                for page in range(1, MAX_PAGES_PER_PORTAL + 1):
                    page_url = base if page == 1 else f"{base}?p={page}"
                    print(f"    → Página {page}: {page_url}")
                    self.driver.get(page_url)
                    time.sleep(PAUSE_FOR_LOADING)

                    if self.debug and page == 1:
                        self.driver.save_screenshot("debug_computrabajo.png")
                        print("    📸 Screenshot: debug_computrabajo.png")

                    # Scroll ligero
                    self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(1.5)

                    selectors_to_try = [
                        "article.bRS",
                        "div.box_offer",
                        "article[data-id]",
                        "div[id^='offer']"
                    ]

                    job_cards = []
                    for selector in selectors_to_try:
                        job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                        if job_cards:
                            print(f"    ✅ Selector: '{selector}' → {len(job_cards)} tarjetas")
                            break

                    if not job_cards:
                        print("    ⚠️  Sin tarjetas en esta página. Deteniendo paginación para esta query.")
                        break

                    page_new = 0
                    for i, card in enumerate(job_cards[:25], 1):
                        try:
                            title_elem = card.find_element(By.CSS_SELECTOR, "a.js-o-link, h2 a, a[title]")
                            title = title_elem.text.strip()
                            link = title_elem.get_attribute("href")

                            company = "Confidencial"
                            try:
                                company_elem = card.find_element(By.CSS_SELECTOR, "p.fs16, div.company, span.company")
                                company = company_elem.text.strip()
                            except:
                                pass

                            if title and link:
                                job_id = self._generate_id(title, company)
                                if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                    jobs.append({
                                        'id': job_id,
                                        'title': title,
                                        'company': company,
                                        'link': link,
                                        'source': 'Computrabajo GT',
                                        'found_date': datetime.now().isoformat(),
                                        'keyword_set': self.keyword_set,
                                        'query': query
                                    })
                                    page_new += 1
                        except Exception as e:
                            self._debug_log(f"Error tarjeta {i}: {e}")
                            continue

                    print(f"    ➕ Nuevas en esta página: {page_new}")
                    total_new += page_new
                    if page_new == 0:
                        break

            print(f"  🎯 Total nuevas Computrabajo: {total_new}")
            
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        return jobs
    
    # ==================== LINKEDIN ====================
    def scrape_linkedin(self):
        """LinkedIn - Requiere login para ver muchos resultados"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 LINKEDIN (NOTA: Resultados limitados sin login)")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                url = self._build_url('linkedin', kw_string=query)
                if not url:
                    print("⚠️  LinkedIn desactivado")
                    continue

                print(f"  🔎 Query: {query} → {url}")
                self.driver.get(url)
                time.sleep(PAUSE_FOR_LOADING)
                
                if self.debug:
                    self.driver.save_screenshot("debug_linkedin.png")
                    print("    📸 Screenshot: debug_linkedin.png")
                
                # Scroll y carga progresiva simulando "paginación"
                for round in range(MAX_PAGES_PER_PORTAL):
                    self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(2)

                    selectors = [
                        "li.jobs-search-results__list-item",
                        "div.base-card",
                        "div.job-search-card",
                        "div.base-search-card"
                    ]

                    job_cards = []
                    for selector in selectors:
                        job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                        if job_cards:
                            print(f"    ✅ Selector: '{selector}' → {len(job_cards)} tarjetas")
                            break

                    if not job_cards:
                        print("    ⚠️  No se encontraron resultados (puede requerir login)")
                        break

                    page_new = 0
                    for i, card in enumerate(job_cards[:25], 1):
                        try:
                            title = None
                            for ts in ["h3.base-search-card__title", "h3", "a.job-card-list__title", "span.job-card-list__title"]:
                                try:
                                    title = card.find_element(By.CSS_SELECTOR, ts).text.strip()
                                    if title:
                                        break
                                except:
                                    continue

                            company = None
                            for cs in ["h4.base-search-card__subtitle", "h4", "span.job-card-container__company-name", "a.job-card-container__link"]:
                                try:
                                    company = card.find_element(By.CSS_SELECTOR, cs).text.strip()
                                    if company:
                                        break
                                except:
                                    continue

                            link = None
                            try:
                                link = card.find_element(By.CSS_SELECTOR, "a").get_attribute("href")
                            except:
                                pass

                            if title and company and link:
                                job_id = self._generate_id(title, company)
                                if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                    jobs.append({
                                        'id': job_id,
                                        'title': title,
                                        'company': company,
                                        'link': link,
                                        'source': 'LinkedIn',
                                        'found_date': datetime.now().isoformat(),
                                        'keyword_set': self.keyword_set,
                                        'query': query
                                    })
                                    page_new += 1
                        except:
                            continue

                    print(f"    ➕ Nuevas en esta carga: {page_new}")
                    total_new += page_new
                    if page_new == 0:
                        break

            print(f"  🎯 Total nuevas LinkedIn: {total_new}")
            
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        return jobs
    
    # ==================== TECOLOCO GT ====================
    def scrape_tecoloco(self):
        """Tecoloco Guatemala"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 TECOLOCO GT")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                url = self._build_url('tecoloco', kw_string=query)
                if not url:
                    print("⚠️  Tecoloco desactivado")
                    continue
                
                print(f"  🔎 Query: {query} → {url}")
                self.driver.get(url)
                time.sleep(PAUSE_FOR_LOADING)
                
                if self.debug:
                    self.driver.save_screenshot("debug_tecoloco.png")
                    print("    📸 Screenshot: debug_tecoloco.png")
                
                # Scroll para cargar ofertas
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                
                selectors = [
                    "div.module-content",
                    "div.job-result",
                    "article.job-item"
                ]
                
                job_cards = []
                for selector in selectors:
                    job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if job_cards:
                        print(f"    ✅ Selector: '{selector}' → {len(job_cards)} tarjetas")
                        break
                
                if not job_cards:
                    print("    ⚠️  No se encontraron resultados")
                    continue
                
                page_new = 0
                for i, card in enumerate(job_cards[:25], 1):
                    try:
                        # Título y link
                        title_elem = card.find_element(By.CSS_SELECTOR, "h2 a, div.job-result-title a")
                        title = title_elem.text.strip()
                        link = title_elem.get_attribute("href")
                        
                        # Asegurar que el link sea absoluto
                        if link and not link.startswith('http'):
                            link = f"https://www.tecoloco.com.gt{link}"
                        
                        # Empresa
                        company = "Confidencial"
                        try:
                            company_elem = card.find_element(By.CSS_SELECTOR, "li.name, span.company-name, [itemprop='employerName']")
                            company = company_elem.text.strip().replace("🏢", "").strip()
                        except:
                            pass
                        
                        if title and link:
                            job_id = self._generate_id(title, company)
                            if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                jobs.append({
                                    'id': job_id,
                                    'title': title,
                                    'company': company,
                                    'link': link,
                                    'source': 'Tecoloco GT',
                                    'found_date': datetime.now().isoformat(),
                                    'keyword_set': self.keyword_set,
                                    'query': query
                                })
                                page_new += 1
                    except Exception as e:
                        self._debug_log(f"Error tarjeta {i}: {e}")
                        continue
                
                print(f"    ➕ Nuevas: {page_new}")
                total_new += page_new
            
            print(f"  🎯 Total nuevas Tecoloco: {total_new}")
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        return jobs
    
    # ==================== GETONBRD ====================
    def scrape_getonbrd(self):
        """GetOnBrd - Trabajos remotos en LATAM"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 GETONBRD (Remoto LATAM)")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                url = self._build_url('getonbrd', kw_string=query)
                if not url:
                    print("⚠️  GetOnBrd desactivado")
                    continue
                
                print(f"  🔎 Query: {query} → {url}")
                self.driver.get(url)
                time.sleep(PAUSE_FOR_LOADING)
                
                if self.debug:
                    self.driver.save_screenshot("debug_getonbrd.png")
                    print("    📸 Screenshot: debug_getonbrd.png")
                
                # Scroll para cargar
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                
                selectors = [
                    "a.gb-results-list__item",
                    "div.job-card",
                    "article.job-item"
                ]
                
                job_cards = []
                for selector in selectors:
                    job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if job_cards:
                        print(f"    ✅ Selector: '{selector}' → {len(job_cards)} tarjetas")
                        break
                
                if not job_cards:
                    print("    ⚠️  No se encontraron resultados")
                    continue
                
                page_new = 0
                for i, card in enumerate(job_cards[:25], 1):
                    try:
                        # Link
                        link = card.get_attribute("href")
                        if not link or link == "#":
                            continue
                        
                        # Título
                        title = None
                        try:
                            title_elem = card.find_element(By.CSS_SELECTOR, "h3.gb-results-list__title strong, h2 strong, h3 strong")
                            title = title_elem.text.strip()
                        except:
                            try:
                                title_elem = card.find_element(By.CSS_SELECTOR, "h3, h2")
                                title = title_elem.text.strip().split('\n')[0]
                            except:
                                pass
                        
                        # Empresa
                        company = "N/A"
                        try:
                            company_elem = card.find_element(By.CSS_SELECTOR, "div.size0 strong, span.company-name, strong")
                            company = company_elem.text.strip()
                        except:
                            pass
                        
                        if title and link:
                            job_id = self._generate_id(title, company)
                            if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                jobs.append({
                                    'id': job_id,
                                    'title': title,
                                    'company': company,
                                    'link': link,
                                    'source': 'GetOnBrd',
                                    'found_date': datetime.now().isoformat(),
                                    'keyword_set': self.keyword_set,
                                    'query': query
                                })
                                page_new += 1
                    except Exception as e:
                        self._debug_log(f"Error tarjeta {i}: {e}")
                        continue
                
                print(f"    ➕ Nuevas: {page_new}")
                total_new += page_new
            
            print(f"  🎯 Total nuevas GetOnBrd: {total_new}")
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        return jobs
    
    # ==================== WEWORKREMOTELY ====================
    def scrape_weworkremotely(self):
        """WeWorkRemotely - Trabajos remotos globales"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 WEWORKREMOTELY (Remoto Global)")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                url = self._build_url('weworkremotely', kw_string=query)
                if not url:
                    print("⚠️  WeWorkRemotely desactivado")
                    continue
                
                print(f"  🔎 Query: {query} → {url}")
                self.driver.get(url)
                time.sleep(PAUSE_FOR_LOADING)
                
                if self.debug:
                    self.driver.save_screenshot("debug_weworkremotely.png")
                    print("    📸 Screenshot: debug_weworkremotely.png")
                
                selectors = [
                    "li.new-listing-container",
                    "li.feature",
                    "article.job"
                ]
                
                job_cards = []
                for selector in selectors:
                    job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if job_cards:
                        print(f"    ✅ Selector: '{selector}' → {len(job_cards)} tarjetas")
                        break
                
                if not job_cards:
                    print("    ⚠️  No se encontraron resultados")
                    continue
                
                page_new = 0
                for i, card in enumerate(job_cards[:25], 1):
                    try:
                        # Link
                        link_elem = card.find_element(By.CSS_SELECTOR, "a.listing-link--unlocked, a")
                        link = link_elem.get_attribute("href")
                        
                        if not link or link == "#":
                            continue
                        
                        if not link.startswith('http'):
                            link = f"https://weworkremotely.com{link}"
                        
                        # Título
                        title = None
                        try:
                            title_elem = card.find_element(By.CSS_SELECTOR, "h3.new-listing__header__title, h2, h3")
                            title = title_elem.text.strip()
                        except:
                            continue
                        
                        # Empresa
                        company = "N/A"
                        try:
                            company_elem = card.find_element(By.CSS_SELECTOR, "p.new-listing__company-name, span.company")
                            company = company_elem.text.strip()
                        except:
                            pass
                        
                        if title and link:
                            job_id = self._generate_id(title, company)
                            if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                jobs.append({
                                    'id': job_id,
                                    'title': title,
                                    'company': company,
                                    'link': link,
                                    'source': 'WeWorkRemotely',
                                    'found_date': datetime.now().isoformat(),
                                    'keyword_set': self.keyword_set,
                                    'query': query
                                })
                                page_new += 1
                    except Exception as e:
                        self._debug_log(f"Error tarjeta {i}: {e}")
                        continue
                
                print(f"    ➕ Nuevas: {page_new}")
                total_new += page_new
            
            print(f"  🎯 Total nuevas WeWorkRemotely: {total_new}")
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        return jobs
    
    # ==================== REMOTIVE ====================
    def scrape_remotive(self):
        """Remotive - Trabajos remotos globales"""
        jobs = []
        
        print(f"\n{'='*70}")
        print(f"🔍 REMOTIVE (Remoto Global)")
        print(f"{'='*70}")
        
        try:
            total_new = 0
            for query in self.keywords:
                url = self._build_url('remotive', kw_string=query)
                if not url:
                    print("⚠️  Remotive desactivado")
                    continue
                
                print(f"  🔎 Query: {query} → {url}")
                self.driver.get(url)
                time.sleep(PAUSE_FOR_LOADING)
                
                if self.debug:
                    self.driver.save_screenshot("debug_remotive.png")
                    print("    📸 Screenshot: debug_remotive.png")
                
                # Scroll para cargar más
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                
                selectors = [
                    "div.job-tile",
                    "article.job-card",
                    "div.job-item"
                ]
                
                job_cards = []
                for selector in selectors:
                    job_cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if job_cards:
                        print(f"    ✅ Selector: '{selector}' → {len(job_cards)} tarjetas")
                        break
                
                if not job_cards:
                    print("    ⚠️  No se encontraron resultados")
                    continue
                
                page_new = 0
                for i, card in enumerate(job_cards[:25], 1):
                    try:
                        # Título y link
                        title_elem = card.find_element(By.CSS_SELECTOR, "a.remotive-url-visit span, a span, h3")
                        title = title_elem.text.strip()
                        
                        # Link
                        link_elem = card.find_element(By.CSS_SELECTOR, "a.remotive-url-visit, a[href*='remote-jobs']")
                        link = link_elem.get_attribute("href")
                        
                        if not link or link == "#":
                            continue
                        
                        if not link.startswith('http'):
                            link = f"https://remotive.com{link}"
                        
                        # Empresa
                        company = "N/A"
                        try:
                            # Buscar el segundo span (la empresa está después del título)
                            spans = title_elem.find_element(By.XPATH, "./..").find_elements(By.TAG_NAME, "span")
                            if len(spans) > 1:
                                company = spans[1].text.strip()
                        except:
                            pass
                        
                        if title and link:
                            job_id = self._generate_id(title, company)
                            if job_id not in self.seen_jobs and not any(j['id'] == job_id for j in jobs):
                                jobs.append({
                                    'id': job_id,
                                    'title': title,
                                    'company': company,
                                    'link': link,
                                    'source': 'Remotive',
                                    'found_date': datetime.now().isoformat(),
                                    'keyword_set': self.keyword_set,
                                    'query': query
                                })
                                page_new += 1
                    except Exception as e:
                        self._debug_log(f"Error tarjeta {i}: {e}")
                        continue
                
                print(f"    ➕ Nuevas: {page_new}")
                total_new += page_new
            
            print(f"  🎯 Total nuevas Remotive: {total_new}")
        except Exception as e:
            print(f"  ❌ Error: {e}")
        
        return jobs
    
    # ==================== SCRAPE ALL ====================
    def scrape_all(self):
        """Ejecuta scraping en todos los portales habilitados"""
        print(f"\n{'='*80}")
        print(f"🤖 INICIANDO SCRAPING MULTI-PORTAL")
        print(f"🔑 Keywords: {', '.join(self.keywords)}")
        print(f"📍 Ubicación: {self.location}")
        print(f"🐛 Modo Debug: {'SÍ' if self.debug else 'NO'}")
        print(f"{'='*80}")
        
        all_jobs = []
        
        # Indeed (el que funciona mejor)
        if PORTAL_URLS['indeed']['enabled']:
            indeed_jobs = self.scrape_indeed()
            all_jobs.extend(indeed_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # Computrabajo GT
        if PORTAL_URLS['computrabajo']['enabled']:
            ct_jobs = self.scrape_computrabajo()
            all_jobs.extend(ct_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # LinkedIn
        if PORTAL_URLS['linkedin']['enabled']:
            li_jobs = self.scrape_linkedin()
            all_jobs.extend(li_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # Tecoloco GT
        if PORTAL_URLS['tecoloco']['enabled']:
            teco_jobs = self.scrape_tecoloco()
            all_jobs.extend(teco_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # GetOnBrd (Remoto LATAM)
        if PORTAL_URLS['getonbrd']['enabled']:
            brd_jobs = self.scrape_getonbrd()
            all_jobs.extend(brd_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # WeWorkRemotely (Remoto Global)
        if PORTAL_URLS['weworkremotely']['enabled']:
            wwr_jobs = self.scrape_weworkremotely()
            all_jobs.extend(wwr_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # Remotive (Remoto Global)
        if PORTAL_URLS['remotive']['enabled']:
            rem_jobs = self.scrape_remotive()
            all_jobs.extend(rem_jobs)
            time.sleep(PAUSE_BETWEEN_PORTALS)
        
        # Actualizar base de datos
        for job in all_jobs:
            self.seen_jobs[job['id']] = {
                **job,
                'applied': False,
                'status': 'new',
                'notes': ''
            }
        
        self.save_jobs()
        
        print(f"\n{'='*80}")
        print(f"✅ SCRAPING COMPLETADO")
        print(f"📊 Ofertas nuevas: {len(all_jobs)}")
        print(f"💾 Base de datos: {len(self.seen_jobs)} ofertas totales")
        print(f"{'='*80}\n")
        
        return all_jobs
    
    def send_telegram_notification(self, jobs, bot_token, chat_id):
        """Envía notificación por Telegram (SIN CAMBIOS)"""
        if not jobs:
            return
        
        message = f"🎯 *{len(jobs)} Nuevas Ofertas Encontradas*\n\n"
        
        for job in jobs[:10]:
            message += f"📌 *{job['title']}*\n"
            message += f"🏢 {job['company']}\n"
            message += f"🔗 {job['link']}\n"
            message += f"📱 Fuente: {job['source']}\n\n"
        
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'Markdown'
        }
        
        try:
            response = requests.post(url, json=payload)
            if response.status_code == 200:
                print("✅ Notificación Telegram enviada")
            else:
                print(f"❌ Error Telegram: {response.text}")
        except Exception as e:
            print(f"❌ Error enviando Telegram: {e}")
    
    def export_to_excel(self, filename="ofertas_trabajo.xlsx"):
        """Exporta ofertas a Excel (SIN CAMBIOS)"""
        if not self.seen_jobs:
            print("⚠️  No hay ofertas para exportar")
            return
        
        df = pd.DataFrame.from_dict(self.seen_jobs, orient='index')
        
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Todas las ofertas', index=False)
            
            new_df = df[df['status'] == 'new']
            new_df.to_excel(writer, sheet_name='Nuevas', index=False)
            
            applied_df = df[df['applied'] == True]
            applied_df.to_excel(writer, sheet_name='Aplicadas', index=False)
        
        print(f"💾 Excel exportado: {filename}")
    
    def close(self):
        """Cierra el driver"""
        self.driver.quit()


# ==================== SCRIPT PRINCIPAL ====================
if __name__ == "__main__":
    import sys
    
    # Configuración
    KEYWORDS = ["Python", "Django", "Backend", "Desarrollador"]
    
    # Modo debug desde línea de comandos
    debug_mode = "--debug" in sys.argv or "-d" in sys.argv
    
    print("\n" + "="*80)
    print("🚀 BOT DE SCRAPING DE OFERTAS LABORALES V2")
    print("="*80)
    print(f"\n💡 TIPS:")
    print(f"  • Ejecutar con --debug para ver el navegador y screenshots")
    print(f"  • Modificar PORTAL_URLS al inicio del archivo para cambiar URLs")
    print(f"  • Cambiar 'enabled': False para desactivar un portal")
    print("="*80 + "\n")
    
    if debug_mode:
        print("🐛 MODO DEBUG ACTIVADO - Verás el navegador\n")
    
    bot = AdvancedJobBot(
        keywords=KEYWORDS, 
        location="Guatemala", 
        headless=not debug_mode,
        debug=debug_mode
    )
    
    try:
        new_jobs = bot.scrape_all()
        
        if new_jobs:
            print("\n📋 RESUMEN DE NUEVAS OFERTAS:")
            for i, job in enumerate(new_jobs[:10], 1):
                print(f"  {i}. {job['title']} - {job['company']} ({job['source']})")
        
        bot.export_to_excel(f"ofertas_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")
        
    finally:
        bot.close()
        print("\n✅ Bot cerrado correctamente")
