"""Recompute exported observations from local MLflow artifacts, offline."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from shadow import score
from telemetry import JOBS


def verify(client, services, data):
    digest = hashlib.sha256(data.read_bytes()).hexdigest()
    results = []
    for service in services:
        job = service['job']
        if job not in JOBS or not service['points']:
            raise ValueError('Expected a known service with at least one observation')
        metadata = service['model']
        name = 'resource-shadow-' + job
        version = client.get_model_version(name, str(int(metadata['version'])))
        uri = urlparse(version.source)
        if (version.status != 'READY' or version.run_id != metadata['run']
                or uri.scheme != 'file' or uri.netloc):
            raise ValueError('Local model version mismatch')
        path = Path(url2pathname(uri.path)) / 'forest.json'
        model = json.loads(path.read_bytes())
        if (model['dataset'] != digest or model['run'] != version.run_id or any(
                metadata.get(key) != value for key, value in model.items()
                if key not in ('trees', 'normalizer'))):
            raise ValueError('Training provenance mismatch')
        last = model['cutoff']
        for point in service['points']:
            expected = score(model, [point['cpu'], point['heap']])
            if not (point['time'] > last and abs(expected - point['score']) < 1e-12):
                raise ValueError('Invalid observation ordering or score')
            last = point['time']
        results.append(dict(name=name, run=version.run_id, version=version.version,
                            status=version.status, verifiedScores=len(service['points']), sha256=digest))
    if not results:
        raise ValueError('No evidence provided')
    return results


if __name__ == '__main__':
    from mlflow import MlflowClient
    parser = argparse.ArgumentParser()
    parser.add_argument('evidence', type=Path)
    parser.add_argument('training_data', type=Path)
    parser.add_argument('--database', type=Path, default=Path('output/shadow/runs.db'))
    args = parser.parse_args()
    database = args.database.resolve(strict=True)
    client = MlflowClient(tracking_uri='sqlite:///' + database.as_posix())
    document = json.loads(args.evidence.read_bytes())
    services = [document['service']] if 'service' in document else document['services']
    print(json.dumps(verify(client, services, args.training_data), indent=2))
