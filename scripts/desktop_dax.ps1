# Execute read-only DAX against the local model opened by Desktop.
param([Parameter(Mandatory)][int]$Port,
      [string]$Library=".local/adomd/lib/net6.0")
$ErrorActionPreference="Stop"
foreach ($name in "Runtime.Core","Runtime.Windows","AdomdClient") {
    $file=Join-Path $Library "Microsoft.AnalysisServices.$name.dll"
    [System.Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $file).Path) | Out-Null
}
$conn=[Microsoft.AnalysisServices.AdomdClient.AdomdConnection]::new("Data Source=localhost:$Port")
function Read-SentinelDax([string]$Dax) {
    $command=$conn.CreateCommand()
    $command.CommandText=$Dax
    $reader=$command.ExecuteReader()
    try {
        while ($reader.Read()) {
            $row=[ordered]@{}
            for ($i=0;$i -lt $reader.FieldCount;$i++) {
                $key=$reader.GetName($i) -replace '^.*\[|\]$',''
                $row[$key]=if ($reader.IsDBNull($i)) { $null } elseif ($reader.GetValue($i) -is [datetime]) { $reader.GetDateTime($i).ToString('yyyy-MM-dd') } else { $reader.GetValue($i) }
            }
            [pscustomobject]$row
        }
    } finally { $reader.Close() }
}
try {
    $conn.Open()
    $result=[ordered]@{}
    $result.summary=Read-SentinelDax 'EVALUATE ROW("points",[Observations],"sales",[Net sales],"orders",[Orders],"units",[Units sold],"events",[Findings],"current",[Current findings],"open",[Open findings],"high",[High severity],"aov",[Avg order],"returns",[Return rate],"quality",[Quality])'
    $result.summary | Format-List
    $result.daily=@(Read-SentinelDax 'EVALUATE SUMMARIZECOLUMNS(DimDate[business_day],DimSeries[segment_key],"sales",[Net sales],"orders",[Orders],"units",[Units sold],"aov",[Avg order],"returns",[Return rate],"quality",[Quality])')
    $result.observations=@(Read-SentinelDax 'EVALUATE FactKPI')
    $result.metrics=@(Read-SentinelDax 'EVALUATE DimMetric')
    $result.series=@(Read-SentinelDax 'EVALUATE DimSeries')
    $result.dates=@(Read-SentinelDax 'EVALUATE DimDate')
    $result.events=@(Read-SentinelDax 'EVALUATE FactAnomaly')
    $result.matrix=@(Read-SentinelDax 'EVALUATE SUMMARIZECOLUMNS(FactAnomaly[priority],FactAnomaly[status],"n",[Findings])')
    $result | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8NoBOM .local/dax.json
} finally { $conn.Close() }

