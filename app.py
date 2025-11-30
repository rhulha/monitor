from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from flask_socketio import SocketIO
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, Monitor, CheckResult, User, Settings
from monitor import MonitorService
from datetime import datetime, timedelta

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production77'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///monitoring.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

monitor_service = None


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        flash('Invalid username or password', 'error')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


@app.route('/setup', methods=['GET', 'POST'])
def setup():
    if User.query.first():
        return redirect(url_for('login'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        if username and password:
            user = User(username=username)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for('dashboard'))

    return render_template('setup.html')


@app.route('/')
@login_required
def dashboard():
    monitors = Monitor.query.all()
    stats = {
        'total': len(monitors),
        'up': sum(1 for m in monitors if m.status == 'up'),
        'down': sum(1 for m in monitors if m.status == 'down'),
        'paused': sum(1 for m in monitors if not m.active)
    }
    return render_template('dashboard.html', monitors=monitors, stats=stats)


@app.route('/monitor/add', methods=['GET', 'POST'])
@login_required
def add_monitor():
    if request.method == 'POST':
        monitor = Monitor(
            name=request.form['name'],
            url=request.form['url'],
            monitor_type=request.form['monitor_type'],
            interval=int(request.form.get('interval', 60)),
            timeout=int(request.form.get('timeout', 10)),
            expected_status=int(request.form.get('expected_status', 200)),
            active=True
        )
        db.session.add(monitor)
        db.session.commit()
        return redirect(url_for('dashboard'))
    return render_template('add_monitor.html')


@app.route('/monitor/<int:monitor_id>')
@login_required
def monitor_detail(monitor_id):
    monitor = Monitor.query.get_or_404(monitor_id)
    since = datetime.utcnow() - timedelta(hours=24)
    results = CheckResult.query.filter(
        CheckResult.monitor_id == monitor_id,
        CheckResult.checked_at >= since
    ).order_by(CheckResult.checked_at.desc()).limit(100).all()

    uptime_24h = calculate_uptime(monitor_id, hours=24)
    uptime_7d = calculate_uptime(monitor_id, hours=168)
    uptime_30d = calculate_uptime(monitor_id, hours=720)

    results_json = [r.to_dict() for r in results]
    return render_template('monitor_detail.html',
                         monitor=monitor,
                         results=results,
                         results_json=results_json,
                         uptime_24h=uptime_24h,
                         uptime_7d=uptime_7d,
                         uptime_30d=uptime_30d)


@app.route('/monitor/<int:monitor_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_monitor(monitor_id):
    monitor = Monitor.query.get_or_404(monitor_id)
    if request.method == 'POST':
        monitor.name = request.form['name']
        monitor.url = request.form['url']
        monitor.monitor_type = request.form['monitor_type']
        monitor.interval = int(request.form.get('interval', 60))
        monitor.timeout = int(request.form.get('timeout', 10))
        monitor.expected_status = int(request.form.get('expected_status', 200))
        db.session.commit()
        return redirect(url_for('monitor_detail', monitor_id=monitor_id))
    return render_template('edit_monitor.html', monitor=monitor)


@app.route('/monitor/<int:monitor_id>/delete', methods=['POST'])
@login_required
def delete_monitor(monitor_id):
    monitor = Monitor.query.get_or_404(monitor_id)
    CheckResult.query.filter_by(monitor_id=monitor_id).delete()
    db.session.delete(monitor)
    db.session.commit()
    return redirect(url_for('dashboard'))


@app.route('/monitor/<int:monitor_id>/toggle', methods=['POST'])
@login_required
def toggle_monitor(monitor_id):
    monitor = Monitor.query.get_or_404(monitor_id)
    monitor.active = not monitor.active
    db.session.commit()
    return redirect(url_for('dashboard'))


@app.route('/api/status')
def api_status():
    monitors = Monitor.query.all()
    return jsonify([{
        'id': m.id,
        'name': m.name,
        'status': m.status,
        'response_time': m.last_response_time,
        'last_check': m.last_check.isoformat() if m.last_check else None
    } for m in monitors])


@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    if request.method == 'POST':
        Settings.set('ntfy_enabled', 'true' if request.form.get('ntfy_enabled') else 'false')
        Settings.set('ntfy_server', request.form.get('ntfy_server', 'https://ntfy.sh'))
        Settings.set('ntfy_topic', request.form.get('ntfy_topic', ''))
        Settings.set('ntfy_notify_up', 'true' if request.form.get('ntfy_notify_up') else 'false')
        flash('Settings saved successfully', 'success')
        return redirect(url_for('settings'))

    return render_template('settings.html',
        ntfy_enabled=Settings.get('ntfy_enabled') == 'true',
        ntfy_server=Settings.get('ntfy_server', 'https://ntfy.sh'),
        ntfy_topic=Settings.get('ntfy_topic', ''),
        ntfy_notify_up=Settings.get('ntfy_notify_up') == 'true'
    )


@app.route('/settings/test-notification', methods=['POST'])
@login_required
def test_notification():
    from notification import send_ntfy_notification
    success = send_ntfy_notification(
        "Test Notification",
        "This is a test notification from your monitoring app.",
        tags=["test_tube"]
    )
    if success:
        flash('Test notification sent successfully', 'success')
    else:
        flash('Failed to send notification. Check your settings.', 'error')
    return redirect(url_for('settings'))


def calculate_uptime(monitor_id, hours=24):
    since = datetime.utcnow() - timedelta(hours=hours)
    results = CheckResult.query.filter(
        CheckResult.monitor_id == monitor_id,
        CheckResult.checked_at >= since
    ).all()

    if not results:
        return 100.0

    successful = sum(1 for r in results if r.success)
    return round((successful / len(results)) * 100, 2)


def emit_status_update(monitor_data):
    socketio.emit('status_update', monitor_data)


with app.app_context():
    db.create_all()


if __name__ == '__main__':
    with app.app_context():
        monitor_service = MonitorService(app, emit_status_update)
        monitor_service.start()

    socketio.run(app, debug=True, host='0.0.0.0', port=5000)
