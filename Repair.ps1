[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$ModPath = '',
    [string]$FreeCADBin = "$env:LOCALAPPDATA\Programs\FreeCAD 26.3\bin"
)

$ErrorActionPreference = 'Stop'
$name = 'FreeCADCoating'
$installer = Join-Path $PSScriptRoot 'Install.ps1'
if (-not $ModPath) {
    $python = Join-Path $FreeCADBin 'python.exe'
    $ModPath = $null
    if (Test-Path -LiteralPath $python -PathType Leaf) {
        try {
            $ModPath = (& $python -c "import FreeCAD as App, os; print(os.path.join(App.getUserAppDataDir(), 'Mod'))" 2>$null | Select-Object -Last 1)
        } catch {
            $ModPath = $null
        }
    }
    if (-not $ModPath) { $ModPath = Join-Path $env:APPDATA 'FreeCAD\v26-3\Mod' }
}
$mod = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ModPath)
$link = Join-Path $mod $name
$backup = $null
$entry = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
if ($entry) {
    $same = $entry.LinkType -eq 'Junction' -and $PSScriptRoot -in @($entry.Target)
    if (-not $same) {
        if ($entry.LinkType -ne 'Junction' -and $entry.LinkType -ne 'SymbolicLink') {
            throw "Путь занят обычным каталогом или файлом. Ничего не изменено. $link ($($entry.LinkType))"
        }
        $targetExists = $false
        if ($entry.Target) { $targetExists = Test-Path -LiteralPath @($entry.Target)[0] }
        Write-Output "Ссылка ведёт в $($entry.Target); цель существует: $targetExists"
        if (!$PSCmdlet.ShouldProcess($link, "Перенаправить ссылку на $PSScriptRoot")) { return }
        $backup = "$link.old-$([guid]::NewGuid().ToString('N'))"
        [IO.Directory]::Move($link, $backup)
        Write-Output "Старая ссылка сохранена: $backup"
    } else {
        Write-Output "Ссылка уже ведёт в $PSScriptRoot"
        return
    }
}
try {
    & $installer -ModPath $mod -FreeCADBin $FreeCADBin -WhatIf:$WhatIfPreference
    if ($WhatIfPreference) { return }
    foreach ($file in 'InitGui.py', 'coating\feature.py', 'Resources\icons\Coating.svg') {
        if (!(Test-Path -LiteralPath (Join-Path $link $file) -PathType Leaf)) {
            throw "Не найден файл модуля: $file"
        }
    }
    Write-Output "Проверено: $link -> $PSScriptRoot"
} catch {
    if ($backup -and !(Test-Path -LiteralPath $link)) {
        [IO.Directory]::Move($backup, $link)
    }
    throw
}
