"""
Zefoy Booster API for Render
Fixed version - Line 93 string literal error fixed
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import cloudscraper
import requests
import re
import os
import time
import uuid
import threading
from datetime import datetime
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# ==================== CONFIGURATION ====================
OCR_API_KEY = os.environ.get('OCR_API_KEY', 'K81438953988957')
MAX_CONCURRENT_SESSIONS = int(os.environ.get('MAX_SESSIONS', '2'))

# Store active sessions
active_sessions = {}
session_lock = threading.Lock()

# ==================== SESSION CLASS ====================
class ZefoySession:
    def __init__(self, session_id):
        self.session_id = session_id
        self.scraper = None
        self.status = "initializing"
        self.progress = []
        self.result = None
        self.error = None
        self.created_at = datetime.now()
        
    def log(self, message):
        """Add progress log"""
        self.progress.append({
            'time': datetime.now().isoformat(),
            'message': message
        })
        logger.info(f"[{self.session_id}] {message}")
    
    def get_session(self):
        """Create cloudscraper session"""
        try:
            self.log("Creating cloudscraper session...")
            self.scraper = cloudscraper.create_scraper(
                browser={
                    'browser': 'chrome',
                    'platform': 'windows',
                    'mobile': False
                },
                delay=10
            )
            self.status = "ready"
            self.log("Session created successfully")
            return True
        except Exception as e:
            self.status = "error"
            self.error = str(e)
            self.log(f"Session creation failed: {str(e)}")
            return False
    
    def solve_captcha(self, image_data):
        """Solve captcha with OCR.space"""
        self.log("Solving captcha...")
        
        url = "https://api.ocr.space/parse/image"
        headers = {"apikey": OCR_API_KEY}
        
        try:
            files = {"file": ("captcha.png", image_data, "image/png")}
            data = {
                "language": "eng",
                "OCREngine": "3",
                "scale": "true",
            }
            response = requests.post(url, headers=headers, files=files, data=data, timeout=30)
            result = response.json()
            
            if not result.get("IsErroredOnProcessing", True):
                text = result["ParsedResults"][0]["ParsedText"].strip()
                # Clean text
                cleaned = ''.join(c for c in text if c.isalnum())
                self.log(f"Captcha solved: {cleaned}")
                return cleaned
            else:
                self.log(f"OCR failed: {result.get('ErrorMessage', ['Unknown'])[0]}")
                return None
                
        except Exception as e:
            self.log(f"OCR error: {str(e)}")
            return None
    
    def run_booster(self, tiktok_url, service='views'):
        """Run the booster process"""
        
        endpoints = {
            'views': '/c2VuZC92aWV3cw==',
            'followers': '/c2VuZC9mb2xsb3dlcnNfdXNlcm5hbWU=',
            'likes': '/c2VuZC9saWtlcw==',
            'shares': '/c2VuZC9zaGFyZXM=',
            'hearts': '/c2VuZC9oZWFydHM=',
        }
        
        endpoint = endpoints.get(service.lower(), '/c2VuZC92aWV3cw==')
        
        try:
            self.status = "running"
            self.log(f"Starting {service} booster for: {tiktok_url}")
            
            # Step 1: Load homepage
            self.log("Loading zefoy.com...")
            home_response = self.scraper.get("https://zefoy.com")
            
            if home_response.status_code != 200:
                self.status = "failed"
                self.log(f"Failed to load zefoy.com: {home_response.status_code}")
                return False
            
            self.log("Homepage loaded successfully")
            time.sleep(2)
            
            # Step 2: Trigger search
            self.log("Triggering search...")
            data = {'url': tiktok_url}
            
            trigger_response = self.scraper.post(
                f"https://zefoy.com{endpoint}",
                data=data,
                headers={'Referer': 'https://zefoy.com/'}
            )
            
            if trigger_response.status_code != 200:
                self.status = "failed"
                self.log(f"Trigger failed: {trigger_response.status_code}")
                return False
            
            # Step 3: Extract captcha
            html = trigger_response.text
            captcha_patterns = [
                r'src=["\'](.*?(?:captcha|securimage|verify|c\.php)[^"\']*)["\']',
                r'<img[^>]*src=["\']([^"\']*\.(?:png|jpg))[^>]*captcha[^>]*>'
            ]
            
            captcha_url = None
            for pattern in captcha_patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                if matches:
                    captcha_url = matches[0]
                    if not captcha_url.startswith('http'):
                        captcha_url = "https://zefoy.com/" + captcha_url.lstrip('/')
                    break
            
            if not captcha_url:
                self.status = "failed"
                self.log("No captcha URL found")
                return False
            
            self.log(f"Captcha URL found")
            
            # Step 4: Download captcha
            captcha_response = self.scraper.get(captcha_url)
            if captcha_response.status_code != 200:
                self.log("Failed to download captcha")
                return False
            
            # Step 5: Solve captcha
            captcha_text = self.solve_captcha(captcha_response.content)
            if not captcha_text:
                self.log("Failed to solve captcha")
                return False
            
            # Step 6: Send booster request
            self.log("Sending booster request...")
            boost_data = {
                'url': tiktok_url,
                'captcha': captcha_text
            }
            
            boost_response = self.scraper.post(
                f"https://zefoy.com{endpoint}",
                data=boost_data,
                headers={
                    'Referer': 'https://zefoy.com/',
                    'X-Requested-With': 'XMLHttpRequest'
                }
            )
            
            # Step 7: Check result
            response_text = boost_response.text.lower()
            
            if "success" in response_text or "sent" in response_text:
                self.status = "completed"
                self.result = "success"
                self.log("✅ Booster sent successfully!")
                return True
            elif "invalid" in response_text:
                self.status = "failed"
                self.log("❌ Invalid captcha")
                return False
            else:
                self.status = "completed"
                self.result = response_text[:200]
                self.log(f"Response: {response_text[:100]}")
                return True
                
        except Exception as e:
            self.status = "error"
            self.error = str(e)
            self.log(f"Error: {str(e)}")
            return False

# ==================== API ENDPOINTS ====================

@app.route('/', methods=['GET'])
def home():
    """API home"""
    return jsonify({
        'name': 'Zefoy API',
        'version': '1.0.0',
        'status': 'running',
        'endpoints': {
            '/start': 'POST - Start booster',
            '/status/<session_id>': 'GET - Check status',
            '/cancel/<session_id>': 'POST - Cancel session',
            '/active': 'GET - List active sessions'
        },
        'active_sessions': len(active_sessions),
        'max_sessions': MAX_CONCURRENT_SESSIONS
    })

@app.route('/start', methods=['POST'])
def start_booster():
    """Start a new booster session"""
    
    # Check max sessions
    if len(active_sessions) >= MAX_CONCURRENT_SESSIONS:
        return jsonify({
            'success': False,
            'error': 'Server busy',
            'message': f'Max sessions reached ({MAX_CONCURRENT_SESSIONS})'
        }), 429
    
    # Get request data
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': 'No data provided'}), 400
    
    tiktok_url = data.get('url')
    service = data.get('service', 'views')
    
    if not tiktok_url:
        return jsonify({'success': False, 'error': 'URL required'}), 400
    
    # Validate service
    valid_services = ['views', 'followers', 'likes', 'shares', 'hearts']
    if service not in valid_services:
        return jsonify({'success': False, 'error': f'Invalid service'}), 400
    
    # Create session
    session_id = str(uuid.uuid4())[:8]
    session = ZefoySession(session_id)
    
    with session_lock:
        active_sessions[session_id] = session
    
    # Run in background
    def run():
        if session.get_session():
            session.run_booster(tiktok_url, service)
    
    thread = threading.Thread(target=run)
    thread.daemon = True
    thread.start()
    
    return jsonify({
        'success': True,
        'session_id': session_id,
        'message': 'Booster started',
        'status_url': f'/status/{session_id}'
    })

@app.route('/status/<session_id>', methods=['GET'])
def get_status(session_id):
    """Get session status"""
    with session_lock:
        session = active_sessions.get(session_id)
        
        if not session:
            return jsonify({'success': False, 'error': 'Session not found'}), 404
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'status': session.status,
            'progress': session.progress[-10:],
            'result': session.result,
            'error': session.error,
            'created_at': session.created_at.isoformat()
        })

@app.route('/cancel/<session_id>', methods=['POST'])
def cancel_session(session_id):
    """Cancel a session"""
    with session_lock:
        if session_id in active_sessions:
            del active_sessions[session_id]
            return jsonify({'success': True, 'message': 'Session cancelled'})
    
    return jsonify({'success': False, 'error': 'Session not found'}), 404

@app.route('/active', methods=['GET'])
def list_active():
    """List active sessions"""
    with session_lock:
        sessions = []
        for sid, session in active_sessions.items():
            sessions.append({
                'session_id': sid,
                'status': session.status,
                'created_at': session.created_at.isoformat()
            })
        
        return jsonify({
            'success': True,
            'active_count': len(sessions),
            'max_sessions': MAX_CONCURRENT_SESSIONS,
            'sessions': sessions
        })

# ==================== MAIN ====================
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
