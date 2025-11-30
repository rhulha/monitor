# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py

# Reset database (delete and restart)
del instance\monitoring.db
python app.py
```

The app runs on http://localhost:5000. First-time setup requires visiting `/setup` to create an admin account.

## Architecture

This is a Flask-based uptime monitoring application (similar to Uptime Kuma).

### Core Components

- **app.py** - Flask application with routes, Flask-Login auth, and Flask-SocketIO for real-time updates
- **models.py** - SQLAlchemy models: `User`, `Monitor`, `CheckResult`
- **monitor.py** - `MonitorService` class that runs background checks via APScheduler

### Data Flow

1. `MonitorService` runs every 10 seconds, checking monitors that have exceeded their interval
2. Each check (HTTP/TCP/Ping) creates a `CheckResult` record
3. Results are pushed to connected clients via Socket.IO `status_update` event
4. Dashboard displays real-time status updates without page refresh

### Monitor Types

- `http` - HTTP GET request, checks status code
- `tcp` - TCP socket connection to host:port
- `ping` - ICMP ping (uses system `ping` command)

### Authentication

All routes except `/login` and `/setup` require authentication via `@login_required`. The `/setup` route is only accessible when no users exist.

### Templates

Jinja2 templates in `templates/` extend `base.html`. Real-time updates handled by Socket.IO client in base template.

### Database

SQLite stored in `instance/monitoring.db`. Tables auto-created on startup.
