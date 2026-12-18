# PowerShell 7. Pass the net6.0 directory of Microsoft.AnalysisServices 19.120.4.
param([Parameter(Mandatory)][string]$Library)
$ErrorActionPreference = "Stop"
foreach ($name in "Core","Runtime.Core","Runtime.Windows","Tabular","Tabular.Json") {
    $file = Join-Path $Library "Microsoft.AnalysisServices.$name.dll"
    [System.Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $file).Path) | Out-Null
}
$json = Get-Content -Raw -LiteralPath powerbi/Sentinel.SemanticModel/model.bim
$db = [Microsoft.AnalysisServices.Tabular.JsonSerializer]::DeserializeDatabase($json, $null, [Microsoft.AnalysisServices.CompatibilityMode]::PowerBI)
$measures = ($db.Model.Tables | ForEach-Object { $_.Measures.Count } | Measure-Object -Sum).Sum
if ($db.Model.Tables.Count -ne 5 -or $db.Model.Relationships.Count -ne 6 -or $measures -ne 11) {
    throw "Model structure changed"
}
Write-Output "PASS · TOM PowerBI mode loaded 5 tables, 6 relationships and $measures measures"
