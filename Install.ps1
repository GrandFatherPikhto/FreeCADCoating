[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$ModPath = '',
    [string]$FreeCADBin = "$env:LOCALAPPDATA\Programs\FreeCAD 26.3\bin"
)

$ErrorActionPreference = 'Stop'
$target = $PSScriptRoot
foreach ($file in 'Init.py', 'InitGui.py', 'coating\feature.py', 'Resources\icons\Coating.svg', 'package.xml') {
    if (-not (Test-Path -LiteralPath (Join-Path $target $file) -PathType Leaf)) {
        throw "В каталоге проекта отсутствует $file"
    }
}
if (-not $ModPath) {
    $ModPath = $null
    $python = Join-Path $FreeCADBin 'python.exe'
    if (Test-Path -LiteralPath $python -PathType Leaf) {
        try {
            $ModPath = (& $python -c "import FreeCAD as App, os; print(os.path.join(App.getUserAppDataDir(), 'Mod'))" 2>$null | Select-Object -Last 1)
        } catch {
            $ModPath = $null
        }
    }
    if (-not $ModPath) {
        $ModPath = Join-Path $env:APPDATA 'FreeCAD\v26-3\Mod'
        Write-Output "FreeCAD не ответил; используется путь по умолчанию: $ModPath"
    }
}
$mod = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ModPath)
$link = Join-Path $mod 'FreeCADCoating'
$existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
if ($existing) {
    if ($existing.LinkType -eq 'Junction' -and $target -in @($existing.Target)) {
        Write-Output "Оливка уже подключена. Ссылка ведёт в $target"
        return
    }
    throw "Путь занят. Ничего не изменено. $link ($($existing.LinkType) $($existing.Target))"
}
if ($PSCmdlet.ShouldProcess($link, "Создать ссылку на $target")) {
    if (-not (Test-Path -LiteralPath $mod -PathType Container)) {
        New-Item -ItemType Directory -Path $mod -Force | Out-Null
    }
    New-Item -ItemType Junction -Path $link -Target $target | Out-Null
    $installed = Get-Item -LiteralPath $link -Force
    if ($installed.LinkType -ne 'Junction' -or $target -notin @($installed.Target)) {
        throw "Не удалось проверить ссылку $link"
    }
    Write-Output "Оливка подключена через $link. Сохрани документы и перезапусти FreeCAD."
}
