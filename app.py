"""
Sistema completo de monitoreo automático de ofertas laborales
- Ejecución programada (cada X horas)
- Dashboard web simple para ver resultados
- Notificaciones automáticas

Requisitos:py
pip install schedule flask requests pandas selenium webdriver-manager
"""

import schedule
import time
from datetime import datetime
import json
from pathlib import Path
import threading

from job_scraper_v2 import AdvancedJobBot


class JobMonitoringSystem:
    def __init__(self, keywords, check_interval_hours=6):
        """
        Args:
            keywords: Lista de palabras clave
            check_interval_hours: Cada cuántas horas revisar (default: 6)
        """
        self.keywords = keywords
        self.interval = check_interval_hours
        self.log_file = Path("bot_log.json")
        self.config_file = Path("bot_config.json")
        self.load_config()
        
    def load_config(self):
        """Carga configuración del bot"""
        if self.config_file.exists():
            with open(self.config_file, 'r') as f:
                self.config = json.load(f)
        else:
            self.config = {
                'telegram_token': '',
                'telegram_chat_id': '',
                'email_notifications': False,
                'last_run': None,
                'total_jobs_found': 0,
                'keyword_sets': {
                    'Default': self.keywords
                },
                'active_set': 'Default'
            }
            self.save_config()
        # Normalizar campos nuevos si faltan
        if 'keyword_sets' not in self.config:
            self.config['keyword_sets'] = {
                'Default': self.keywords
            }
        if 'active_set' not in self.config:
            self.config['active_set'] = 'Default'
        if 'total_jobs_found' not in self.config:
            self.config['total_jobs_found'] = 0
        self.save_config()
    
    def save_config(self):
        """Guarda configuración"""
        with open(self.config_file, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def log_execution(self, status, jobs_found=0, error=None):
        """Registra ejecución en log"""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'status': status,
            'jobs_found': jobs_found,
            'error': str(error) if error else None
        }
        
        logs = []
        if self.log_file.exists():
            with open(self.log_file, 'r') as f:
                logs = json.load(f)
        
        logs.append(log_entry)
        
        # Mantener solo últimas 100 ejecuciones
        logs = logs[-100:]
        
        with open(self.log_file, 'w') as f:
            json.dump(logs, f, indent=2)
    
    def run_scraping_job(self):
        """Ejecuta el scraping (función principal)"""
        print(f"\n{'='*60}")
        print(f"🤖 Ejecutando bot a las {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*60}\n")
        
        try:
            # Ejecutar scraping SOLO para el conjunto activo
            keyword_sets = self.config.get('keyword_sets', {'Default': self.keywords})
            active_set = self.config.get('active_set', 'Default')
            
            # Obtener keywords del conjunto activo
            kw_list = keyword_sets.get(active_set, self.keywords)
            
            print(f"\n🗂️  Conjunto activo: {active_set} → {', '.join(kw_list)}")
            bot = AdvancedJobBot(keywords=kw_list, location="Guatemala", headless=True, debug=False, keyword_set=active_set)
            new_jobs = bot.scrape_all()
            
            # Export para el conjunto activo
            bot.export_to_excel(f"ofertas_{active_set}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")
            bot.close()
            
            # Log exitoso
            self.config['last_run'] = datetime.now().isoformat()
            self.config['total_jobs_found'] += len(new_jobs)
            self.save_config()
            self.log_execution('success', len(new_jobs))
            
            # Notificaciones si hay nuevos trabajos
            if new_jobs and self.config.get('telegram_token'):
                tmp_bot = AdvancedJobBot(keywords=["_"], location="Guatemala", headless=True)
                try:
                    tmp_bot.send_telegram_notification(
                        new_jobs,
                        self.config['telegram_token'],
                        self.config['telegram_chat_id']
                    )
                finally:
                    tmp_bot.close()
            
            print(f"\n✅ Ejecución completada: {len(new_jobs)} nuevas ofertas")
            
        except Exception as e:
            print(f"\n❌ Error en ejecución: {e}")
            self.log_execution('error', error=e)
    
    def start_scheduler(self):
        """Inicia el scheduler"""
        print(f"\n🚀 Iniciando sistema de monitoreo...")
        print(f"⏰ Frecuencia: cada {self.interval} horas")
        print(f"🔑 Keywords: {', '.join(self.keywords)}")
        print(f"\n💡 Presiona Ctrl+C para detener\n")
        
        # Ejecutar inmediatamente la primera vez
        self.run_scraping_job()
        
        # Programar ejecuciones futuras
        schedule.every(self.interval).hours.do(self.run_scraping_job)
        
        # Loop infinito
        while True:
            schedule.run_pending()
            time.sleep(60)  # Revisar cada minuto


from flask import Flask, render_template, jsonify, request, redirect, url_for, flash, send_file
import pandas as pd
import io

app = Flask(__name__)
@app.route('/')
def dashboard():
    """Dashboard principal con filtros por conjunto de keywords."""
    cfg_path = Path('bot_config.json')
    if cfg_path.exists():
        with open(cfg_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
    else:
        cfg = {'keyword_sets': {'Default': []}, 'active_set': 'Default'}

    keyword_sets = cfg.get('keyword_sets', {'Default': []})
    # Permitir cambiar conjunto vía query param
    requested_set = request.args.get('set')
    if requested_set and requested_set in keyword_sets:
        cfg['active_set'] = requested_set
        with open(cfg_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    active_set = cfg.get('active_set', 'Default')

    jobs_db = Path('jobs_database.json')
    jobs_data = {}
    if jobs_db.exists():
        with open(jobs_db, 'r', encoding='utf-8') as jf:
            try:
                jobs_data = json.load(jf)
            except json.JSONDecodeError:
                jobs_data = {}

    jobs_all = list(jobs_data.values())
    if active_set:
        jobs = [j for j in jobs_all if j.get('keyword_set') == active_set]
        if not jobs:
            set_keywords = keyword_sets.get(active_set, [])
            lc_keywords = [kw.lower() for kw in set_keywords]
            jobs = [j for j in jobs_all if any(kw in (j.get('title','')+j.get('company','')).lower() for kw in lc_keywords)]
    else:
        jobs = jobs_all

    total = len(jobs)
    new = len([j for j in jobs if not j.get('applied', False)])
    applied = len([j for j in jobs if j.get('applied', False)])
    jobs.sort(key=lambda x: x.get('found_date', ''), reverse=True)

    return render_template(
        'dashboard.html',
        total_jobs=total,
        new_jobs=new,
        applied_jobs=applied,
        jobs=jobs[:50],
        keyword_sets=keyword_sets,
        active_set=active_set
    )

@app.post('/run-scraping')
def run_scraping():
    """Ejecuta el scraping bajo demanda desde el dashboard."""
    config_file = Path("bot_config.json")
    if config_file.exists():
        with open(config_file, 'r', encoding='utf-8') as cf:
            cfg = json.load(cf)
    else:
        flash("No hay configuración de keywords. Agrega un conjunto primero.")
        return redirect(url_for('dashboard'))

    keyword_sets = cfg.get('keyword_sets', {'Default': []})
    active_set = cfg.get('active_set', 'Default')
    keywords = keyword_sets.get(active_set, [])
    if not keywords:
        flash(f"El conjunto '{active_set}' no tiene palabras clave.")
        return redirect(url_for('dashboard'))

    try:
        monitor = JobMonitoringSystem(keywords=keywords)
        monitor.config = cfg  # Usar config actual
        monitor.run_scraping_job()
        flash(f"Scraping completado para el conjunto '{active_set}'.")
    except Exception as e:
        flash(f"Error al ejecutar scraping: {e}")
    return redirect(url_for('dashboard', set=active_set))

@app.route('/api/stats')
def api_stats():
    """API para obtener estadísticas"""
    jobs_db = Path("jobs_database.json")
    
    if not jobs_db.exists():
        return jsonify({'error': 'No data'})
    
    with open(jobs_db, 'r', encoding='utf-8') as f:
        jobs_data = json.load(f)

    set_name = request.args.get('set')
    values = list(jobs_data.values())
    if set_name:
        values = [j for j in values if j.get('keyword_set') == set_name]
    
    return jsonify({
        'total': len(values),
        'new': len([j for j in values if not j.get('applied', False)]),
        'applied': len([j for j in values if j.get('applied', False)])
    })


@app.route('/download-excel')
def download_excel():
    """Genera y descarga Excel del conjunto activo"""
    set_name = request.args.get('set', 'Default')
    jobs_db = Path('jobs_database.json')
    
    if not jobs_db.exists():
        flash("No hay ofertas para descargar")
        return redirect(url_for('dashboard'))
    
    with open(jobs_db, 'r', encoding='utf-8') as f:
        jobs_data = json.load(f)
    
    # Filtrar por conjunto
    jobs_filtered = {k: v for k, v in jobs_data.items() if v.get('keyword_set') == set_name}
    
    if not jobs_filtered:
        flash(f"No hay ofertas para el conjunto '{set_name}'")
        return redirect(url_for('dashboard'))
    
    # Crear DataFrame
    df = pd.DataFrame.from_dict(jobs_filtered, orient='index')
    
    # Crear archivo Excel en memoria
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Todas las ofertas', index=False)
        
        new_df = df[df['status'] == 'new']
        if not new_df.empty:
            new_df.to_excel(writer, sheet_name='Nuevas', index=False)
        
        applied_df = df[df['applied'] == True]
        if not applied_df.empty:
            applied_df.to_excel(writer, sheet_name='Aplicadas', index=False)
    
    output.seek(0)
    filename = f"ofertas_{set_name}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )

@app.post('/keyword-sets/add')
def add_keyword_set():
    """Agregar un nuevo conjunto de keywords desde el dashboard"""
    set_name = request.form.get('set_name', '').strip()
    keywords_raw = request.form.get('keywords', '').strip()
    if not set_name or not keywords_raw:
        return redirect(url_for('dashboard'))

    keywords = [kw.strip() for kw in keywords_raw.split(',') if kw.strip()]
    cfg_path = Path('bot_config.json')
    cfg = {}
    if cfg_path.exists():
        cfg = json.load(open(cfg_path, 'r', encoding='utf-8'))
    cfg.setdefault('keyword_sets', {})[set_name] = keywords
    cfg['active_set'] = set_name
    json.dump(cfg, open(cfg_path, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
    return redirect(url_for('dashboard', set=set_name))


def start_dashboard():
    """Inicia el servidor web del dashboard"""
    app.secret_key = 'supersecretkey'  # Necesario para flash
    app.run(host='0.0.0.0', port=5000, debug=False)


if __name__ == "__main__":
    print("🌐 Iniciando dashboard web en http://localhost:5000")
    start_dashboard()