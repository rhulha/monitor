import requests
from models import Settings


def send_ntfy_notification(title, message, priority="default", tags=None):
    """Send a notification via ntfy.sh"""
    topic = Settings.get('ntfy_topic')
    if not topic:
        return False

    server = Settings.get('ntfy_server', 'https://ntfy.sh')
    url = f"{server.rstrip('/')}/{topic}"

    headers = {
        'Title': title,
        'Priority': priority,
    }

    if tags:
        headers['Tags'] = ','.join(tags)

    try:
        response = requests.post(url, data=message.encode('utf-8'), headers=headers, timeout=10)
        return response.status_code == 200
    except Exception:
        return False


def notify_monitor_down(monitor_name, error_message=None):
    """Send notification when a monitor goes down"""
    if Settings.get('ntfy_enabled') != 'true':
        return False

    title = f"🔴 {monitor_name} is DOWN"
    message = f"{monitor_name} is not responding."
    if error_message:
        message += f"\n\nError: {error_message}"

    return send_ntfy_notification(title, message, priority="high", tags=["rotating_light", "warning"])


def notify_monitor_up(monitor_name):
    """Send notification when a monitor comes back up"""
    if Settings.get('ntfy_enabled') != 'true':
        return False

    if Settings.get('ntfy_notify_up') != 'true':
        return False

    title = f"🟢 {monitor_name} is UP"
    message = f"{monitor_name} is back online."

    return send_ntfy_notification(title, message, priority="default", tags=["white_check_mark"])
