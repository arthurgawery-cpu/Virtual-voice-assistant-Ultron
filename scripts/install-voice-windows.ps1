$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

if (-not (Test-Path ".venv")) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        throw "Python 3.12 não foi encontrado. Instale Python 3.12 e tente novamente."
    }
}

$Python = Join-Path $RootDir ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar o pip." }

& $Python -m pip install -e ".[dev,voice]"
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar as dependências." }

& $Python -m pip install --no-deps "openwakeword==0.6.0"
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar openWakeWord." }

$Ultron = Join-Path $RootDir ".venv\Scripts\ultron.exe"
& $Ultron init
if ($LASTEXITCODE -ne 0) { throw "Falha ao inicializar os diretórios." }

& $Ultron diagnose
if ($LASTEXITCODE -ne 0) { throw "O diagnóstico encontrou um requisito obrigatório ausente." }

Write-Host "Dependências de voz instaladas. Execute os comandos ultron models para baixar os modelos."
