from collections import OrderedDict
from datetime import datetime
import os
import threading
import uuid

from flask import Flask, render_template, request, jsonify, session, send_from_directory, redirect, Response

from utils.chatbot_helpers import get_chat_reply, get_chat_status, is_crisis_message, load_env_file
from utils.assessment_tools import start_assessment, process_answer
from utils.user_db import verify_student, register_student
from utils.captcha import generate_captcha_code, generate_captcha_svg

# Load local .env if present (OS env vars always take precedence on cloud hosts)
load_env_file()

app = Flask(__name__, instance_relative_config=True)

# Load base config, then optional instance-specific config, then env overrides
app.config.from_pyfile(os.path.join(app.root_path, 'config.py'))
app.config.from_pyfile('config.py', silent=True)

env_secret = os.getenv('SECRET_KEY')
if env_secret:
    app.config['SECRET_KEY'] = env_secret
elif not app.config.get('SECRET_KEY'):
    app.config['SECRET_KEY'] = os.urandom(24).hex()

# Allow explicit env override for cookie security when deployed behind HTTPS
if os.getenv('SESSION_COOKIE_SECURE') is not None:
    app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'

# Server-side bounded conversation store (avoids Flask's ~4 KB browser cookie limit)
_MAX_HISTORY_TURNS = 20
_MAX_SESSIONS = 1000
_history_lock = threading.Lock()
_chat_histories = OrderedDict()


def _get_chat_sid():
    sid = session.get('chat_sid')
    if not sid:
        sid = uuid.uuid4().hex
        session['chat_sid'] = sid
    return sid


def _get_history(sid):
    with _history_lock:
        history = _chat_histories.get(sid)
        if history is not None:
            _chat_histories.move_to_end(sid)
            return list(history)
        return []


def _append_history(sid, user_msg, bot_msg):
    with _history_lock:
        history = _chat_histories.get(sid, [])
        history.append({
            'user': user_msg,
            'bot': bot_msg,
            'time': datetime.now().strftime("%H:%M"),
        })
        if len(history) > _MAX_HISTORY_TURNS:
            history = history[-_MAX_HISTORY_TURNS:]
        _chat_histories[sid] = history
        _chat_histories.move_to_end(sid)
        while len(_chat_histories) > _MAX_SESSIONS:
            _chat_histories.popitem(last=False)


def _clear_history(sid):
    with _history_lock:
        _chat_histories.pop(sid, None)


# Make current student user accessible in all templates
@app.context_processor
def inject_user():
    return {'user': session.get('user'), 'current_user': session.get('user')}


# Require student authentication before accessing the portal
@app.before_request
def require_student_login():
    public_paths = {
        '/health',
        '/login', '/login.html',
        '/api/captcha-image', '/api/login', '/api/register',
        '/logout',
    }
    if request.path in public_paths:
        return None
    if (request.path.startswith('/static') or
        request.path.endswith('.css') or
        request.path.endswith('.js') or
        request.path.endswith('.ico') or
        request.path.endswith('.png') or
        request.path.endswith('.jpg')):
        return None
    if not session.get('user'):
        if request.path.startswith('/api/') or request.path in ('/chat', '/chat/reset') or request.path.startswith('/screener/'):
            return jsonify({'error': 'Authentication required', 'redirect': '/login.html'}), 401
        return redirect('/login.html')


# Health check endpoint for cloud hosting platforms
@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'chat': get_chat_status()})


# Public chat engine status (never leaks API keys)
@app.route('/api/chat-status')
def chat_status():
    return jsonify(get_chat_status())


# Captcha verification image endpoint
@app.route('/api/captcha-image')
def captcha_image():
    code = generate_captcha_code(5)
    session['captcha'] = code
    svg_data = generate_captcha_svg(code)
    return Response(svg_data, mimetype='image/svg+xml')


# Student login API
@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or {}
    identifier = data.get('identifier', '').strip()
    password = data.get('password', '')
    captcha = data.get('captcha', '').strip()

    expected_captcha = session.get('captcha', '')
    if not captcha or captcha.upper() != expected_captcha.upper():
        return jsonify({'success': False, 'message': 'Incorrect verification CAPTCHA code. Please try again.'})

    user, msg = verify_student(identifier, password)
    if not user:
        return jsonify({'success': False, 'message': msg})

    session['user'] = user
    session.pop('captcha', None)
    return jsonify({'success': True, 'user': user, 'redirect': '/'})


# Student registration API
@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.get_json(silent=True) or {}
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    student_id = data.get('student_id', '').strip()
    department = data.get('department', '').strip()
    year = data.get('year', '').strip()
    password = data.get('password', '')
    captcha = data.get('captcha', '').strip()

    expected_captcha = session.get('captcha', '')
    if not captcha or captcha.upper() != expected_captcha.upper():
        return jsonify({'success': False, 'message': 'Incorrect verification CAPTCHA code. Please try again.'})

    if not (name and email and student_id and department and year and password):
        return jsonify({'success': False, 'message': 'Please fill out all student fields.'})

    if len(password) < 6:
        return jsonify({'success': False, 'message': 'Password must be at least 6 characters long.'})

    success, msg = register_student(name, email, password, student_id, department, year)
    if not success:
        return jsonify({'success': False, 'message': msg})

    user = {
        'name': name,
        'email': email,
        'student_id': student_id,
        'department': department,
        'year': year,
    }
    session['user'] = user
    session.pop('captcha', None)
    return jsonify({'success': True, 'message': 'Student registration successful!', 'redirect': '/'})


# Logout endpoint
@app.route('/logout')
def logout():
    sid = session.get('chat_sid')
    if sid:
        _clear_history(sid)
    session.pop('user', None)
    session.pop('assessment', None)
    session.pop('chat_sid', None)
    return redirect('/login.html')


RESOURCES = {
    'breathing': {
        'title': 'Box Breathing (4-4-4-4)',
        'content': 'Follow the gentle rhythm below: Inhale for 4 seconds, hold for 4 seconds, exhale for 4 seconds, and hold for 4 seconds. Repeat 4 cycles to calm your nervous system.',
        'type': 'breathing_widget',
    },
    'grounding': {
        'title': '5-4-3-2-1 Grounding Exercise',
        'content': (
            'Look around and slowly name:\n'
            '• 5 things you can see\n'
            '• 4 things you can physically touch\n'
            '• 3 sounds you can hear\n'
            '• 2 things you can smell\n'
            '• 1 slow, steady exhale\n\n'
            'This brings racing thoughts back into the present moment.'
        ),
        'type': 'exercise',
    },
    'sleep_meditation': {
        'title': 'Guided Sleep Wind-Down',
        'content': (
            'Settle into a comfortable position and dim your screen. Let your jaw unclench and your shoulders drop. '
            'Breathe in slowly for 4 counts, exhale gently for 6 counts. With each exhale, imagine letting go of one tension—'
            'first your forehead, then your hands, then your legs. For soothing ambient audio, visit the Sleep page below.'
        ),
        'type': 'page_link',
        'page_url': '/sleep.html',
        'page_label': 'Open Sleep Sounds & Tips',
    },
    'campus_resources': {
        'title': 'Campus & 24/7 Support Resources',
        'content': (
            'Campus Counseling Center: Mon–Fri, 9:00 AM – 5:00 PM (Student Activity Building, Room 204).\n'
            'Tele-MANAS (24/7 Free Govt. Helpline): 14416 or 1800-891-4416\n'
            'Vandrevala Foundation (24/7 Free): +91 9999 666 555\n'
            'Emergency Services: 112'
        ),
        'type': 'page_link',
        'page_url': '/resources.html',
        'page_label': 'View All Helplines & Resources',
    },
}


# Root static file helpers to support relative asset links
@app.route('/<string:file_name>.css')
def serve_css(file_name):
    return send_from_directory(os.path.join(app.root_path, 'static', 'css'), f"{file_name}.css")


@app.route('/<string:file_name>.js')
def serve_js(file_name):
    return send_from_directory(os.path.join(app.root_path, 'static', 'js'), f"{file_name}.js")


@app.route('/logo.png')
def serve_logo():
    return send_from_directory(os.path.join(app.root_path, 'static', 'images'), 'logo.png')


@app.route('/favicon.ico')
@app.route('/favicon.png')
def serve_favicon():
    return send_from_directory(os.path.join(app.root_path, 'static', 'images'), 'favicon.png')


# Page routes
@app.route('/')
@app.route('/index.html')
def home():
    if not session.get('user'):
        return redirect('/login.html')
    return render_template('index.html', user=session['user'])


@app.route('/chatbot')
@app.route('/chatbot.html')
def chatbot():
    return render_template('chatbot.html')


@app.route('/doctors')
@app.route('/doctors.html')
def doctors():
    return render_template('doctors.html')


@app.route('/blog')
@app.route('/blog.html')
def blog():
    return render_template('blog.html')


@app.route('/ebook')
@app.route('/ebook.html')
def ebook():
    return render_template('ebook.html')


@app.route('/journal')
@app.route('/journal.html')
def journal():
    return render_template('journal.html')


@app.route('/meditation')
@app.route('/meditation.html')
def meditation():
    return render_template('meditation.html')


@app.route('/podcast')
@app.route('/podcast.html')
def podcast():
    return render_template('podcast.html')


@app.route('/sleep')
@app.route('/sleep.html')
def sleep():
    return render_template('sleep.html')


@app.route('/asmr')
@app.route('/asmr.html')
def asmr():
    return render_template('asmr.html')


@app.route('/login')
@app.route('/login.html')
def login():
    if session.get('user'):
        return redirect('/')
    return render_template('login.html')


@app.route('/counselling')
@app.route('/counselling.html')
def counselling():
    return render_template('counselling.html')


@app.route('/resources')
@app.route('/resources.html')
def resources():
    return render_template('resources.html')


@app.route('/contact')
@app.route('/contact.html')
def contact():
    return render_template('contact.html')


@app.route('/about')
@app.route('/about.html')
def about():
    return render_template('about.html')


# Chat API endpoint
@app.route('/chat', methods=['POST'])
def chat():
    data = request.get_json(silent=True) or {}
    user_message = (data.get('message') or '').strip()
    sid = _get_chat_sid()

    if not user_message:
        return jsonify({'response': "I'm here whenever you're ready to share. How are you feeling today?"})

    # Safety first: crisis messages always bypass any active screener & cloud API
    if is_crisis_message(user_message):
        session.pop('assessment', None)
        bot_response, meta = get_chat_reply(user_message, [])
        _append_history(sid, user_message, bot_response)
        return jsonify({
            'response': bot_response,
            'is_crisis': True,
            'helplines': meta.get('helplines', []),
            'meta': meta,
        })

    # Active PHQ-2 / GAD-2 screener handling
    if 'assessment' in session:
        if user_message.lower() in ('cancel', 'stop', 'exit', 'quit'):
            session.pop('assessment', None)
            return jsonify({
                'response': "No problem—we've paused the screener. Feel free to talk about whatever is on your mind.",
                'meta': get_chat_status(),
            })

        assessment = session['assessment']
        result = process_answer(assessment, user_message)
        if result.get('completed'):
            session.pop('assessment', None)
        else:
            session['assessment'] = assessment
            session.modified = True
        return jsonify(result)

    # Normal LLM / fallback response
    history = _get_history(sid)
    bot_response, meta = get_chat_reply(user_message, history)
    _append_history(sid, user_message, bot_response)

    return jsonify({
        'response': bot_response,
        'is_crisis': meta.get('is_crisis', False),
        'meta': meta,
    })


@app.route('/chat/reset', methods=['POST'])
def chat_reset():
    sid = session.get('chat_sid')
    if sid:
        _clear_history(sid)
    session.pop('assessment', None)
    return jsonify({'success': True})


@app.route('/screener/<screener_type>', methods=['GET'])
def start_screener(screener_type):
    assessment = start_assessment(screener_type)
    if assessment is None:
        return jsonify({'error': 'Unknown screener type. Use phq2 or gad2.'}), 400

    session['assessment'] = assessment
    session.modified = True
    return jsonify({
        'type': assessment['type'],
        'name': assessment['name'],
        'question': assessment['questions'][0],
        'options': assessment['options'],
        'question_number': 1,
        'total_questions': len(assessment['questions']),
    })


@app.route('/screener/cancel', methods=['POST'])
def cancel_screener():
    session.pop('assessment', None)
    return jsonify({'success': True})


@app.route('/resources/<resource_type>', methods=['GET'])
def get_resource(resource_type):
    if resource_type in RESOURCES:
        return jsonify(RESOURCES[resource_type])
    return jsonify({'error': 'Resource not found'}), 404


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    debug_mode = os.getenv('FLASK_DEBUG', 'true').lower() == 'true'
    host = os.getenv('HOST', '127.0.0.1' if debug_mode else '0.0.0.0')
    app.run(host=host, port=port, debug=debug_mode)
