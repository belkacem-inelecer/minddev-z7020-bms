param([string] $VitisRoot = 'C:/AMDDesignTools/2026.1/Vitis', [switch] $NtcAxi, [switch] $PackAxi)
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$workspace = Join-Path $root 'vitis_bms_workspace'
$domain = Join-Path $workspace 'minddev_platform/export/minddev_platform/sw/bms_freertos'
$linker = Join-Path $workspace 'heartbeat/src/lscript.ld'
$gcc = Join-Path $VitisRoot 'gnu/aarch32/nt/gcc-arm-none-eabi/bin/arm-none-eabi-gcc.exe'
$outputDirectory = Join-Path $root 'build'
$output = Join-Path $outputDirectory ($(if ($PackAxi) { 'protection_pack.elf' } elseif ($NtcAxi) { 'protection_ntc.elf' } else { 'protection.elf' }))
$defines = @('-DFREERTOS_BSP', '-DSDT')
if ($PackAxi) { $defines += '-DBMS_PACK_AXI' }
if ($NtcAxi -or $PackAxi) { $defines += '-DBMS_NTC_AXI' }

foreach ($inputPath in $gcc, "$domain/Xilinx.spec", "$domain/lib/libfreertos.a", $linker) {
    if (-not (Test-Path -LiteralPath $inputPath)) {
        throw "Missing $inputPath. Complete the heartbeat platform and build first."
    }
}
New-Item -ItemType Directory -Force $outputDirectory | Out-Null
& $gcc @defines -mcpu=cortex-a9 -mfpu=vfpv3 -mfloat-abi=hard `
    "-specs=$domain/Xilinx.spec" "-I$domain/include" -Wall -Wextra -Werror -O0 -g3 `
    (Join-Path $root 'firmware/protection.c') "-L$domain/lib" -T $linker `
    '-Wl,--start-group,-lxilstandalone,-lxiltimer,-lfreertos,-lxil,-lgcc,-lc,--end-group' -o $output
if ($LASTEXITCODE -ne 0) { throw 'Protection firmware build failed.' }
Get-Item -LiteralPath $output
