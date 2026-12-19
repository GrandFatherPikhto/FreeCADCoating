param(
    [switch]$Gui,
    [switch]$Installed,
    [string]$Bin = "$env:LOCALAPPDATA\Programs\FreeCAD 26.3\bin"
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
$oldRoot = $env:COATING_TEST
$ok = $false
try {
    if (-not (Test-Path -LiteralPath "$Bin\python.exe" -PathType Leaf)) {
        throw "Не найден python.exe FreeCAD: $Bin"
    }
    & "$Bin\python.exe" -X utf8 .\tests\run.py
    if ($LASTEXITCODE -ne 0) { throw 'Ошибка тестов ядра' }
    if (Test-Path -LiteralPath '.venv\Scripts\python.exe' -PathType Leaf) {
        & .venv\Scripts\python.exe -m unittest discover -s tests -p 'test_profile.py' -v
        if ($LASTEXITCODE -ne 0) { throw 'Ошибка независимых тестов профиля' }
    }
    $kicadCli = 'C:\Users\grand\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe'
    if (Test-Path -LiteralPath $kicadCli -PathType Leaf) {
        & "$Bin\python.exe" -X utf8 .\tests\kicad_check.py
        if ($LASTEXITCODE -ne 0) { throw 'Ошибка проверки KiCad' }
    } else {
        Write-Output 'kicad-cli не найден: проверка KiCad пропущена'
    }
    if ($Gui) {
        $env:COATING_TEST = (Get-Location).Path
        New-Item -ItemType Directory -Path .check -Force | Out-Null
        $log = '.check\gui.txt'
        Set-Content -LiteralPath $log -Value 'Запуск' -Encoding UTF8
        $root = $env:COATING_TEST
        $options = '-u ".check\user.cfg" -s ".check\system.cfg" -M "{0}" "{0}\tests\gui.FCMacro"' -f $root
        if ($Installed) { $options = $options.Replace(' -M "' + $root + '"', '') }
        $options += ' --log-file "' + $root + '\.check\gui.log"'
        $proc = Start-Process -FilePath "$Bin\freecad.exe" -ArgumentList $options -WindowStyle Hidden -PassThru
        if (-not $proc.WaitForExit(240000)) { throw "Тайм-аут GUI, PID $($proc.Id)" }
        $result = Get-Content -LiteralPath $log -Encoding UTF8
        $result
        if ($proc.ExitCode -ne 0 -or @($result)[-1] -ne 'OK') { throw 'Ошибка GUI-сценария' }
    }
    $ok = $true
} finally {
    if ($ok -and (Test-Path -LiteralPath '.check')) {
        & cmd /c 'rmdir /S /Q .check' 2>$null
    }
    $env:COATING_TEST = $oldRoot
    Pop-Location
}
