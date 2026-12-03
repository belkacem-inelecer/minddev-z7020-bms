param(
    [Parameter(Mandatory)] [string] $Port,
    [string] $ScenarioPath = 'scenario.csv',
    [string] $ResultsPath = 'results.csv'
)
$ErrorActionPreference = 'Stop'

$rows = @(Import-Csv -LiteralPath $ScenarioPath)
if ($rows.Count -eq 0) { throw 'The scenario contains no samples.' }
$columns = 'sequence','time_ms','cell1_mv','cell2_mv','cell3_mv','current_ma','temperature_centi_c'
$minimum = 0,0,0,0,0,-1000000,-10000
$maximum = 999999999,2147483647,6000,6000,6000,1000000,15000
$lastMs = -1
$lastSequence = -1
foreach ($row in $rows) {
    for ($i = 0; $i -lt $columns.Count; $i++) {
        $field = $columns[$i]
        $value = 0
        if (-not [int]::TryParse($row.$field, [ref] $value) -or
            $value -lt $minimum[$i] -or $value -gt $maximum[$i]) {
            throw "Invalid scenario field: $field = $($row.$field)"
        }
        $row.$field = $value
    }
    if ($row.time_ms -le $lastMs -or $row.sequence -le $lastSequence -or
        ($lastMs -ge 0 -and ($row.time_ms - $lastMs) -ge 1000)) {
        throw 'Times and sequence numbers must increase. Sample gaps must be under 1000 ms.'
    }
    $lastMs = $row.time_ms
    $lastSequence = $row.sequence
}

$serial = [System.IO.Ports.SerialPort]::new($Port, 115200)
$serial.ReadTimeout = 100
$serial.WriteTimeout = 1000
$serial.NewLine = "`n"

function Read-Reply([string] $Pattern, [int] $TimeoutMs) {
    $deadline = [Diagnostics.Stopwatch]::StartNew()
    while ($deadline.ElapsedMilliseconds -lt $TimeoutMs) {
        try { $line = $serial.ReadLine().Trim() }
        catch [TimeoutException] { continue }
        if ($line -match $Pattern) { return $line }
    }
    throw "No matching response from $Port. Expected $Pattern"
}

function Convert-Result([string] $Line) {
    $eventName, $sequence, $faultMask, $closed = $Line.Split(',')
    [pscustomobject]@{
        event = $eventName
        sequence = [int] $sequence
        fault_mask = [int] $faultMask
        discharge_closed = [int] $closed
    }
}

$records = [System.Collections.Generic.List[object]]::new()
try {
    $serial.Open()
    $serial.DiscardInBuffer()
    $serial.WriteLine('RESET')
    $null = Read-Reply '^RESET_OK,0,0$' 2000
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $startMs = $rows[0].time_ms
    foreach ($row in $rows) {
        $delayMs = $row.time_ms - $startMs - $clock.ElapsedMilliseconds
        if ($delayMs -gt 0) { Start-Sleep -Milliseconds $delayMs }
        $serial.WriteLine("SAMPLE,$($row.sequence),$($row.cell1_mv),$($row.cell2_mv),$($row.cell3_mv),$($row.current_ma),$($row.temperature_centi_c)")
        $reply = Read-Reply "^RESULT,$($row.sequence),\d+,[01]$" 800
        $records.Add((Convert-Result $reply))
    }
    $reply = Read-Reply "^TIMEOUT,$lastSequence,\d+,0$" 2200
    $records.Add((Convert-Result $reply))
    $records | Export-Csv -LiteralPath $ResultsPath -NoTypeInformation
} finally {
    $serial.Dispose()
}
