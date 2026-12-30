#Requires -Version 5.1
[CmdletBinding()]
param([switch]$Configure, [switch]$BuildOnly)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root 'services\api'
$admin = Join-Path $root 'apps\admin'
$python = Join-Path $api '.venv\Scripts\python.exe'

# 版本、官方来源与 SHA256 一并更新。仅安装至对应工程的缓存目录。
$uvVersion = '0.14.0'
$uvUrl = "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip"
$uvHash = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'
$nodeVersion = '24.24.0'
$nodeUrl = "https://nodejs.org/dist/v$nodeVersion/node-v$nodeVersion-win-x64.zip"
$nodeHash = '97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc'

# 只使用 .NET 的流式校验，避免混合 PowerShell 环境下依赖模块自动加载。
function Get-LocalDigest([string]$file) {
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($file)
    try {
        return [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '')
    } finally {
        $stream.Dispose()
        $algorithm.Dispose()
    }
}

function Get-PortableTool($cache, $name, $url, $hash, $relativeExe) {
    $folder = Join-Path $cache $name
    $exe = Join-Path $folder $relativeExe
    $ready = Join-Path $folder 'verified.sha256'
    if ((Test-Path -LiteralPath $exe) -and (Test-Path -LiteralPath $ready) -and
        [IO.File]::ReadAllText($ready) -eq $hash) { return $exe }

    Write-Host "正在下载 $name，请保持网络连接… $url"
    $zip = Join-Path $cache "$name.zip"
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path -LiteralPath $curl) {
        & $curl --fail --location --progress-bar --connect-timeout 15 --max-time 180 --retry 1 --output $zip $url
        if ($LASTEXITCODE -ne 0) { throw "$name 下载未完成，错误码 $LASTEXITCODE。请检查上方网址是否能访问。" }
    } else {
        $options = @{}
        if ($env:HTTPS_PROXY) { $options.Proxy = $env:HTTPS_PROXY }
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip -TimeoutSec 180 @options
    }
    Write-Host "正在校验 $name…"
    if ((Get-LocalDigest $zip) -ne $hash) {
        throw "$name 文件校验失败，未执行。请检查下载网络后重试。"
    }
    Write-Host "正在解压 $name，此时不需要网络…"
    Expand-Archive -LiteralPath $zip -DestinationPath $folder -Force
    if (!(Test-Path -LiteralPath $exe)) { throw "$name 解压不完整，请重试。" }
    [IO.File]::WriteAllText($ready, $hash)
    Remove-Item -LiteralPath $zip
    return $exe
}

function Initialize-Api {
    $cache = Join-Path $api '.campus-runtime'
    $lockHash = Get-LocalDigest (Join-Path $api 'requirements.txt')
    $stamp = Join-Path $api '.venv\campus.sha256'
    if ((Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $stamp) -and
        [IO.File]::ReadAllText($stamp) -eq $lockHash) {
        & $python -I -c 'import sys, fastapi, mssql_python, uvicorn; sys.exit(sys.version_info[:2] != (3,15))'
        if ($LASTEXITCODE -eq 0) { return }
    }

    $env:UV_CACHE_DIR = Join-Path $cache 'cache'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $cache 'python'
    $env:UV_PYTHON_INSTALL_BIN = 'false'
    $env:UV_PYTHON_INSTALL_REGISTRY = 'false'
    $env:UV_NO_MODIFY_PATH = '1'
    $env:UV_SYSTEM_CERTS = '1'
    $uv = Get-PortableTool $cache "uv-$uvVersion" $uvUrl $uvHash 'uv.exe'
    Write-Host '正在准备 Python 3.15 和数据库驱动…'
    & $uv venv --python 3.15 --python-preference system --allow-existing .venv
    if ($LASTEXITCODE -ne 0) { throw '创建 Python 环境失败，请检查网络和目录写入权限。' }
    & $uv pip sync --python $python --only-binary ':all:' --require-hashes requirements.txt
    if ($LASTEXITCODE -ne 0) { throw '安装后端依赖失败，请检查网络和上方提示后重试。' }
    & $python -I -c 'import fastapi, mssql_python, uvicorn'
    if ($LASTEXITCODE -ne 0) { throw '后端环境检查失败，请核对 Python 与 SQL Server 驱动。' }
    [IO.File]::WriteAllText($stamp, $lockHash)
}

function Get-FrontendManifest {
    $files = @(Get-ChildItem -LiteralPath $admin -File)
    $bundle = Join-Path $root '成品\学籍管理网页.zip'
    if (Test-Path -LiteralPath $bundle) { $files += Get-Item -LiteralPath $bundle }
    foreach ($dir in 'src','public','dist') {
        if (Test-Path -LiteralPath $dir) { $files += Get-ChildItem -LiteralPath $dir -File -Recurse }
    }
    $lines = foreach ($f in $files | Sort-Object FullName) {
        $f.FullName.Substring($root.Length) + ' ' + (Get-LocalDigest $f.FullName)
    }
    return $lines -join "`n"
}

function Initialize-Frontend {
    $cache = Join-Path $admin '.campus-runtime'
    $stamp = Join-Path $cache 'frontend.manifest'
    if ((Test-Path -LiteralPath 'dist\index.html') -and (Test-Path -LiteralPath $stamp) -and
        [IO.File]::ReadAllText($stamp) -eq (Get-FrontendManifest)) { return }

    [IO.Directory]::CreateDirectory($cache) | Out-Null
    Write-Host '正在检查项目附带的网页…'
    & $python (Join-Path $PSScriptRoot 'web_bundle.py') --restore
    if ($LASTEXITCODE -eq 0) {
        [IO.File]::WriteAllText($stamp, (Get-FrontendManifest))
        Write-Host '网页已就绪，跳过 Node.js 和 npm。'
        return
    }
    if ($LASTEXITCODE -ne 2) { throw '读取网页包失败，请重新获取完整项目。' }
    Write-Host '网页源码已修改或预构建包缺失，准备本地构建。'
    $installed = Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($installed -and ((& $installed.Source --version) -match '^v(24|26)\.')) {
        $node = $installed.Source
        $npm = Join-Path (Split-Path -Parent $node) 'node_modules\npm\bin\npm-cli.js'
    }
    if (!$npm -or !(Test-Path -LiteralPath $npm)) {
        $node = Get-PortableTool $cache "node-$nodeVersion" $nodeUrl $nodeHash "node-v$nodeVersion-win-x64\node.exe"
        $npm = Join-Path (Split-Path -Parent $node) 'node_modules\npm\bin\npm-cli.js'
    }
    $env:PATH = (Split-Path -Parent $node) + ';' + $env:PATH
    $env:npm_config_cache = Join-Path $cache 'npm'
    $deps = Join-Path $cache 'npm.sha256'
    $lockHash = Get-LocalDigest (Join-Path $admin 'package-lock.json')
    if (!(Test-Path -LiteralPath 'node_modules\.bin\vite.cmd') -or !(Test-Path -LiteralPath $deps) -or
        [IO.File]::ReadAllText($deps) -ne $lockHash) {
        Write-Host '正在按锁文件安装前端依赖…'
        & $node $npm ci --include=dev --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw '前端依赖安装失败，请检查网络和上方提示后重试。' }
        [IO.File]::WriteAllText($deps, $lockHash)
    }
    Write-Host '正在构建学籍管理网页…'
    & $node $npm run build
    if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath 'dist\index.html')) { throw '网页构建失败。' }
    [IO.File]::WriteAllText($stamp, (Get-FrontendManifest))
}

try {
    if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw '请使用 Windows x64 的 64 位 PowerShell 启动。' }
    Write-Host '高校学籍管理系统 | 检查运行环境'
    $cache = Join-Path $api '.campus-runtime'
    [IO.Directory]::CreateDirectory($cache) | Out-Null
    try { $handle = [IO.File]::Open((Join-Path $cache 'build.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
    catch [IO.IOException] { throw '另一个启动窗口正在准备运行环境，请等待它完成。' }
    try {
        Set-Location -LiteralPath $api
        Initialize-Api
        Set-Location -LiteralPath $admin
        Initialize-Frontend
    } finally { $handle.Dispose() }
    if ($BuildOnly) { Write-Host '前后端运行环境已就绪。'; exit 0 }

    Set-Location -LiteralPath $api
    $options = @()
    if ($Configure) { $options += '--configure' }
    & $python -m launcher @options
    exit $LASTEXITCODE
} catch {
    Write-Host "启动失败：$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
