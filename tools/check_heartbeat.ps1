param(
    [Parameter(Mandatory)] [string] $Port
)
$serial = [System.IO.Ports.SerialPort]::new($Port, 115200)
$serial.ReadTimeout = 500
try {
    $serial.Open()
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $last = $null
    while ($timer.Elapsed.TotalSeconds -lt 8) {
        try { $line = $serial.ReadLine().Trim() }
        catch [TimeoutException] { continue }
        if ($line -match '^BMS_HEARTBEAT,(\d+)$') {
            $sequence = [long] $Matches[1]
            Write-Output $line
            if ($null -ne $last -and $sequence -eq $last + 1) { return }
            $last = $sequence
        }
    }
    throw "No consecutive heartbeats received from $Port."
} finally {
    $serial.Dispose()
}
