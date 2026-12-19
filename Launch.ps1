param(
    [string]$FreeCAD = "$env:LOCALAPPDATA\Programs\FreeCAD 26.3\bin\freecad.exe",
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $FreeCAD -PathType Leaf)) {
    throw "Не найден freecad.exe: $FreeCAD"
}
& $FreeCAD -M $PSScriptRoot @Rest
