from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from models import db, Monitor, CheckResult
from notification import notify_monitor_down, notify_monitor_up
from moonpie import LuaInterpreter
from moonpie.lua_object import LuaBoolean
from lua_helpers import setup_lua_environment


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
        return elapsed >= monitor.interval * 60  # interval is in minutes

    def check_monitor(self, monitor):
        result = self.check_script(monitor)
        if result:
            self.save_result(monitor, result)

    def check_script(self, monitor):
        interpreter = LuaInterpreter()
        timeout = monitor.timeout
        logs = []

        setup_lua_environment(interpreter, timeout, logs, verbose=False)

        start = datetime.utcnow()
        error_message = None
        try:
            result = interpreter.run(monitor.script)
            success = isinstance(result, LuaBoolean) and result.value == True
            if not success:
                error_message = "Script returned false"
        except Exception as e:
            success = False
            error_message = str(e)

        elapsed = (datetime.utcnow() - start).total_seconds() * 1000

        return {
            'success': success,
            'status_code': None,
            'response_time': elapsed,
            'error_message': error_message,
            'logs': "\n".join(logs) if logs else None
        }

    def save_result(self, monitor, result):
        check_result = CheckResult(
            monitor_id=monitor.id,
            success=result['success'],
            status_code=result['status_code'],
            response_time=result['response_time'],
            error_message=result['error_message'],
            logs=result.get('logs'),
            checked_at=datetime.utcnow()
        )
        db.session.add(check_result)

        previous_status = monitor.status
        new_status = 'up' if result['success'] else 'down'
        monitor.status = new_status
        monitor.last_check = datetime.utcnow()
        monitor.last_response_time = result['response_time']
        monitor.last_error = result['error_message']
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
