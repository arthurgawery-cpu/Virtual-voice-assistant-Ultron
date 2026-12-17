$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.12 não foi encontrado. Instale Python 3.12 e tente novamente."
}

$Python = Join-Path $RootDir ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar o pip." }

& $Python -m pip install -e ".[dev,audio]"
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar as dependências." }

$Ultron = Join-Path $RootDir ".venv\Scripts\ultron.exe"
& $Ultron init
if ($LASTEXITCODE -ne 0) { throw "Falha ao inicializar os diretórios." }

& $Ultron diagnose
if ($LASTEXITCODE -ne 0) { throw "O diagnóstico encontrou um requisito obrigatório ausente." }

Write-Host "Instalação da Etapa 1 concluída."
