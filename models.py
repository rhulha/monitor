from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Monitor(db.Model):
    __tablename__ = 'monitors'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    url = db.Column(db.String(500), nullable=False)
    monitor_type = db.Column(db.String(20), default='http')  # http, https, tcp, ping
    interval = db.Column(db.Integer, default=60)  # check interval in seconds
    timeout = db.Column(db.Integer, default=10)  # timeout in seconds
    expected_status = db.Column(db.Integer, default=200)
    active = db.Column(db.Boolean, default=True)
    status = db.Column(db.String(20), default='pending')  # up, down, pending
    last_check = db.Column(db.DateTime)
    last_response_time = db.Column(db.Float)  # in milliseconds
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    results = db.relationship('CheckResult', backref='monitor', lazy='dynamic')

    def __repr__(self):
        return f'<Monitor {self.name}>'


class Settings(db.Model):
    __tablename__ = 'settings'

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.String(500))

    @staticmethod
    def get(key, default=None):
        setting = Settings.query.filter_by(key=key).first()
        return setting.value if setting else default

    @staticmethod
    def set(key, value):
        setting = Settings.query.filter_by(key=key).first()
        if setting:
            setting.value = value
        else:
            setting = Settings(key=key, value=value)
            db.session.add(setting)
        db.session.commit()


class CheckResult(db.Model):
    __tablename__ = 'check_results'

    id = db.Column(db.Integer, primary_key=True)
    monitor_id = db.Column(db.Integer, db.ForeignKey('monitors.id'), nullable=False)
    success = db.Column(db.Boolean, default=False)
    status_code = db.Column(db.Integer)
    response_time = db.Column(db.Float)  # in milliseconds
    error_message = db.Column(db.Text)
    checked_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'monitor_id': self.monitor_id,
            'success': self.success,
            'status_code': self.status_code,
            'response_time': self.response_time,
            'error_message': self.error_message,
            'checked_at': self.checked_at.isoformat() if self.checked_at else None
        }

    def __repr__(self):
        return f'<CheckResult {self.monitor_id} @ {self.checked_at}>'
