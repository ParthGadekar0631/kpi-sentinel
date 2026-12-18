# Read the Desktop model without writing to it. Use PowerShell 7 and Microsoft.AnalysisServices.
param([Parameter(Mandatory)][ValidateRange(1,65535)][int]$Port,
      [string]$Library=".local/tom/lib/net6.0")
$ErrorActionPreference = "Stop"
foreach ($name in "Core","Runtime.Core","Runtime.Windows","Tabular","Tabular.Json") {
    $file = Join-Path $Library "Microsoft.AnalysisServices.$name.dll"
    [System.Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $file).Path) | Out-Null
}
$expected=(Get-Content -Raw -LiteralPath powerbi/Sentinel.SemanticModel/model.bim | ConvertFrom-Json).model
$server=[Microsoft.AnalysisServices.Tabular.Server]::new()
try {
    $server.Connect("Data Source=localhost:$Port;Connect Timeout=10")
    if ($server.Databases.Count -ne 1) {throw 'Expected a single Desktop database'}
    $model=$server.Databases[0].Model
    if ($model.Tables.Count -ne 5) {throw 'Unexpected model'}
    $ready=0
    foreach ($table in $expected.tables) {
        $target=$model.Tables.Find($table.name)
        if ($null -eq $target -or $target.Partitions.Count -ne 1) {throw "Missing or split table $($table.name)"}
        $p=$target.Partitions[0]
        $source=$p.Source.Expression.Trim()
        if (-not $source.StartsWith('PostgreSQL.Database("127.0.0.1:55437", "sentinel",') -or
            $source -cne $table.partitions[0].source.expression.Trim()) {
            throw "Source mismatch for $($table.name). Verify the Desktop port and M query."
        }
        Write-Output "$($table.name) · PostgreSQL · $($p.State) · $($p.RefreshedTime.ToString('s'))"
        if ($p.State -eq 'Ready' -and $p.RefreshedTime.Year -gt 1900) { $ready++ }
    }
    if ($ready -ne 5) { throw "Only $ready of 5 connected partitions are ready" }
    Write-Output 'PASS · All five PostgreSQL expressions match the project and all partitions are ready.'
} finally {
    if ($server.Connected) { $server.Disconnect() }
}
