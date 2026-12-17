$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

if (-not (Test-Path ".venv")) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python 3.12 não foi encontrado." }
}
$Python = Join-Path $RootDir ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip setuptools wheel
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar ferramentas." }
& $Python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar PyTorch CPU." }
& $Python -m pip install -e ".[dev,voice,speaker,desktop,automation]"
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar dependências." }
& $Python -m pip install --no-deps "openwakeword==0.6.0"
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar openWakeWord." }
$Ultron = Join-Path $RootDir ".venv\Scripts\ultron.exe"
& $Ultron init
if ($LASTEXITCODE -ne 0) { throw "Falha ao inicializar dados." }
& $Ultron diagnose
if ($LASTEXITCODE -ne 0) { throw "O diagnóstico encontrou requisitos ausentes." }
Write-Host "Instalação preparada. Siga docs/PRODUCT_SETUP.md para baixar os modelos e cadastrar a voz."
