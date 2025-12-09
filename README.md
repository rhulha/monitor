# Uptime Monitor

A self-hosted uptime monitoring application built with Flask and Socket.IO.

## Features

- **HTTP/TCP/Ping monitoring** - Monitor websites, services, and servers
- **Real-time updates** - Live status updates via WebSocket
- **User authentication** - Secure login system
- **Notifications** - Alert notifications when monitors fail

## Quick Start

```bash
pip install -r requirements.txt
python app.py
```

Visit http://localhost:5000/setup to create your admin account.

## Docker

```bash
docker build -t uptime-monitor .
docker run -p 5000:5000 -v monitor-data:/app/instance uptime-monitor
```

## Tech Stack

- Flask + Flask-SocketIO
- SQLAlchemy (SQLite)
- APScheduler
