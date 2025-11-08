from flask import Flask, request, jsonify, send_file, Response
from flask_cors import CORS
import requests
import json
import sqlite3
from datetime import datetime
import threading
import time
import os
import re
from difflib import SequenceMatcher

app = Flask(__name__)
CORS(app)

# Get Ollama URL from environment or use default
OLLAMA_BASE = os.getenv('OLLAMA_URL', 'http://ollama:11434/api/generate')
OLLAMA_URL = OLLAMA_BASE
MODEL_NAME = os.getenv('MODEL_NAME', 'llama3.2:1b')

# Database setup
DB_PATH = os.getenv('DB_PATH', 'chat_history.db')

# Emergency locations
USER_LOCATION = {
    'lat': 14.553,
    'lon': 121.052916667,
    'address': 'Manila, Philippines'
}

EVACUATION_CENTER = {
    'lat': 14.553694444,
    'lon': 121.048750,
    'name': 'Emergency Evacuation Center'
}

# Emergency keywords that might be typed in panic
EMERGENCY_KEYWORDS = [
    'help', 'helpp', 'halp', 'hlep', 'helo', 'hepl',
    'emergency', 'emrgency', 'emergancy', 'emergnecy',
    'fire', 'fir', 'fyre', 'fier',
    'flood', 'flod', 'floud', 'fllod',
    'earthquake', 'earthqake', 'erthquake', 'quake',
    'injured', 'injurd', 'hurt', 'hrt',
    'trapped', 'trapd', 'stuck', 'stuk',
    'danger', 'dangr', 'dnger',
    'save', 'sav', 'sabe',
    'evacuate', 'evacute', 'evac',
    'need', 'ned', 'nedd',
    'please', 'plz', 'pls', 'pleas',
    'cant', 'cannot', "can't",
    'scared', 'scrd', 'afraid', 'fear'
]

def calculate_similarity(str1, str2):
    """Calculate similarity ratio between two strings"""
    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()

def detect_panic_typing(text):
    """
    Detect signs of panic typing:
    - Repeated characters (helppp, noooo)
    - All caps
    - Excessive punctuation
    - Very short bursts
    - Jumbled words
    """
    indicators = {
        'repeated_chars': False,
        'all_caps': False,
        'excessive_punctuation': False,
        'very_short': False,
        'jumbled_likely': False,
        'panic_score': 0
    }
    
    # Check for repeated characters (3+ in a row)
    if re.search(r'(.)\1{2,}', text):
        indicators['repeated_chars'] = True
        indicators['panic_score'] += 2
    
    # Check if mostly uppercase (excluding single letters)
    if len(text) > 3:
        text_no_space = text.replace(' ', '')
        if len(text_no_space) > 0:
            upper_ratio = sum(1 for c in text_no_space if c.isupper()) / len(text_no_space)
            if upper_ratio > 0.6:
                indicators['all_caps'] = True
                indicators['panic_score'] += 1
    
    # Check for excessive punctuation
    punct_count = sum(1 for c in text if c in '!?.')
    if punct_count > 3:
        indicators['excessive_punctuation'] = True
        indicators['panic_score'] += 1
    
    # Check if very short and fragmented
    words = text.split()
    if len(words) <= 3 and len(text) < 15:
        indicators['very_short'] = True
        indicators['panic_score'] += 1
    
    # Check for potential jumbled words
    for word in words:
        if len(word) > 3:
            word_clean = word.lower().strip('.,!?')
            # Check against emergency keywords
            for keyword in EMERGENCY_KEYWORDS:
                if len(word_clean) == len(keyword):
                    similarity = calculate_similarity(word_clean, keyword)
                    if 0.5 <= similarity < 0.85:  # Similar but not exact
                        indicators['jumbled_likely'] = True
                        indicators['panic_score'] += 2
                        break
            if indicators['jumbled_likely']:
                break
    
    return indicators

def correct_panic_text(text):
    """
    Attempt to correct panic typing:
    1. Remove excessive repeated characters
    2. Fix common typos in emergency keywords
    3. Expand abbreviations
    """
    corrected = text
    corrections_made = []
    
    # Remove excessive repeated characters (keep max 2)
    if re.search(r'(.)\1{2,}', corrected):
        corrected = re.sub(r'(.)\1{2,}', r'\1\1', corrected)
        corrections_made.append("removed repeated characters")
    
    # Split into words for correction
    words = corrected.split()
    corrected_words = []
    
    for word in words:
        original_word = word
        # Preserve punctuation at the end
        trailing_punct = ''
        word_clean = word
        if word and word[-1] in '.,!?':
            trailing_punct = word[-1]
            word_clean = word[:-1]
        
        word_lower = word_clean.lower()
        
        # Try to match against emergency keywords
        best_match = None
        best_score = 0
        
        for keyword in EMERGENCY_KEYWORDS:
            similarity = calculate_similarity(word_lower, keyword)
            if similarity > best_score and similarity >= 0.6:
                best_score = similarity
                best_match = keyword
        
        if best_match and best_score >= 0.6 and best_match != word_lower:
            corrected_words.append(best_match + trailing_punct)
            corrections_made.append(f"'{original_word}' → '{best_match}'")
        else:
            corrected_words.append(word)
    
    corrected = ' '.join(corrected_words)
    
    return corrected, corrections_made

def analyze_distress_level(text, panic_indicators):
    """
    Analyze the distress level of the message
    Returns: 'critical', 'high', 'moderate', 'low'
    """
    score = panic_indicators['panic_score']
    
    # Check for critical emergency words
    critical_words = ['fire', 'flood', 'earthquake', 'injured', 'trapped', 'dying', 'blood']
    for word in critical_words:
        if word in text.lower():
            score += 3
    
    # Check for urgent words
    urgent_words = ['help', 'emergency', 'please', 'now', 'quick', 'fast', 'urgent']
    for word in urgent_words:
        if word in text.lower():
            score += 1
    
    if score >= 7:
        return 'critical'
    elif score >= 4:
        return 'high'
    elif score >= 2:
        return 'moderate'
    else:
        return 'low'

def generate_calm_response_prefix(distress_level):
    """Generate a calming prefix based on distress level"""
    if distress_level == 'critical':
        return "🚨 I understand you're in an urgent situation. Take a deep breath. I'm here to help."
    elif distress_level == 'high':
        return "⚠️ I can see you need immediate help. Stay as calm as possible."
    elif distress_level == 'moderate':
        return "I'm here to help you. Let me understand your situation."
    else:
        return ""

def init_db():
    """Initialize SQLite database for conversation history"""
    # Ensure directory exists
    db_dir = os.path.dirname(DB_PATH)
    if db_dir and not os.path.exists(db_dir):
        try:
            os.makedirs(db_dir, exist_ok=True)
            print(f"Created database directory: {db_dir}")
        except Exception as e:
            print(f"Error creating directory: {e}")
    
    print(f"Database path: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check if table exists and has correct schema
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='conversations'")
    table_exists = cursor.fetchone()
    
    if table_exists:
        # Check if new columns exist
        cursor.execute("PRAGMA table_info(conversations)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'corrected_message' not in columns:
            print("Upgrading database schema...")
            # Add missing columns
            try:
                cursor.execute("ALTER TABLE conversations ADD COLUMN corrected_message TEXT")
            except:
                pass
            try:
                cursor.execute("ALTER TABLE conversations ADD COLUMN panic_score INTEGER DEFAULT 0")
            except:
                pass
            try:
                cursor.execute("ALTER TABLE conversations ADD COLUMN distress_level TEXT DEFAULT 'low'")
            except:
                pass
            conn.commit()
            print("Database schema upgraded!")
    else:
        # Create new table
        cursor.execute('''
            CREATE TABLE conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                message TEXT NOT NULL,
                corrected_message TEXT,
                panic_score INTEGER DEFAULT 0,
                distress_level TEXT DEFAULT 'low',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE INDEX idx_session 
            ON conversations(session_id, timestamp)
        ''')
        conn.commit()
        print("Database created!")
    
    conn.close()

def get_conversation_history(session_id, limit=10):
    """Retrieve recent conversation history"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT role, message, corrected_message FROM conversations 
        WHERE session_id = ? 
        ORDER BY timestamp DESC 
        LIMIT ?
    ''', (session_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return [(role, msg, corrected if corrected else msg) for role, msg, corrected in reversed(rows)]

def save_message(session_id, role, message, corrected_message=None, panic_score=0, distress_level='low'):
    """Save a message to the database"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO conversations (session_id, role, message, corrected_message, panic_score, distress_level) 
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (session_id, role, message, corrected_message, panic_score, distress_level))
    conn.commit()
    conn.close()

def cleanup_old_messages(session_id, keep_last=20):
    """Keep only recent messages to maintain small DB size"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        DELETE FROM conversations 
        WHERE session_id = ? 
        AND id NOT IN (
            SELECT id FROM conversations 
            WHERE session_id = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        )
    ''', (session_id, session_id, keep_last))
    conn.commit()
    conn.close()

def get_route_directions(start_lat, start_lon, end_lat, end_lon):
    """Get route directions using OSRM API"""
    try:
        url = f"http://router.project-osrm.org/route/v1/driving/{start_lon},{start_lat};{end_lon},{end_lat}"
        params = {
            'overview': 'full',
            'geometries': 'geojson',
            'steps': 'true'
        }
        
        response = requests.get(url, params=params, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            
            if data.get('code') == 'Ok' and data.get('routes') and len(data['routes']) > 0:
                route = data['routes'][0]
                
                distance_m = route.get('distance', 0)
                duration_s = route.get('duration', 0)
                
                steps = []
                if 'legs' in route:
                    for leg in route['legs']:
                        if 'steps' in leg:
                            for step in leg['steps']:
                                instruction = step.get('maneuver', {}).get('instruction', '')
                                step_distance = step.get('distance', 0)
                                if instruction:
                                    steps.append({
                                        'instruction': instruction,
                                        'distance': f"{step_distance:.0f}m"
                                    })
                
                coordinates = route.get('geometry', {}).get('coordinates', [])
                
                return {
                    'success': True,
                    'distance': f"{distance_m:.0f} meters ({distance_m/1000:.2f} km)",
                    'duration': f"{int(duration_s/60)} minutes",
                    'steps': steps,
                    'coordinates': coordinates
                }
        
        return {
            'success': False,
            'error': 'Could not find route'
        }
        
    except Exception as e:
        print(f"Route error: {e}")
        return {
            'success': False,
            'error': str(e)
        }

def keep_model_alive():
    """Send periodic keep-alive requests to prevent model unloading"""
    while True:
        try:
            requests.post(
                OLLAMA_URL,
                json={
                    "model": MODEL_NAME,
                    "prompt": "",
                    "stream": False,
                    "keep_alive": "10m"
                },
                timeout=5
            )
        except Exception:
            pass
        time.sleep(300)

# Start keep-alive thread
keep_alive_thread = threading.Thread(target=keep_model_alive, daemon=True)
keep_alive_thread.start()

@app.route('/')
def home():
    """Serve the chat interface"""
    return send_file('index.html')

@app.route('/chat/stream', methods=['POST'])
def chat_stream():
    """Handle chat messages with streaming response - panic aware"""
    data = request.json
    user_message = data.get('message', '')
    session_id = data.get('session_id', 'default')

    if not user_message:
        return jsonify({'error': 'No message provided'}), 400

    def generate():
        full_response = ""
        try:
            # PANIC DETECTION AND CORRECTION
            panic_indicators = detect_panic_typing(user_message)
            corrected_message, corrections = correct_panic_text(user_message)
            distress_level = analyze_distress_level(corrected_message, panic_indicators)
            
            # Log panic analysis
            if panic_indicators['panic_score'] > 0:
                panic_score = panic_indicators['panic_score']
                log_msg = f'⚠️ Panic indicators detected (score: {panic_score})'
                yield f"data: {json.dumps({'log': log_msg})}\n\n"
                
                distress_msg = f'Distress level: {distress_level.upper()}'
                yield f"data: {json.dumps({'log': distress_msg})}\n\n"
            
            if corrections:
                corrections_str = ', '.join(corrections)
                corrections_msg = f'Corrections: {corrections_str}'
                yield f"data: {json.dumps({'log': corrections_msg})}\n\n"
                yield f"data: {json.dumps({'correction_made': True, 'original': user_message, 'corrected': corrected_message})}\n\n"
            
            # Use corrected message for processing
            processing_message = corrected_message
            
            # Check if this is an emergency request
            emergency_triggers = ['help', 'emergency', 'evacuate', 'evacuation', 'fire', 'flood', 'earthquake', 'trapped']
            is_emergency = any(trigger in processing_message.lower() for trigger in emergency_triggers)
            
            # For critical/high distress OR explicit emergency, provide evacuation route
            if distress_level in ['critical', 'high'] or is_emergency:
                # Get route to evacuation center
                route = get_route_directions(
                    USER_LOCATION['lat'], USER_LOCATION['lon'],
                    EVACUATION_CENTER['lat'], EVACUATION_CENTER['lon']
                )
                
                # Save original user message with panic analysis
                save_message(session_id, 'user', user_message, corrected_message, 
                           panic_indicators['panic_score'], distress_level)
                
                # Build emergency response with calming prefix
                calming_prefix = generate_calm_response_prefix(distress_level)
                
                if route['success']:
                    emergency_response = f"""{calming_prefix}

🚨 EMERGENCY EVACUATION ROUTE 🚨

📍 Your Location: 14°33'10.8"N 121°03'10.5"E
🏥 Evacuation Center: 14°33'13.3"N 121°02'55.5"E

📏 Distance: {route['distance']}
⏱️ Estimated Time: {route['duration']}

🗺️ TURN-BY-TURN DIRECTIONS:
"""
                    for i, step in enumerate(route['steps'], 1):
                        emergency_response += f"\n{i}. {step['instruction']} ({step['distance']})"
                    
                    emergency_response += "\n\n✅ SAFETY REMINDERS:"
                    emergency_response += "\n• Stay calm and breathe deeply"
                    emergency_response += "\n• Follow the route carefully"
                    emergency_response += "\n• Call 911 if you need immediate assistance"
                    emergency_response += "\n• Stay in well-lit areas if possible"
                    
                    if distress_level == 'critical':
                        emergency_response += "\n\n🚨 EMERGENCY HOTLINES:"
                        emergency_response += "\n• National Emergency: 911"
                        emergency_response += "\n• Philippine Red Cross: 143"
                        emergency_response += "\n• NDRRMC: (02) 8911-1406"
                    
                    # Stream the response token by token
                    for char in emergency_response:
                        yield f"data: {json.dumps({'token': char})}\n\n"
                        time.sleep(0.001)  # Small delay for better streaming
                    
                    # Send route coordinates for map
                    if route.get('coordinates'):
                        yield f"data: {json.dumps({'route_coordinates': route['coordinates']})}\n\n"
                    
                    full_response = emergency_response
                else:
                    error_msg = f"{calming_prefix}\n\n⚠️ Could not calculate route: {route.get('error', 'Unknown error')}\n\nPlease call 911 for immediate assistance."
                    for char in error_msg:
                        yield f"data: {json.dumps({'token': char})}\n\n"
                    full_response = error_msg
                
                save_message(session_id, 'assistant', full_response)
                cleanup_old_messages(session_id, keep_last=20)
                yield "data: [DONE]\n\n"
                return
            
            # Normal conversation with panic awareness
            save_message(session_id, 'user', user_message, corrected_message,
                        panic_indicators['panic_score'], distress_level)
            
            # Get conversation history
            history = get_conversation_history(session_id, limit=10)
            
            # Build context-aware prompt with panic awareness
            full_prompt = f"""You are a calm, helpful emergency assistant AI. The user may be in distress.

DISTRESS LEVEL: {distress_level.upper()}
USER MESSAGE (corrected): {processing_message}

Important guidelines:
- Stay calm and reassuring
- Provide clear, simple instructions
- If user seems panicked, remind them to breathe
- If situation is urgent, tell them to type 'help' for evacuation route or call 911
- Keep responses concise and actionable
"""
            
            if distress_level in ['critical', 'high']:
                full_prompt += "\n⚠️ USER APPEARS TO BE IN DISTRESS - Be extra calm and clear\n"
            
            if len(history) > 1:
                full_prompt += "\nRecent conversation:\n"
                for role, msg, corrected in history[:-1]:
                    if role == 'user':
                        full_prompt += f"User: {corrected}\n"
                    else:
                        full_prompt += f"Assistant: {msg}\n"
                full_prompt += "\n"
            
            full_prompt += f"User: {processing_message}\nAssistant:"
            
            log_msg = f'Processing with distress level: {distress_level}'
            yield f"data: {json.dumps({'log': log_msg})}\n\n"

            # Send to Ollama with streaming
            ollama_payload = {
                "model": MODEL_NAME,
                "prompt": full_prompt,
                "stream": True,
                "keep_alive": "10m",
                "options": {
                    "temperature": 0.7,
                    "top_p": 0.9
                }
            }

            with requests.post(
                OLLAMA_URL,
                json=ollama_payload,
                stream=True,
                timeout=300
            ) as response:
                
                if response.status_code == 200:
                    for line in response.iter_lines():
                        if line:
                            try:
                                chunk = json.loads(line.decode('utf-8'))
                                if 'response' in chunk and chunk['response']:
                                    token = chunk['response']
                                    full_response += token
                                    yield f"data: {json.dumps({'token': token})}\n\n"
                                
                                if chunk.get('done', False):
                                    save_message(session_id, 'assistant', full_response)
                                    cleanup_old_messages(session_id, keep_last=20)
                                    yield "data: [DONE]\n\n"
                                    break
                            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                                continue
                else:
                    error_msg = f"Ollama error: {response.status_code}"
                    yield f"data: {json.dumps({'error': error_msg})}\n\n"

        except Exception as e:
            print(f"Error in chat_stream: {e}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return Response(
        generate(),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive'
        }
    )

@app.route('/clear', methods=['POST'])
def clear_history():
    """Clear conversation history for a session"""
    try:
        data = request.json
        session_id = data.get('session_id', 'default')
        
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM conversations WHERE session_id = ?', (session_id,))
        conn.commit()
        conn.close()
        
        return jsonify({'status': 'success'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/history/<session_id>', methods=['GET'])
def get_history(session_id):
    """Get conversation history for debugging"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT role, message, corrected_message, panic_score, distress_level, timestamp 
            FROM conversations 
            WHERE session_id = ? 
            ORDER BY timestamp DESC 
            LIMIT 50
        ''', (session_id,))
        rows = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'session_id': session_id,
            'message_count': len(rows),
            'messages': [{
                'role': row[0],
                'message': row[1],
                'corrected_message': row[2],
                'panic_score': row[3],
                'distress_level': row[4],
                'timestamp': row[5]
            } for row in rows]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/health', methods=['GET'])
def health():
    """Check if Ollama is accessible"""
    try:
        health_url = OLLAMA_URL.replace('/api/generate', '/api/tags')
        response = requests.get(health_url, timeout=5)
        if response.status_code == 200:
            models = response.json().get('models', [])
            model_names = [m.get('name') for m in models]
            return jsonify({
                'status': 'healthy', 
                'ollama': 'connected',
                'ollama_url': OLLAMA_URL,
                'models': model_names,
                'emergency_mode': 'enabled',
                'panic_detection': 'active'
            })
        else:
            return jsonify({'status': 'unhealthy', 'ollama': 'error'}), 503
    except Exception as e:
        return jsonify({
            'status': 'unhealthy', 
            'ollama': 'disconnected',
            'ollama_url': OLLAMA_URL,
            'error': str(e)
        }), 503

if __name__ == '__main__':
    print("=" * 50)
    print(f"DB_PATH environment: {os.getenv('DB_PATH', 'not set')}")
    print(f"Using DB_PATH: {DB_PATH}")
    print("=" * 50)
    print("Initializing database...")
    init_db()
    print("=" * 50)
    print("🚨 PANIC-AWARE EMERGENCY SYSTEM 🚨")
    print("Features:")
    print("• Panic typing detection")
    print("• Automatic typo correction")
    print("• Distress level analysis")
    print("• Context-aware responses")
    print("=" * 50)
    print(f"User Location: {USER_LOCATION['lat']}, {USER_LOCATION['lon']}")
    print(f"Evacuation Center: {EVACUATION_CENTER['lat']}, {EVACUATION_CENTER['lon']}")
    print("=" * 50)
    print(f"Ollama URL: {OLLAMA_URL}")
    print(f"Model: {MODEL_NAME}")
    print("=" * 50)
    print("Chat interface: http://localhost:5000")
    print("Health check: http://localhost:5000/health")
    print("=" * 50)
    
    try:
        app.run(debug=False, host='0.0.0.0', port=5000, threaded=True)
    except KeyboardInterrupt:
        print("\n" + "=" * 50)
        print("Server stopped by user")
        print("=" * 50)