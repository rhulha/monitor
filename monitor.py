import requests
import socket
import subprocess
import platform
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from models import db, Monitor, CheckResult
from notification import notify_monitor_down, notify_monitor_up


class MonitorService:
    def __init__(self, app, status_callback=None):
        self.app = app
        self.scheduler = BackgroundScheduler()
        self.status_callback = status_callback

    def start(self):
        self.scheduler.add_job(
            self.run_all_checks,
            'interval',
            seconds=10,
            id='main_checker',
            replace_existing=True
        )
        self.scheduler.start()

    def stop(self):
        self.scheduler.shutdown()

    def run_all_checks(self):
        with self.app.app_context():
            monitors = Monitor.query.filter_by(active=True).all()
            for monitor in monitors:
                if self.should_check(monitor):
                    self.check_monitor(monitor)

    def should_check(self, monitor):
        if not monitor.last_check:
            return True
        elapsed = (datetime.utcnow() - monitor.last_check).total_seconds()
        return elapsed >= monitor.interval

    def check_monitor(self, monitor):
        result = None

        if monitor.monitor_type in ('http', 'https'):
            result = self.check_http(monitor)
        elif monitor.monitor_type == 'tcp':
            result = self.check_tcp(monitor)
        elif monitor.monitor_type == 'ping':
            result = self.check_ping(monitor)

        if result:
            self.save_result(monitor, result)

    def check_http(self, monitor):
        try:
            url = monitor.url
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url

            start = datetime.utcnow()
            response = requests.get(
                url,
                timeout=monitor.timeout,
                allow_redirects=True,
                headers={'User-Agent': 'UptimeMonitor/1.0'}
            )
            elapsed = (datetime.utcnow() - start).total_seconds() * 1000

            success = response.status_code == monitor.expected_status
            return {
                'success': success,
                'status_code': response.status_code,
                'response_time': elapsed,
                'error_message': None if success else f'Expected {monitor.expected_status}, got {response.status_code}'
            }
        except requests.exceptions.Timeout:
            return {
                'success': False,
                'status_code': None,
                'response_time': monitor.timeout * 1000,
                'error_message': 'Connection timed out'
            }
        except requests.exceptions.ConnectionError as e:
            return {
                'success': False,
                'status_code': None,
                'response_time': None,
                'error_message': f'Connection error: {str(e)}'
            }
        except Exception as e:
            return {
                'success': False,
                'status_code': None,
                'response_time': None,
                'error_message': str(e)
            }

    def check_tcp(self, monitor):
        try:
            url = monitor.url
            if '://' in url:
                url = url.split('://')[1]
            if ':' in url:
                host, port = url.rsplit(':', 1)
                port = int(port)
            else:
                host = url
                port = 80

            start = datetime.utcnow()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(monitor.timeout)
            result = sock.connect_ex((host, port))
            elapsed = (datetime.utcnow() - start).total_seconds() * 1000
            sock.close()

            success = result == 0
            return {
                'success': success,
                'status_code': None,
                'response_time': elapsed,
                'error_message': None if success else f'TCP connection failed (code: {result})'
            }
        except Exception as e:
            return {
                'success': False,
                'status_code': None,
                'response_time': None,
                'error_message': str(e)
            }

    def check_ping(self, monitor):
        try:
            url = monitor.url
            if '://' in url:
                url = url.split('://')[1]
            host = url.split('/')[0].split(':')[0]

            param = '-n' if platform.system().lower() == 'windows' else '-c'
            start = datetime.utcnow()
            result = subprocess.run(
                ['ping', param, '1', '-w', str(monitor.timeout * 1000), host],
                capture_output=True,
                text=True,
                timeout=monitor.timeout + 5
            )
            elapsed = (datetime.utcnow() - start).total_seconds() * 1000

            success = result.returncode == 0
            return {
                'success': success,
                'status_code': None,
                'response_time': elapsed,
                'error_message': None if success else 'Ping failed'
            }
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'status_code': None,
                'response_time': monitor.timeout * 1000,
                'error_message': 'Ping timed out'
            }
        except Exception as e:
            return {
                'success': False,
                'status_code': None,
                'response_time': None,
                'error_message': str(e)
            }

    def save_result(self, monitor, result):
        check_result = CheckResult(
            monitor_id=monitor.id,
            success=result['success'],
            status_code=result['status_code'],
            response_time=result['response_time'],
            error_message=result['error_message'],
            checked_at=datetime.utcnow()
        )
        db.session.add(check_result)

        previous_status = monitor.status
        new_status = 'up' if result['success'] else 'down'
        monitor.status = new_status
        monitor.last_check = datetime.utcnow()
        monitor.last_response_time = result['response_time']
        db.session.commit()

        if previous_status != new_status:
            if new_status == 'down':
                notify_monitor_down(monitor.name, result['error_message'])
            elif new_status == 'up' and previous_status == 'down':
                notify_monitor_up(monitor.name)

        if self.status_callback:
            self.status_callback({
                'id': monitor.id,
                'name': monitor.name,
                'status': monitor.status,
                'response_time': result['response_time'],
                'last_check': monitor.last_check.isoformat()
            })
