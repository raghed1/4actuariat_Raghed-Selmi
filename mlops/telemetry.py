"""Read one aligned Prometheus time range. No interpolation or zero filling."""
import argparse
import json
import math
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen

JOBS = ('backend', 'projects')
FILTER = 'job=~"backend|projects"'
STEP = 15
FEATURES = ('cpuPercent', 'heapMiB')


def query(expr, end, minutes=0):
    params = dict(query=expr)
    if minutes:
        params.update(start=end - 60 * minutes, end=end, step=STEP)
    else:
        params.update(time=end)
    endpoint = 'query_range' if minutes else 'query'
    url = os.getenv('PROMETHEUS_URL', 'http://127.0.0.1:9090')
    with urlopen(f'{url}/api/v1/{endpoint}?{urlencode(params)}', timeout=5) as response:
        payload = json.load(response)
    if payload.get('status') != 'success' or payload.get('warnings'):
        raise ValueError('Incomplete Prometheus response')
    result = {}
    for row in payload['data']['result']:
        job = row['metric']['job']
        if job not in JOBS or job in result:
            raise ValueError('Unexpected series')
        points = row['values'] if minutes else [row['value']]
        result[job] = {int(t): float(v) for t, v in points if math.isfinite(float(v))}
    return result


def collect(minutes=60, end=None):
    end = int(time.time() if end is None else end) // STEP * STEP
    cpu = query('100 * avg by(job)(process_cpu_usage{' + FILTER + '})', end, minutes)
    heap = query('sum by(job)(jvm_memory_used_bytes{' + FILTER + ',area="heap"}) / 1048576', end, minutes)
    healthy = query('min by(job)(up{' + FILTER + '})', end, minutes)
    age = query('time() - min by(job)(timestamp(up{' + FILTER + '}))', end, minutes)
    data = {}
    for job in JOBS:
        data[job] = [[t, cpu[job][t], heap[job][t]] for t, up in sorted(healthy.get(job, {}).items())
                     if up == 1 and 0 <= age.get(job, {}).get(t, 999) < STEP
                     and t in cpu.get(job, {}) and t in heap.get(job, {})]
    return dict(end=end, series=data, features=FEATURES)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--minutes', type=int, default=60)
    print(json.dumps(collect(parser.parse_args().minutes), allow_nan=False))
