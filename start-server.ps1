<#
.SYNOPSIS
    Starts RapidPassNOW: Redis (in WSL), then the API, Celery worker and Celery beat.

.DESCRIPTION
    Meant to be run unattended, for example by a Task Scheduler task at logon.

    1. Exits if another copy is already running from this folder.
    2. Starts the WSL distro and keeps it running with a hidden "sleep infinity", so
       WSL doesn't shut down when idle. The distro's systemd starts Redis. If Redis
       still isn't answering after a while, "service redis-server start" is tried.
    3. Runs "manager.py --no-watch" with the project's .venv, which restarts any
       process that exits. If Redis never answers, the app starts anyway and serves
       the data it has.

    The app's output goes to logs\server-YYYYMMDD.log and this script's own messages
    to logs\start-server.log. Stop with Ctrl+C, or by ending the task and the
    python.exe processes it started (see README).

.PARAMETER Distro
    WSL distro that runs Redis.
#>
param(
    [string]$Distro = 'Ubuntu'
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("server-{0:yyyyMMdd}.log" -f (Get-Date))
# Separate from $log, which the running app keeps open.
$launcherLog = Join-Path $logDir 'start-server.log'

function Write-Log([string]$Message) {
    $line = "{0:yyyy-MM-dd HH:mm:ss} start-server: {1}" -f (Get-Date), $Message
    Write-Output $line
    Add-Content -Path $launcherLog -Value $line -Encoding utf8
}

function Test-Redis([string]$HostName, [int]$Port) {
    # True if a Redis server at HostName:Port answers PING.
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $connect = $client.BeginConnect($HostName, $Port, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne(1000)) { return $false }
        $client.EndConnect($connect)
        $stream = $client.GetStream()
        $stream.ReadTimeout = 1000
        $request = [Text.Encoding]::ASCII.GetBytes("PING`r`n")
        $stream.Write($request, 0, $request.Length)
        $buffer = New-Object byte[] 64
        $count = $stream.Read($buffer, 0, $buffer.Length)
        return [Text.Encoding]::ASCII.GetString($buffer, 0, $count).StartsWith('+PONG')
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Wait-Redis([string]$HostName, [int]$Port, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Redis $HostName $Port) { return $true }
        Start-Sleep -Seconds 1
    }
    return $false
}

# One copy per project folder, across Windows sessions: the copy started at boot runs
# in a different session from one started after signing in. Windows releases the lock
# when this script ends, however it ends.
$lockPath = Join-Path $logDir 'start-server.lock'
try {
    $lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch [System.IO.IOException] {
    Write-Log "RapidPassNOW is already running from $root. Not starting another copy."
    exit 1
}

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Log "No virtual environment at $python. See README, Installation."
    exit 1
}

# Where the app expects Redis, from REDIS_URL as config.py reads it.
$redisUrl = if ($env:REDIS_URL) { $env:REDIS_URL } else { 'redis://localhost:6379/0' }
$redisUri = [Uri]$redisUrl
$redisPort = if ($redisUri.Port -gt 0) { $redisUri.Port } else { 6379 }
$redisHost = $redisUri.Host

$keepAlive = $null
try {
    Write-Log ("Running as {0} in Windows session {1}." -f
        [Security.Principal.WindowsIdentity]::GetCurrent().Name,
        (Get-Process -Id $PID).SessionId)
    Write-Log "Starting WSL distro $Distro and keeping it running."
    $keepAlive = Start-Process wsl.exe -ArgumentList '-d', $Distro, '-e', 'sleep', 'infinity' `
        -WindowStyle Hidden -PassThru

    if (Wait-Redis $redisHost $redisPort 45) {
        Write-Log "Redis is answering at ${redisHost}:${redisPort}."
    } else {
        Write-Log "Redis isn't answering at ${redisHost}:${redisPort}; trying to start it."
        $ErrorActionPreference = 'Continue'  # its stderr output isn't a failure
        & wsl.exe -d $Distro -u root -e service redis-server start 2>&1 |
            ForEach-Object { Write-Log "$_" }
        $ErrorActionPreference = 'Stop'
        if (Wait-Redis $redisHost $redisPort 15) {
            Write-Log "Redis is answering at ${redisHost}:${redisPort}."
        } else {
            Write-Log "Redis still isn't answering. Starting the app without syncing."
        }
    }

    Write-Log "Starting manager.py --no-watch. Its output goes to $log."
    $env:PYTHONUNBUFFERED = '1'
    # cmd does the redirection so every child process writes to the same log, and
    # PowerShell doesn't turn Celery's stderr output into errors.
    & cmd.exe /d /c "`"$python`" manager.py --no-watch >> `"$log`" 2>&1"
    Write-Log "manager.py exited with code $LASTEXITCODE."
} finally {
    if ($keepAlive -and -not $keepAlive.HasExited) {
        Stop-Process -Id $keepAlive.Id -Force -ErrorAction SilentlyContinue
    }
    $lock.Dispose()
}
