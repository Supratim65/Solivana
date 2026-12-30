import os

from flask import Flask, render_template, request, jsonify, session, send_from_directory, redirect, Response

from utils.chatbot_helpers import (
    build_welcome_message,
    get_chat_reply,
    get_chat_status,
    is_crisis_message,
    load_env_file,
)
from utils.assessment_tools import start_assessment, process_answer
from utils.user_db import verify_student, register_student
from utils.captcha import generate_captcha_code, generate_captcha_svg
from utils.wellness_store import (
    ALLOWED_FOCUS_AREAS,
    append_chat_message,
    build_user_context,
    clear_all_user_data,
    clear_chat_messages,
    get_chat_messages,
    get_conversation_turns,
    get_preferences,
    get_recent_moods,
    get_recent_screeners,
    log_mood,
    log_screener_result,
    save_preferences,
)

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


def _current_user():
    return session.get('user')


def _current_email():
    user = _current_user()
    return (user.get('email') or '').strip().lower() if user else ''


def _context_summary(user_context):
    recent_moods = user_context.get('recent_moods') or []
    recent_screeners = user_context.get('recent_screeners') or []
    return {
        'preferred_name': user_context.get('preferred_name') or '',
        'tone': user_context.get('tone') or 'warm',
        'focus_areas': user_context.get('focus_areas') or [],
        'share_mood': bool(user_context.get('share_mood', True)),
        'share_screener': bool(user_context.get('share_screener', True)),
        'has_personal_note': bool((user_context.get('personal_note') or '').strip()),
        'latest_mood': recent_moods[0] if recent_moods else None,
        'latest_screener': recent_screeners[0] if recent_screeners else None,
    }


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
        if (request.path.startswith('/api/') or
            request.path.startswith('/chat') or
            request.path.startswith('/screener/')):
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


# Personalization preferences API
@app.route('/api/preferences', methods=['GET', 'PUT', 'POST'])
def api_preferences():
    user = _current_user()
    email = _current_email()
    if request.method == 'GET':
        prefs = get_preferences(email, user=user)
        return jsonify({
            'preferences': prefs,
            'allowed_focus_areas': list(ALLOWED_FOCUS_AREAS),
        })

    data = request.get_json(silent=True) or {}
    saved = save_preferences(email, data)
    ctx = build_user_context(user)
    return jsonify({
        'success': True,
        'preferences': saved,
        'context_summary': _context_summary(ctx),
        'welcome': build_welcome_message(ctx),
    })


# Mood check-in API (shared between Home page and Saathi chatbot)
@app.route('/api/mood', methods=['GET', 'POST'])
def api_mood():
    email = _current_email()
    if request.method == 'GET':
        return jsonify({'moods': get_recent_moods(email, limit=14)})

    data = request.get_json(silent=True) or {}
    mood = (data.get('mood') or '').strip().lower()
    note = data.get('note') or ''
    try:
        entry = log_mood(email, mood, note)
    except ValueError:
        return jsonify({'error': 'Invalid mood value.'}), 400
    ctx = build_user_context(_current_user())
    return jsonify({
        'success': True,
        'entry': entry,
        'context_summary': _context_summary(ctx),
    })


# Screener history API
@app.route('/api/screeners/history', methods=['GET'])
def api_screener_history():
    email = _current_email()
    return jsonify({'results': get_recent_screeners(email, limit=10)})


# Full privacy reset: clears preferences, mood logs, screener results, and chat messages
@app.route('/api/personalization/clear', methods=['POST'])
def api_clear_personalization():
    email = _current_email()
    clear_all_user_data(email)
    session.pop('assessment', None)
    ctx = build_user_context(_current_user())
    return jsonify({
        'success': True,
        'context_summary': _context_summary(ctx),
        'welcome': build_welcome_message(ctx),
    })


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


# Logout endpoint (preserves saved personalization & wellness history for next sign-in)
@app.route('/logout')
def logout():
    session.pop('user', None)
    session.pop('assessment', None)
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


# Persistent chat history + personalized greeting loader
@app.route('/chat/history', methods=['GET'])
def chat_history():
    user = _current_user()
    email = _current_email()
    ctx = build_user_context(user)
    return jsonify({
        'messages': get_chat_messages(email, limit=40),
        'welcome': build_welcome_message(ctx),
        'context_summary': _context_summary(ctx),
    })


# Chat API endpoint
@app.route('/chat', methods=['POST'])
def chat():
    data = request.get_json(silent=True) or {}
    user_message = (data.get('message') or '').strip()
    user = _current_user()
    email = _current_email()

    if not user_message:
        return jsonify({'response': "I'm here whenever you're ready to share. How are you feeling today?"})

    user_context = build_user_context(user)

    # Safety first: crisis messages always bypass any active screener & cloud API
    if is_crisis_message(user_message):
        session.pop('assessment', None)
        bot_response, meta = get_chat_reply(user_message, [], user_context=user_context)
        append_chat_message(email, 'user', user_message, is_crisis=False)
        append_chat_message(
            email,
            'assistant',
            bot_response,
            is_crisis=True,
            meta={'helplines': meta.get('helplines', [])},
        )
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
            if 'score' in result and 'max_score' in result:
                log_screener_result(
                    email,
                    result.get('type', ''),
                    result['score'],
                    result['max_score'],
                    result.get('severity', ''),
                )
                ctx_after = build_user_context(user)
                result['context_summary'] = _context_summary(ctx_after)
                summary_text = (
                    f"{result.get('name', 'Screener')} completed — "
                    f"Score: {result['score']}/{result['max_score']} ({result.get('severity', '')}). "
                    f"{result.get('feedback', '')}"
                )
                append_chat_message(email, 'assistant', summary_text, meta={'type': 'screener_result'})
        else:
            session['assessment'] = assessment
            session.modified = True
        return jsonify(result)

    # Normal personalized LLM / fallback response
    history = get_conversation_turns(email, limit_turns=10)
    bot_response, meta = get_chat_reply(user_message, history, user_context=user_context)
    append_chat_message(email, 'user', user_message)
    append_chat_message(
        email,
        'assistant',
        bot_response,
        meta={'provider': meta.get('provider'), 'label': meta.get('label'), 'ai_active': meta.get('ai_active')},
    )

    return jsonify({
        'response': bot_response,
        'is_crisis': meta.get('is_crisis', False),
        'meta': meta,
        'context_summary': _context_summary(user_context),
    })


@app.route('/chat/reset', methods=['POST'])
def chat_reset():
    email = _current_email()
    clear_chat_messages(email)
    session.pop('assessment', None)
    ctx = build_user_context(_current_user())
    return jsonify({
        'success': True,
        'welcome': build_welcome_message(ctx),
        'context_summary': _context_summary(ctx),
    })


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
