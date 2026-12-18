"""A small read-only collector. No Docker socket, Kubernetes token or deployment rights."""
import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from shadow import analyze, objective
from telemetry import collect, query, JOBS, FILTER, STEP


def snapshot(models):
    data = collect(30)
    end = data['end']

    def current(expr):
        return {job: values.get(end) for job, values in query(expr, end).items()}

    counter = 'http_server_requests_seconds_count{' + FILTER + ',uri!~"/actuator.*"'
    total = current('sum by(job)(increase(' + counter + '}[5m]))')
    failed = current('sum by(job)(increase(' + counter + ',status=~"5.."}[5m]))')
    coverage = current('min by(job)(sum_over_time(up{' + FILTER + '}[5m]))')
    latency = current('1000 * histogram_quantile(0.95, sum by(job,le)(rate('
                      'http_server_requests_seconds_bucket{' + FILTER + ',uri!~"/actuator.*"}[5m])))')
    services = []
    for job in JOBS:
        result = analyze(models[job], data['series'][job], end)
        valid = coverage.get(job, 0) >= 18 and result['state'] != 'unavailable'
        slo = objective(total.get(job), failed.get(job, 0)) if valid else objective(None, None)
        services.append(dict(job=job, slo=slo, p95=latency.get(job) if valid else None, **result))
    return dict(observedAt=end, services=services)


def serve(models):
    state = {}

    def refresh():
        while True:
            try:
                state['payload'] = snapshot(models)
            except Exception:
                logging.exception('Prometheus collection failed')
                state.clear()
            time.sleep(max(1, (3 - time.time()) % STEP))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = state.get('payload')
            if self.path != '/snapshot':
                return self.send_error(404)
            if not payload or not 0 <= time.time() - payload['observedAt'] < 60:
                return self.send_error(503)
            body = json.dumps(payload, allow_nan=False).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    threading.Thread(target=refresh, daemon=True).start()
    HTTPServer(('0.0.0.0', 8091), Handler).serve_forever()


if __name__ == '__main__':
    serve(json.loads(Path(os.environ.get('MODEL_FILE', '/model/candidate.json')).read_bytes()))
