param(
    [string]$VagrantDir = "$HOME\Documents\Vagrant\ubuntu",
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$cfg = [IO.Path]::GetTempFileName()
try {
    Push-Location -LiteralPath $VagrantDir
    try {
        $config = vagrant ssh-config default
        if ($LASTEXITCODE -ne 0 -or -not ($config -match '^Host default')) {
            throw 'Demarrer la VM de cours avant le controle.'
        }
        $config | Set-Content -LiteralPath $cfg -Encoding ascii
    } finally { Pop-Location }
    $options = @('-F',$cfg,'-o','ConnectTimeout=12','-o','BatchMode=yes')
    $result = Get-Content -Raw -LiteralPath "$PSScriptRoot\validation-k3s.py" |
        ssh @options default 'python3 -'
    $status = $LASTEXITCODE
    $result | Where-Object {$_ -notmatch '^FRONTEND_IP='} | Write-Output
    $address = $result | Where-Object {$_ -match '^FRONTEND_IP=(\d{1,3}\.){3}\d{1,3}$'}
    if ($status -ne 0 -or -not $address) {
        throw 'Controle incomplet. Verifier la VM, les Pods et les Services avant de presenter.'
    }
    if (-not $CheckOnly) {
        $ip = $address.Substring(12)
        Write-Output 'Garder cette fenetre ouverte. Ctrl+C ferme uniquement les tunnels.'
        Write-Output 'Application K3s  http://127.0.0.1:18081/entreprises'
        Write-Output 'API via Nginx   http://127.0.0.1:18081/api/entreprise/all'
        Write-Output 'Jenkins         http://127.0.0.1:18082/job/devops-gestion-projets-ci/9/'
        ssh @options -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -L "127.0.0.1:18081:${ip}:80" -L '127.0.0.1:18082:127.0.0.1:8080' default
        if ($LASTEXITCODE -ne 0) { throw 'Tunnel indisponible. Verifier les ports locaux 18081 et 18082.' }
    }
} finally { Remove-Item -LiteralPath $cfg -ErrorAction SilentlyContinue }
