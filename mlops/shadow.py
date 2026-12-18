"""Read-only shadow inference using exported Isolation Forest path lengths."""
import math
import statistics
import struct

from telemetry import STEP


def score(model, features):
    # sklearn converts incoming observations to float32 before comparing splits.
    values = [struct.unpack('f', struct.pack('f', x))[0] for x in features]
    depth = 0
    for nodes in model['trees']:
        node = nodes[0]
        while isinstance(node, list):
            feature, split, left, right = node
            node = nodes[left if values[feature] <= split else right]
        depth += node
    return 2 ** (-depth / model['normalizer'])


def objective(total, errors, target=99):
    result = dict(requests=total, errors=errors, target=target, success=None, remaining=None)
    if total is None or errors is None or not 0 <= errors <= total:
        return dict(result, state='missing')
    if total < 100:
        return dict(result, state='low')
    success = 100 * (1 - errors / total)
    return dict(result, success=success, remaining=100 * (success - target) / (100 - target),
                state='breach' if success < target else 'within')


def analyze(model, rows, end):
    points = []
    consecutive = 0
    for timestamp, cpu, heap in rows:
        if timestamp <= model['cutoff']:
            continue
        if points and timestamp - points[-1]['time'] != STEP:
            consecutive = 0
        value = score(model, [cpu, heap])
        consecutive = consecutive + 1 if value > model['threshold'] else 0
        points.append(dict(time=timestamp, cpu=cpu, heap=heap, score=value,
                           anomaly=consecutive >= 2))
    available = bool(points and 0 <= end - points[-1]['time'] <= STEP)
    recent = points[-12:]
    drift = None
    if available and len(recent) == 12 and recent[-1]['time'] - recent[0]['time'] == 11 * STEP:
        drift = [abs(statistics.median(p[key] for p in recent) - center) / scale
                 for key, center, scale in zip(('cpu', 'heap'), model['median'], model['scale'])]
    return dict(state=('unavailable' if not available else 'anomaly' if consecutive >= 2
                       else 'watch' if consecutive else 'normal'), drift=drift, points=points,
                model={k: v for k, v in model.items() if k not in ('trees', 'normalizer')})
