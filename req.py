"""
Zefoy.com API Server for Render.com
Complete version with API key authentication
"""

from flask import Flask, request, jsonify, g
from flask_cors import CORS
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import requests
import time
import os
import base64
import uuid
import threading
import queue
from datetime import datetime, timedelta
import logging
import tempfile
from functools import wraps
import atexit

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# ==================== CONFIGURATION ====================
# API Keys from environment variables
OCR_API_KEY = os.environ.get('OCR_API_KEY', 'K81438953988957')  # Your OCR.space key
ZEFOY_API_KEY = os.environ.get('ZEFOY_API_KEY', 'zefoy_secret_key_2026')  # Your API key for this service

# Session management
MAX_CONCURRENT_SESSIONS = int(os.environ.get('MAX_SESSIONS', '2'))
SESSION_TIMEOUT = 300  # 5 minutes
CLEANUP_INTERVAL = 60  # Clean up every 60 seconds

# Store active sessions
active_sessions = {}
session_lock = threading.Lock()
processing_queue = queue.Queue()
queue_position = 0

# ==================== API KEY AUTHENTICATION ====================
def require_api_key(f):
    """Decorator to require API key"""
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')
        
        if not api_key:
            return jsonify({
                'success': False,
                'error': 'API key is required',
                'message': 'Please provide API key in X-API-Key header or api_key parameter'
            }), 401
            
        if api_key != ZEFOY_API_KEY:
            return jsonify({
                'success': False,
                'error': 'Invalid API key',
                'message': 'The provided API key is invalid'
            }), 403
            
        return f(*args, **kwargs)
    return decorated

# ==================== CHROME OPTIONS ====================
def get_chrome_options():
    """Get Chrome options for headless mode"""
    chrome_options = Options()
    
    # Essential for Render.com
    chrome_options.add_argument('--headless=new')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    
    # Anti-detection
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_argument('--disable-extensions')
    chrome_options.add_argument('--disable-logging')
    chrome_options.add_argument('--log-level=3')
    chrome_options.add_argument('--silent')
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
    chrome_options.add_experimental_option('use