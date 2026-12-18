"""Train on telemetry, register a candidate and export a non-executable JSON artifact."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest

from shadow import score
from telemetry import FEATURES, JOBS


def correction(n):
    if n <= 2:
        return float(n - 1)
    return 2 * (math.log(n - 1) + np.euler_gamma - (n - 1) / n)


def export_tree(tree):
    depths = tree.compute_node_depths() - 1
    return [[int(tree.feature[i]), float(tree.threshold[i]), int(left), int(tree.children_right[i])]
            if left >= 0 else float(depths[i] + correction(tree.n_node_samples[i]))
            for i, left in enumerate(tree.children_left)]


def fit(rows):
    if len(rows) < 40 or any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError('Need at least 40 chronological observations per service')
    samples = np.asarray([r[1:] for r in rows], dtype=float)
    if samples.shape != (len(rows), 2) or not np.isfinite(samples).all() or (samples < 0).any():
        raise ValueError('Invalid resource measurements')
    split = len(samples) * 3 // 4
    train, calibration = samples[:split], samples[split:]
    forest = IsolationForest(n_estimators=64, random_state=44, n_jobs=1).fit(train)
    center = np.median(train, axis=0)
    scale = np.maximum(1.4826 * np.median(abs(train - center), axis=0), [0.5, 1.0])
    scores = -forest.score_samples(calibration)
    threshold = float(np.quantile(scores, .95, method='higher'))
    model = dict(threshold=threshold, cutoff=rows[-1][0], start=rows[0][0],
                 train=split, calibration=len(calibration), median=center.tolist(), scale=scale.tolist(),
                 normalizer=len(forest.estimators_) * correction(forest.max_samples_),
                 trees=[export_tree(t.tree_) for t in forest.estimators_])
    np.testing.assert_allclose([score(model, x) for x in samples], -forest.score_samples(samples),
                               rtol=0, atol=1e-12)
    return model


def train(source, output):
    import mlflow
    import mlflow.sklearn
    from mlflow import MlflowClient
    data = json.loads(source.read_bytes())
    if tuple(data['features']) != FEATURES:
        raise ValueError('Feature order mismatch')
    models = {job: fit(data['series'][job]) for job in JOBS}
    output.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri('sqlite:///' + (output / 'runs.db').as_posix())
    experiment = 'gestion-projets-resource-shadow'
    if not mlflow.get_experiment_by_name(experiment):
        mlflow.create_experiment(experiment, artifact_location=(output / 'artifacts').as_uri())
    mlflow.set_experiment(experiment)
    for job, model in models.items():
        with mlflow.start_run(run_name=job) as run:
            model.update(run=run.info.run_id, dataset=hashlib.sha256(source.read_bytes()).hexdigest())
            mlflow.log_params(dict(service=job, features=FEATURES, seed=44, trees=64,
                                   train=model['train'], calibration=model['calibration'],
                                   dataset=model['dataset'], cutoff=model['cutoff']))
            mlflow.log_metric('calibrated_threshold', model['threshold'])
            mlflow.log_artifact(str(source))
            mlflow.log_dict(model, 'shadow/forest.json')
            name = 'resource-shadow-' + job
            client = MlflowClient()
            from mlflow.exceptions import MlflowException
            try:
                client.create_registered_model(name)
            except MlflowException as error:
                if error.error_code != 'RESOURCE_ALREADY_EXISTS':
                    raise
            version = client.create_model_version(name, mlflow.get_artifact_uri('shadow'),
                                                  run.info.run_id, tags={'stage': 'candidate', 'format': 'forest-json'})
            model['version'] = int(version.version)
            print(job, model['version'], model['run'], model['train'], model['calibration'])
    candidate = output / 'candidate.json'
    tmp = candidate.with_suffix('.tmp')
    tmp.write_text(json.dumps(models, allow_nan=False), encoding='utf8')
    tmp.replace(candidate)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    train(args.source.resolve(), args.output.resolve())
