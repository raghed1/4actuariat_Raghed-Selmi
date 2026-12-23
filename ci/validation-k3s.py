"""Read-only validation of the classroom K3s demo; runs in the VM."""
import json
import subprocess
from urllib.request import ProxyHandler, build_opener

APP = 'gestion-projets-demo'
DATA = APP + '-data'


def kubectl(namespace, *args):
    return subprocess.check_output(['sudo', '-n', 'k3s', 'kubectl', '--request-timeout=12s',
                                    '-n', namespace, *args], text=True).strip()


def resource(namespace, *args):
    return json.loads(kubectl(namespace, 'get', *args, '-o', 'json'))


def require(ok, message):
    if not ok:
        raise SystemExit('ECHEC : ' + message)


def check(namespace, component, expected_port):
    name = APP + '-' + component
    service = resource(namespace, 'service', name)['spec']
    selector = ','.join(f'{k}={v}' for k, v in service['selector'].items())
    pods = resource(namespace, 'pods', '-l', selector)['items']
    require(pods, f'Aucun Pod pour {selector}')
    slices = resource(namespace, 'endpointslices', '-l', 'kubernetes.io/service-name=' + name)['items']
    targets = {endpoint['targetRef']['uid'] for block in slices for endpoint in block.get('endpoints', [])
               if endpoint['conditions'].get('ready') and endpoint.get('targetRef', {}).get('uid')}
    require(expected_port in [port['port'] for port in service['ports']], 'Port incorrect sur ' + name)
    for pod in pods:
        podname = pod['metadata']['name']
        require(pod['status']['phase'] == 'Running' and not pod['metadata'].get('deletionTimestamp')
                and any(c['type'] == 'Ready' and c['status'] == 'True' for c in pod['status']['conditions']),
                podname + ' en attente de disponibilite')
        require(pod['metadata']['uid'] in targets, 'Endpoint non pret pour ' + podname)
        print(f"OK  {name}:{expected_port} -> {podname} ({pod['status']['podIP']}) Running, Ready")
    return service['clusterIP']


def main():
    frontend = check(APP, 'frontend', 80)
    check(APP, 'backend', 8080)
    check(DATA, 'mysql', 3306)
    claims = resource(DATA, 'pvc')['items']
    require(any(c['status']['phase'] == 'Bound' and APP + '-mysql' in c['metadata']['name']
                for c in claims), 'Volume MySQL non lie')
    print('OK  Volume MySQL lie')
    http = build_opener(ProxyHandler({}))
    with http.open(f'http://{frontend}/entreprises', timeout=12) as response:
        require(response.status == 200 and response.headers.get_content_type() == 'text/html'
                and b'<app-root' in response.read(), 'Page Angular indisponible')
    with http.open(f'http://{frontend}/api/entreprise/all', timeout=12) as response:
        require(response.status == 200 and response.headers.get_content_type() == 'application/json',
                'Reponse JSON attendue')
        records = json.load(response)
    require(isinstance(records, list), 'Liste attendue')
    command = ('MYSQL_PWD="$MYSQL_PASSWORD" mysql -h 127.0.0.1 -u "$MYSQL_USER" '
               '"$MYSQL_DATABASE" -N -B -e "SELECT id FROM entreprises ORDER BY id"')
    ids = kubectl(DATA, 'exec', APP + '-mysql-0', '--', 'sh', '-ec', command)
    require(sorted(row['id'] for row in records) == [int(i) for i in ids.splitlines()],
            'Les identifiants API et MySQL different. Reessayer hors modification concurrente.')
    print('OK  Angular HTML 200 | API JSON 200 | MySQL :', len(records), 'identifiants concordants')
    for row in records:
        if row.get('nom') == 'Demo K3s - 4Actuariat':
            print('    Ligne de demonstration, id =', row['id'])
    if not records:
        print('ATTENTION : liste vide. Creer une entreprise via Angular et refaire le controle.')
    try:
        job = 'http://127.0.0.1:8080/job/devops-gestion-projets-ci/9'
        with http.open(job + '/api/json?tree=number,result,duration', timeout=6) as response:
            build = json.load(response)
        print(f"Jenkins historique #{build['number']} : {build['result']} ({build['duration']/1000:.1f} s)")
    except (OSError, ValueError, KeyError):
        print('ATTENTION : historique Jenkins indisponible. Verifier le service Jenkins.')
    print('FRONTEND_IP=' + frontend)


if __name__ == '__main__':
    main()
