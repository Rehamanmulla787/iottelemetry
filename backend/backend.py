import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

RATE_LIMIT = 3
WINDOW_SECONDS = 10
TEMP_THRESHOLD = 100

rate_history = {}
alerts = []


def send_json(handler, data, status=200):
    text = json.dumps(data)
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json')
    handler.send_header('Content-Length', str(len(text)))
    handler.end_headers()
    handler.wfile.write(text.encode('utf-8'))


def clean_old_requests(device_id, now):
    times = rate_history.get(device_id, [])
    rate_history[device_id] = [t for t in times if t > now - WINDOW_SECONDS]


class TelemetryHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/telemetry':
            self.send_error(404, 'Not found')
            return

        length = int(self.headers.get('Content-Length', '0'))
        body = self.rfile.read(length)

        try:
            data = json.loads(body)
        except Exception:
            send_json(self, {'error': 'Invalid JSON'}, status=400)
            return

        device_id = data.get('device_id')
        temperature = data.get('temperature')


        now = time.time()
        clean_old_requests(device_id, now)
        if len(rate_history.get(device_id, [])) >= RATE_LIMIT:
            alerts.append({
                'time': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now)),
                'device_id': device_id,
                'type': 'rate_limit',
                'message': 'Rate limit exceeded',
                'value': None,
            })
            send_json(self, {'error': 'Too many requests'}, status=429)
            return

        rate_history.setdefault(device_id, []).append(now)

        if temperature > TEMP_THRESHOLD:
            alerts.append({
                'time': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now)),
                'device_id': device_id,
                'type': 'temperature_threshold',
                'message': 'Temperature above threshold',
                'value': temperature,
            })
            send_json(self, {'error': 'Temperature too high'}, status=400)
            return

        send_json(self, {'status': 'ok', 'device_id': device_id, 'temperature': temperature})

    def do_GET(self):
        if self.path != '/alerts':
            self.send_error(404, 'Not found')
            return

        threshold_alerts = [a for a in alerts if a.get('type') == 'temperature_threshold']
        send_json(self, {'threshold_violations': threshold_alerts})

    def log_message(self, format, *args):
        return


if __name__ == '__main__':
    server = HTTPServer(('0.0.0.0', 8000), TelemetryHandler)
    print('Server running on http://localhost:8000')
    server.serve_forever()
