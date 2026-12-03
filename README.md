# Sensor-free BMS bench project on the Mind-Dev-Z7020

## System architecture

![System architecture and workflow for the Simulink BMS bench, Windows relay, FreeRTOS tasks, and Zynq FPGA](docs/system-architecture.svg)

The diagram follows each simulated sample from MATLAB Online through the Windows relay and PS UART to FreeRTOS and the FPGA. It also shows the return telemetry path and the Vivado-to-Vitis JTAG deployment flow.


This project uses a Mind-Dev-Z7020 to develop a battery management system (BMS) with simulated cell measurements. The first milestone is a FreeRTOS task that sends a numbered message once per second. An increasing counter confirms that FreeRTOS is scheduling the task and the PC is receiving its output.

**Verified on hardware:** Vivado and Vitis 2026.1 on Windows, a JTAG load into RAM, and consecutive heartbeat messages in Vitis Serial Monitor on COM8 at 115200 baud. The second milestone adds simulated-input protection firmware, MATLAB scripts, and a Windows replay script. Its verification status is recorded below.

## 1. Gather the hardware and software

- Mind Instrument Mind-Dev-Z7020 board.
- USB PD supply for the board.
- Two USB-C **data** cables from the Windows PC. One is for **JTAG** and one is for **PS UART**.
- AMD **Vivado 2026.1** and **Vitis 2026.1** with Zynq-7000 device support and the Windows cable drivers. Vivado defines the board's hardware platform. Vitis compiles and debugs the Cortex-A9 firmware.
- A MathWorks account for [MATLAB Online](https://matlab.mathworks.com/) when you reach the simulation milestone.

The bench setup uses virtual cells, sensors, and switches. The firmware runs directly under FreeRTOS on Cortex-A9 core 0. This design leaves the FPGA fabric idle. See the [board page](https://www.minstru.com/dev-kits-7020/) for photos and connector diagrams, and the [vendor examples](https://github.com/minstru/Mind-Dev-Z7020) for the original board designs.

## 2. Set JTAG boot mode and connect the board

1. Disconnect USB PD and the PC cables so the board is fully off.
2. Find **SW1**, the tiny two-slider boot switch just left of the upper-left corner of the central Zynq module when the Ethernet jacks are along the top. Use the printed switch numbers and ON/OFF markings. Set **SW1-1 OFF** and **SW1-2 ON**. See the close-up and boot-mode table on [page 4 of the board manual](https://www.minstru.com/wp-content/uploads/docs/Dev-Kits-Z7020-Manual/en/Mind-Dev-Z7020%20User%20Manual.pdf#page=4).
3. Connect the power supply to **USB PD** on the left edge.
4. Connect one PC data cable to **JTAG (USBC2)** on the left edge, between RESET and USB PD.
5. Connect the other PC data cable to **PS UART (USBC4)** on the top edge, immediately left of the PS NET Ethernet jack.
6. Turn on the board. Keep both data cables attached during download and serial testing.

## 3. Confirm Vivado can see the FPGA

1. Open **Vivado 2026.1**.
2. On the welcome screen under **Tasks**, click **Open Hardware Manager**.
3. Click **Open target → Auto Connect**. Wait for the local hardware server to start.
4. Confirm that **xc7z020** appears in the hardware tree or Tcl Console. Keep Vivado open. The XSDB scripts use its local server on TCP port 3121.

If Windows lists an FTDI USB device but the Zynq target is absent, check board power and the data cable. If the board's onboard JTAG connection has been reconfigured, check that the four JTAG signal jumpers specified by the board manual are installed. If Vivado sees the device and reports **There are no debug cores**, JTAG detection still passed. Observe the device name to verify the connection.

## 4. Create or open the Vivado hardware project

The project uses the vendor design's DDR and clock settings, UART0 on MIO 14/15, and TTC0 enabled for the FreeRTOS BSP. The vendor XSA we originally tested was rejected by Vitis 2026.1 because it did not expose an enabled timer. This project includes a processor-only design derived from the vendor configuration.

### Start with the project files

1. Open the project folder in File Explorer. The commands below use `C:/fpga_projects/project_2` as an example. Substitute the absolute path to your project folder.
2. If `vivado_bms_workspace/minddev_bms.xpr` already exists, choose **File → Open Project** in Vivado and select it. Inspect the **bms_ps** block design from the **Sources** pane. If `hardware/minddev_bms.xsa` already exists, you can use it in Vitis and skip the export.
3. For a fresh build, click the **Tcl Console** tab at the bottom of Vivado. With no other design project selected, run the following, changing the path to your own copy. Tcl paths on Windows can use forward slashes.

   ```tcl
   source {C:/fpga_projects/project_2/tools/create_hardware.tcl}
   ```

The script creates a Vivado project for **xc7z020clg400-2**, adds **ZYNQ7 Processing System**, applies `hardware/vendor-ps-config.tcl`, enables TTC0, and exposes the **DDR** and **FIXED_IO** interfaces. It validates the block design, generates its output products and HDL wrapper, and writes `hardware/minddev_bms.xsa`.

### Inspect or export the design manually

1. In **Sources → Design Sources**, open **bms_ps**.
2. Double-click **ZYNQ7 Processing System** to inspect its settings. Verify **UART 0**, **MIO 14–15**, and **TTC 0** in the PS configuration. Keep the DDR and clock settings supplied by the board configuration.
3. Click **Validate Design** in the block-design toolbar. In **Sources**, right-click **bms_ps** and select **Generate Output Products**. Wait for generation to finish.
4. Select **File → Export → Export Hardware**. Choose the fixed hardware platform with no bitstream and save it as `hardware/minddev_bms.xsa`. The included Tcl script performs the same export.
5. From a Windows PowerShell opened in the project root, check that the XSA contains `bms_ps.hwh` and `ps7_init.tcl`, then extract the initialization script used by XSDB.

   ```powershell
   tar -tf .\hardware\minddev_bms.xsa
   tar -xf .\hardware\minddev_bms.xsa -C .\hardware ps7_init.tcl
   ```

An XSA containing only `xsa.json` and `xsa.xml` is incomplete for this workflow. In Vivado, select the **minddev_bms** design project, generate the block design's output products, and export again.

## 5. Build the FreeRTOS application in Vitis

You can use the GUI below or the included Vitis Python script. Both use the same source and target settings.

### GUI steps

1. Open **Vitis Unified IDE 2026.1**. On the welcome screen, click **Set Workspace** and select or create `vitis_bms_workspace` inside the project folder.
2. Select **File → New Component → Platform**, or click **New Platform Component** on the welcome screen. Name it **minddev_platform**.
3. Select **Hardware Design** and browse to `hardware/minddev_bms.xsa`.
4. Choose **FreeRTOS** for the operating system and **ps7_cortexa9_0** for the processor. Name the domain **bms_freertos**. This RAM-only exercise uses the generated PS initialization Tcl and can skip generating a separate FSBL component.
5. Build **minddev_platform** from Vitis Explorer or through its **Flow → Build** action. Check the output for a successful platform build. UART0 is the console for this XSA. On the verified build, the BSP used standard output base address `0xE0000000`.
6. Select **File → New Component → Application** or **New Application Component** on the welcome screen. Name it **heartbeat**, select **minddev_platform** and **bms_freertos**, and use the empty application template if prompted.
7. In File Explorer, copy `firmware/heartbeat.c` into `vitis_bms_workspace/heartbeat/src/`. Keep Vitis's generated linker script. If you started from a template with a sample `main()`, remove that sample source from the application so there is one entry point.
8. Select **heartbeat** and click **Build** in the Flow panel. Confirm `vitis_bms_workspace/heartbeat/build/heartbeat.elf` exists. The build log should show a successful link.

### Script alternative

From Windows PowerShell in the project root, run the command below with your Vitis installation path. Start with an empty Vitis workspace for the full scripted flow. This script creates the application component, so use the GUI Build action for an existing application.

```powershell
$vitisBin = 'C:/AMDDesignTools/2026.1/Vitis/bin'
& "$vitisBin/vitis.bat" -s (Resolve-Path .\tools\build_heartbeat.py).Path
```

AMD documents the XSA import and OS selection in [Creating a Platform Component from XSA](https://docs.amd.com/r/en-US/ug1400-vitis-embedded/Creating-a-Platform-Component-from-XSA).

## 6. Open the serial monitor and load the ELF into RAM

1. In Windows, open **Device Manager → Ports (COM & LPT)**. Locate **USB-SERIAL CH340** and note its COM number. The verified board appeared as **COM8**.
2. In Vitis, click **Vitis → Serial Monitor**. Choose the board's COM port and **115200** baud. The terminal opens in the bottom panel. Use **8 data bits, no parity, 1 stop bit, and no flow control** if your serial tool asks.
3. Keep the Vitis Serial Monitor open and make sure Vivado Hardware Manager is connected. From PowerShell in the project root, run:

   ```powershell
   $vitisBin = 'C:/AMDDesignTools/2026.1/Vitis/bin'
   & "$vitisBin/xsdb.bat" (Resolve-Path .\tools\probe_jtag.tcl).Path
   & "$vitisBin/xsdb.bat" (Resolve-Path .\tools\load_heartbeat.tcl).Path
   ```

   The probe should list **xc7z020** and **ARM Cortex-A9 MPCore #0**. The load script selects core 0, initializes the processing system using the XSA's Tcl script, downloads the ELF into DDR, and starts it. Reload after a power cycle because this milestone runs from RAM.

4. Look for consecutive lines in the Vitis monitor. The numbers can start at any value if the monitor opened after the program started.

   ```text
   BMS_HEARTBEAT,0
   BMS_HEARTBEAT,1
   BMS_HEARTBEAT,2
   ```

The task calls `vTaskDelayUntil()` to keep a one-second schedule. We observed consecutive messages from 0 through 10 on the board. For a separate PowerShell check, close the Vitis Serial Monitor first and run `.\tools\check_heartbeat.ps1 -Port COM8`, substituting your port number. The script passes when it reads two consecutive counters. See [AMD's Serial Monitor instructions](https://docs.amd.com/r/en-US/ug1400-vitis-embedded/Serial-Monitor).

## 7. Troubleshoot common setup failures

| Symptom | Check |
| --- | --- |
| No hardware targets | Confirm power, JTAG cable and jumpers, then click **Open target → Auto Connect**. A Windows USB device entry proves the adapter enumerated. Look for **xc7z020** to confirm the scan reached the Zynq. |
| No CH340 COM port | Check the **PS UART** connector and USB data cable. Look under Device Manager's **Ports (COM & LPT)** for the board's port. |
| COM port access denied | Close other serial terminals or scripts using the same port. A sandboxed shell may also deny device access. The verified setup used Vitis Serial Monitor. |
| FreeRTOS platform creation reports a missing timer | Use `hardware/minddev_bms.xsa` with **TTC0** enabled. Regenerate output products before exporting and import the resulting XSA into Vitis. |
| XSDB reports a DDR timeout at `0x100000` | Verify **JTAG boot** on SW1, power-cycle, and make sure `hardware/ps7_init.tcl` came from the same XSA used for Vitis. Retry the load. |
| Terminal opens but shows no heartbeat | Confirm **115200** baud and that the script finished without an XSDB error. Keep both data cables attached. During this project's one-cable test, moving the cable returned the processor to boot ROM and stopped the RAM-loaded program. |
| Windows reports **Illegal System DLL Relocation** or a tool cannot execute | During this build, the default `arm-none-eabi-ar`, `arm-none-eabi-ranlib`, and `arm-none-eabi-size` binaries failed to launch. The matching `arm-xilinx-eabi` tools in the same installed Cortex-A9 toolchain worked. See the workaround below if you reproduce the same error. |

### Windows workaround used in the verified build

The Cortex-A9 tools used as replacements were under this Vitis install subfolder:

```text
gnu/aarch32/nt/gcc-arm-none-eabi/x86_64-oesdk-mingw32/usr/bin/arm-xilinx-eabi/
```

In the generated BSP build folder `vitis_bms_workspace/minddev_platform/ps7_cortexa9_0/bms_freertos/bsp/libsrc/build_configs/gen_bsp/`, point the archive commands in `CMakeFiles/rules.ninja` and `build.ninja` to the full paths of `arm-xilinx-eabi-ar.exe` and `arm-xilinx-eabi-ranlib.exe` as applicable. Rebuild that directory with the bundled CMake using `cmake --build <directory>`, then build the Vitis platform to export its XPFM. If the application links but its size-report step fails, update the `arm-none-eabi-size` command in the generated Ninja files under `vitis_bms_workspace/heartbeat/build/` to use the full path of `arm-xilinx-eabi-size.exe` and rebuild that directory. These are generated-file workarounds. Vitis or CMake regeneration may replace the edits.

## 8. Build the simulated-input protection example

**Status:** The Cortex-A9 firmware built with warnings treated as errors and ran on the board. JTAG-driven PS UART internal loopback verified reset, healthy input, the low-cell trip, the latch after recovery, and the stale-input timeout. The Windows script also rejected a CSV with a duplicate sample number. A bidirectional manual test also passed over the Windows COM port in Vitis. The automated browser replay passed on hardware. MATLAB Online separately checked the recorded manual results. MATLAB Online also validated the full browser result CSV.

1. Keep USB PD, JTAG, and PS UART connected as in step 2. Open the existing Vitis workspace and make sure the **minddev_platform** build has exported its XPFM.
2. In PowerShell at the project root, build the protection ELF against the exported Vitis platform. This uses the same Cortex-A9 compiler and linker settings as the heartbeat. The heartbeat component stays available for troubleshooting.

   ```powershell
   $vitisBin = 'C:/AMDDesignTools/2026.1/Vitis/bin'
   .\tools\build_protection.ps1
   ```

   For the GUI equivalent, click **File → New Component → Application**, name it **protection**, select **minddev_platform → bms_freertos**, and choose the empty application template. Copy `firmware/protection.c` into `vitis_bms_workspace/protection/src/`. Click **Build** in the Flow panel and look for `protection/build/protection.elf` in the Vitis workspace. The PowerShell build instead writes `build/protection.elf` at the project root.

3. In Vivado, click **Open target → Auto Connect** if the hardware server is disconnected. From PowerShell, download the protection example into RAM.

   ```powershell
   & "$vitisBin/xsdb.bat" (Resolve-Path .\tools\load_protection.tcl).Path
   ```

   If you used the GUI build, pass its ELF as the last argument to the load script, for example `& "$vitisBin/xsdb.bat" .\tools\load_protection.tcl .\vitis_bms_workspace\protection\build\protection.elf`.

4. You can inspect the startup banner with **Vitis → Serial Monitor → COM8 → 115200**. Open the monitor before loading if you want to see `BMS_READY,1`. Close the COM tab before the replay script opens the same port.

The example has a **UART receive task** to parse incoming lines and a higher-priority **protection task** to evaluate samples and return decisions. It checks each cell against a simulated **3000 mV** trip threshold. A low reading latches bit 0 of the fault mask. One second without an accepted sample latches bit 1 and opens the virtual discharge switch. A healthy sample does not clear a latched fault. The explicit demo command `RESET` clears the latch, pauses the timeout, and leaves the virtual switch open until a fresh healthy sample arrives. Current and temperature are parsed as scenario inputs. Protection checks for those fields are planned.

| Example serial line | Meaning |
| --- | --- |
| `RESET` | Start a fresh test run. |
| `RESET_OK,0,0` | Reset acknowledged, fault mask zero, switch open. |
| `SAMPLE,0,3800,3780,3770,500,2500` | Sample 0 with three cell voltages in mV, current in mA, and temperature in hundredths of a degree Celsius. |
| `RESULT,0,0,1` | Sample 0, no fault, virtual discharge switch closed. |
| `RESULT,4,1,0` | Sample 4 tripped low-cell protection, virtual discharge switch open. |
| `TIMEOUT,7,3,0` | Input stopped after sample 7. Low-cell and stale-data bits are both set and the switch is open. |

### Verified on-board check

With the protection ELF running, XSDB temporarily put the Zynq PS UART into internal loopback. Sample lines went through the same UART receive and protection tasks used by external replay. Breakpoints recorded the result arguments before serial transmission. The debugger restored normal UART mode and resumed the CPU after the check.

| Test input | Observed response |
| --- | --- |
| Reset | Reached the reset acknowledgment. |
| Sample 0, all cells above 3000 mV | Fault mask 0, virtual discharge switch closed. |
| Sample 1, cell 2 at 2950 mV | Fault mask 1, virtual discharge switch open. |
| Sample 2, cell 2 back to 3780 mV | Fault mask 1, virtual discharge switch still open. |
| Input stopped after sample 2 | Stale-input event for sample 2, fault mask 3. |

The internal loopback covers the board firmware. The Windows USB-UART link and MATLAB Online workflow are exercised by the external replay in step 9.

### Verified external serial check on COM9

With both USB data cables attached, Windows assigned the CH340 adapter **COM9**. The port number can change when you use a different USB socket. I opened **Vitis → Serial Monitor → COM9 → 115200** and loaded the ELF over JTAG. Vitis received `BMS_READY,1`.

1. Click inside the serial terminal and paste the healthy line below with a trailing newline. The board returned `RESULT,0,0,1`. When input stopped it returned `TIMEOUT,0,2,0`.

   ```text
   SAMPLE,0,3800,3780,3770,500,2500
   ```

2. Paste the next three lines together, with a trailing newline. The board returned `RESET_OK,0,0`, then `RESULT,1,1,0` and `RESULT,2,1,0`. When input stopped, it returned `TIMEOUT,2,3,0`.

   ```text
   RESET
   SAMPLE,1,3000,2950,3000,0,0
   SAMPLE,2,3000,3000,3000,0,0
   ```

The observed second test is transcribed in `examples/com9-manual-results.csv`. The matching inputs are in `examples/com9-manual-scenario.csv`. The scenario time axis uses illustrative spacing because Vitis sent the batch as a paste, without a timing capture. You can upload these two files and call `check_protection_results("com9-manual-scenario.csv", "com9-manual-results.csv")` to inspect the captured outcomes.

The sandboxed PowerShell session received an access-denied error when opening COM9. Run the automated replay from your regular Windows PowerShell with Vitis Serial Monitor closed.

## 9. Generate, replay, and check the scenario

1. Open [MATLAB Online](https://matlab.mathworks.com/) and sign in. In the **Files** panel, right-click and choose **Upload Files or Upload Folders**. Upload `matlab/write_protection_scenario.m` and `matlab/check_protection_results.m`.
2. Open the folder containing both scripts in MATLAB Online. In the **Command Window**, run:

   ```matlab
   write_protection_scenario
   ```

   MATLAB writes eight samples, 250 ms apart, to `scenario.csv`. Cell 2 drops to 2950 mV at sample 4, then returns to normal so the replay can check that the fault stays latched.

3. In the **Files** panel, right-click **scenario.csv → Download**. Save it in the Windows project root. Close the Vitis serial monitor tab and run the Windows replay:

   ```powershell
   .\tools\replay_protection.ps1 -Port COM8 -ScenarioPath .\scenario.csv -ResultsPath .\results.csv
   ```

   Use the board's actual port number. The script starts with `RESET`, paces the samples using the CSV timestamps, and saves the board's responses, including the final stale-input event. MATLAB Online has hardware-access limitations, so Windows handles the local serial connection. [MATLAB Online limitations](https://www.mathworks.com/products/matlab-online/limitations.html)

4. In MATLAB Online, use **Upload Files or Upload Folders** again to upload `results.csv` beside `scenario.csv`. Run this in the **Command Window**:

   ```matlab
   check_protection_results
   ```

   The checker plots the three cell voltages and the virtual switch position. It checks the healthy response, the low-voltage transition, the latched fault after the voltage recovers, and the stale-input timeout. [MATLAB Online file uploads and downloads](https://www.mathworks.com/help/matlab/matlab_env/access-files-in-matlab-online.html)

### Verified MATLAB Online check

MATLAB Online R2026b Update 2 ran a computation smoke test. The Command Window also checked the captured manual COM9 values and printed `BMS PASS: recorded COM9 trip, latch, and timeout`. The check confirmed that the virtual discharge switch opened at 2950 mV, stayed open when cell 2 recovered, and that the final fault mask reported stale input. The inputs and board responses came from the earlier Vitis serial test. The timed browser replay subsequently passed. The full replay CSV also passed the MATLAB Online Command Window check.

The downloaded browser capture is archived in `examples/browser-replay-results.csv`. MATLAB Online imported a temporary copy of the supplied CSV contents with `readtable` and verified all eight ordered sample responses against the built-in three-cell scenario, plus the final timeout. The Command Window printed `BMS CSV PASS: all eight samples and final timeout`.

### Replay directly in Chrome or Edge

If your PowerShell session reports **Access is denied** on the COM port, use the local browser runner in `tools/serial_replay.html`.

1. Close the COM tab in Vitis Serial Monitor. Keep the board powered, with the protection firmware running.
2. In File Explorer, right-click **serial_replay.html → Open with → Google Chrome** or **Microsoft Edge**.
3. Use the built-in eight-sample scenario, or choose a compatible MATLAB scenario CSV using **Optional MATLAB scenario CSV**.
4. Click **Connect and run**, select **USB-SERIAL CH340** in the browser's serial-port chooser, and click **Connect**. Use the current COM number from Device Manager.
5. At **Replay complete**, click **Download results.csv**. In MATLAB Online, compare it against the scenario used for the run. The built-in scenario matches `write_protection_scenario`.

The page communicates locally with the board and saves the results through your browser. It does not send files to a server. The browser runner passed a simulated-port test for reset, eight timed samples, a low-voltage trip, a latched fault, and timeout. The physical COM link passed separately in Vitis. The browser replay also passed with the physical board. The log showed the reset acknowledgment, all eight sample responses, and the final timeout. Samples 0 through 3 reported mask 0 and a closed virtual discharge switch. Sample 4 tripped at 2950 mV, and samples 4 through 7 reported mask 1 and an open switch. The final response was TIMEOUT,7,3,0. The downloaded CSV passed the full MATLAB Online check.

### Later BMS tasks

The staged plan adds a separate pack-control task, state-of-charge estimation, virtual balancing, health supervision, and telemetry and event logging. Further protection tests will cover overvoltage, overtemperature, overcurrent, malformed frames, and restart. This bench uses synthetic measurements and demonstration thresholds.
## Restart checkpoint

The FreeRTOS heartbeat and the external serial protection test passed. The captured manual COM9 results are stored in `examples/com9-manual-results.csv`. The browser replay passed a simulated-port test. The browser replay on the physical board passed. MATLAB Online validated the results from that run.

1. After restarting Windows, keep the board on USB PD and reconnect the two PC data cables to **JTAG** and **PS UART**. Leave SW1 in JTAG boot mode.
2. In Device Manager, check the **USB-SERIAL CH340** COM number. It was **COM10** most recently and may change again.
3. Open **Vivado → Open Hardware Manager → Open target → Auto Connect**. Follow step 8 to reload the saved `build/protection.elf` into RAM. Rebuild only if the source changes or the ELF is missing.
4. Leave Vitis Serial Monitor closed. Open `tools/serial_replay.html` in desktop Chrome or Edge, click **Connect and run**, and choose the current CH340 port. Save the resulting CSV and continue with the MATLAB check in step 9.

After the restart, moving PS UART to another PC USB socket changed the adapter from COM10 to **COM9**. Vivado Hardware Manager Auto Connect restored the JTAG target. XSDB reloaded the saved protection ELF, and the FreeRTOS tick advanced on the Cortex-A9. The subsequent automated browser replay passed.

Before the restart, Vitis became unresponsive with an old COM9 monitor tab open. The browser replay uses the board's current port and can run with the Vitis IDE closed.

## Repository reference

| Path | Purpose |
| --- | --- |
| `firmware/heartbeat.c` | Source for the first FreeRTOS task. |
| `hardware/vendor-ps-config.tcl` | Board-specific PS configuration used by the Vivado script. |
| `hardware/vendor-source.txt` | Pinned source for the original Mind Instrument hardware export. |
| `hardware/minddev_bms.xsa` | Generated hardware handoff for Vitis. |
| `tools/create_hardware.tcl` | Vivado project and export script. |
| `tools/build_heartbeat.py` | Vitis platform and heartbeat build script. |
| `tools/probe_jtag.tcl` and `tools/load_heartbeat.tcl` | XSDB target detection and RAM launch. |
| `tools/check_heartbeat.ps1` | Windows serial heartbeat check. |
| `firmware/protection.c` | UART receive and protection tasks for the sensor-free test. |
| `tools/build_protection.ps1` and `tools/load_protection.tcl` | Build and load the protection example. |
| `tools/replay_protection.ps1` | Replay a scenario on Windows and capture the board results. |
| `matlab/` | MATLAB Online scenario generator and result checker. |

For GitHub, review generated tool folders, retry logs and crash dumps before committing. The source and build scripts are the useful starting point for beginners. Preserve the vendor attribution and review redistribution terms before adding vendor-provided files. The hardware handoff and Vitis workspace can be regenerated from the project sources.

## FPGA NTC protection simulation

The stand-alone RTL for the FPGA fabric is in `hardware/ntc/ntc_protection.v`. The input is a digital voltage in microvolts (1.65 V is 1650000). The output is a rounded 12-bit simulated ADC count. Count 1241 or below trips overtemperature, except that counts 0 and 4095 report a sensor fault. Invalid samples, sensor faults, and hot readings all disable discharge.

1. In Vivado, use **File > Open Project** to open `vivado_bms_workspace/minddev_bms.xpr`.
2. In the **Tcl Console**, paste:
   
   ```tcl
   source {C:/path/to/minddev-z7020-bms/hardware/ntc/add_to_vivado.tcl}
   ```
   
   The equivalent manual steps are **Add Sources > Add or Create Design Sources** for `ntc_protection.v`, and **Add Sources > Add or Create Simulation Sources** for `ntc_protection_tb.sv`. Right-click the testbench under **Simulation Sources** and choose **Set as Top**.
3. Click **Run Simulation > Run Behavioral Simulation**. Click **Run All** if needed. A passing run prints `NTC PASS: nine cases`.
4. Simulink stays as wired. The branch after the PS-Simulink Converter feeds Scope2 and the MATLAB Function voltage input. The Display reads the function's tempC output. ARM-to-AXI and UART integration follow behavioral simulation.

Status: Vivado 2026.1 parsed both files. The automated XSim run stopped while compiling generated C, so a completed simulation is pending.

## MATLAB Online HTTPS relay smoke test

Verified on 2026-12-02: MATLAB Online posted sample 1 (4154 mV, 415 mA, 1650000 uV). Windows Python fetched it through a temporary Cloudflare HTTPS tunnel, posted an acknowledgment, and MATLAB Online confirmed its ID and printed `BMS RELAY PASS: Python acknowledged sample 1`. This step tests the network round trip. UART and FPGA integration follow separately.

1. In PowerShell at the project root, generate a temporary token with `$env:BMS_RELAY_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')`. Run `python .\tools\bms_relay.py serve --port 8080` using Python 3.9 or later.
2. In another terminal run `cloudflared tunnel --url http://127.0.0.1:8080 --protocol http2`. Copy the temporary HTTPS address.
3. Upload `matlab/bms_relay_test.m` to MATLAB Online once. In the Command Window, call `bms_relay_test("https://YOUR-TUNNEL.trycloudflare.com", "YOUR-TEMP-TOKEN")`.
4. Within 45 seconds, use another PowerShell at the project root with the same `BMS_RELAY_TOKEN` and run `python .\tools\bms_relay.py acknowledge --url https://YOUR-TUNNEL.trycloudflare.com`. MATLAB prints PASS upon receiving the matching ID.
5. Stop the tunnel and relay with Ctrl+C. The tunnel address and token are temporary.

## Python-to-board UART check

Close Vitis Serial Monitor and disconnect the browser replay page from the COM port. Load the protection ELF if the board has been restarted. From your regular VS Code terminal at the project root, run:

```powershell
python -m pip install pyserial
python .\tools\check_bms_uart.py COM9
```

Replace COM9 with the CH340 port reported by Device Manager. Expect `RESET_OK,0,0`, `RESULT,0,0,1`, and `BMS UART PASS`. The Python script checks the existing UART protocol. The new NTC packet and AXI path are separate work.

Verified on 2026-12-02 from the VS Code PowerShell terminal with Python 3.12 and pySerial 3.5. The board replied with RESET_OK,0,0 and RESULT,0,0,1 on COM9, and the script printed BMS UART PASS. If the python shortcut opens the Microsoft Store, use the installed executable directly:

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
& $py -m pip install pyserial
& $py .\tools\check_bms_uart.py COM9
```

### One sample through the relay and physical board

Start a fresh relay and HTTPS tunnel using the preceding setup. Close any serial monitor or browser replay that holds the board port. In the regular VS Code PowerShell terminal, set BMS_RELAY_TOKEN to the relay token and start the one-sample bridge before posting from MATLAB:

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
& $py .\tools\bms_uart_bridge.py COM9 --url https://YOUR-TUNNEL.trycloudflare.com
```

Upload the updated bms_relay_test.m script in MATLAB Online and call bms_relay_test("https://YOUR-TUNNEL.trycloudflare.com", "YOUR-TEMP-TOKEN", true). MATLAB requires the matching board acknowledgment and prints BMS BOARD RELAY PASS. The compatibility test uses the incoming voltage for cell 1, fixed healthy voltages for cells 2 and 3, and a fixed temperature. The raw NTC voltage stays in the relay payload until the AXI path is implemented.

The bridge passed a test with a simulated serial port. The automated Windows session received Access is denied on COM9. The physical-board test passed from the regular VS Code terminal on COM9. MATLAB Online sent sample 1945173373 and verified the matching board reply RESULT,0,0,1.

### Stream from the Zero-Order Hold

The model sender is BmsLiveRelay.m. Use a fresh relay and its temporary token for each run. Start the bridge with COM9 and --stream. In MATLAB Online, put BmsLiveRelay.m and add_bms_live_relay.m on the MATLAB path, select the existing Zero-Order Hold, then run add_bms_live_relay. This adds a branch and displays for the returned fault mask and discharge enable. Set BMS_RELAY_URL and BMS_RELAY_TOKEN with setenv in MATLAB Online before running. Use Normal simulation mode.

The MATLAB block waits for each matching acknowledgment before sending the next sample. The hold period is simulation time. If the wall-clock gap exceeds the firmware timeout, the fault can latch. Raw NTC voltage reaches the relay. The current UART firmware uses the legacy fixture described above.

The single-sample bridge regression passed with a simulated UART. The automated process still received Access is denied on COM9. The Simulink Online wiring was verified and saved in Battery_simulation. The single-sample physical HTTPS-to-UART round trip passed. Live Simulink streaming reached the physical board. The shared terminal log showed consecutive complete replies for sequences 31 through 48 with fault mask 2 and discharge disabled. Mask 2 is a latched stale-input timeout. The trace does not establish when the gap occurred. A fresh run with Stop Time set to 0.3 s passed after restarting the relay to clear the retained sample and restarting the bridge in streaming mode. The physical board returned RESULT,0,0,1 through RESULT,3,0,1. All four replies reported no fault and virtual discharge enabled. Longer-run timing and NTC over the ARM-to-AXI path still need verification.

#### What the Simulink blocks do

- **Zero-Order Hold** takes a snapshot of battery voltage, load current, and raw NTC voltage. It holds those values until the next sample. A sample time of 0.1 s means one snapshot every 0.1 seconds of simulation time.
- **BMS Live Relay** is a MATLAB System block that uses the BmsLiveRelay System object in Interpreted execution mode. It takes a branch from the Zero-Order Hold output and sends each snapshot over HTTPS. Python on Windows forwards the sample over USB serial and posts the board reply for Simulink to read. The other branch still feeds To Workspace for logging.
- **Board fault mask** displays the reported faults. A value of 0 means no faults are reported.
- **Board discharge enable** displays the board's virtual discharge decision. A value of 1 allows discharge and 0 disables it.
The bridge labels each board reply in the terminal. For example, RESULT,12,2,0 means board sequence 12, fault mask 2 (sample timeout), and virtual discharge 0 (disabled). The Simulink sample ID identifies the matching HTTPS request.

## NTC over AXI and expanded virtual BMS

This is the sensor-free NTC build. The original UART test still uses the legacy command format. Build the expanded firmware from PowerShell with tools/build_protection.ps1 -NtcAxi. This produces build/protection_ntc.elf using the existing FreeRTOS libraries and the explicit AXI register address.

In Vivado, source tools/create_ntc_hardware.tcl using its absolute path. It creates a separate vivado_ntc_workspace, connects PS GP0 to dual-channel AXI GPIO at 0x41200000, and builds a bitstream and hardware export. Register +0x00 takes valid in bit 22 and NTC microvolts in bits 21:0. Register +0x08 returns ADC count in bits 11:0, hot in bit 12, sensor fault in bit 13, and the FPGA discharge decision in bit 14. Use the generated bitstream and matching ps7_init.tcl from this hardware export with tools/load_ntc_protection.tcl. Open the Vivado hardware server first. Load the matching bitstream before running the NTC ELF.

Start the relay and bridge as before. Add --ntc-axi to the bridge command. Add --stream for live mode. The bridge sends BMS_SAMPLE with the sequence, three cell voltages, current, and raw NTC microvolts. The original Simulink displays read the fault and discharge decision from the returned board acknowledgment. The reply also carries the FPGA ADC count, pack state, state of charge in permille, and balancing mask. The current Simulink model supplies cell 1, while cells 2 and 3 remain fixed bench inputs.

Pack modes are 0 OFF, 1 SELF_TEST after reset, 2 RUN, and 3 FAULT. Fault bits are 1 undervoltage, 2 stale input, 4 overvoltage, 8 overcurrent, 16 overtemperature, and 32 sensor fault. The virtual test limits are 3000 to 4200 mV per cell, up to 5000 mA discharge and 3000 mA charge. The estimator integrates sample current with a 2 Ah model initialized at 50 percent. Virtual balancing is permitted in RUN at low charging or zero current and requests balancing for cells at least 30 mV above the minimum and at least 3800 mV. Status changes emit BMS_EVENT records over UART. To keep a host log, pipe the bridge output through Tee-Object -FilePath bms-session.log.

Validation: Vivado parsed the RTL and testbench. XSim could not compile its generated C source. Both ARM firmware variants built with warnings treated as errors. A simulated UART test verified the bridge frames and matching normal, hot and sensor-fault replies. Vivado implementation completed and generated bms_ntc_wrapper.bit and minddev_bms_ntc.xsa. The routed report shows all user-specified timing constraints were met. JTAG deployment and normal-temperature physical AXI readback passed. The scheduled overtemperature hardware test passed. The sensor-fault hardware tests remain pending.

Physical Simulink test on 2026-12-02: BMS_RESULT,0,0,1,2048,2,500,0 and BMS_RESULT,1,0,1,2047,2,499,0 confirmed healthy NTC ADC readback, RUN state, and virtual discharge enabled. TIMEOUT,1,2,0 followed sequence 1. Sequences 2 and 3 still returned ADC 2047, with the stale-input fault latched, FAULT state, and virtual discharge disabled.
### Manual NTC voltage in Simulink Online

Battery_simulation.slx includes a Dashboard Slider bound to the Value of Manual NTC Voltage. It starts at 1.65 V and has a 0 to 3.3 V range. The Select NTC Source manual switch feeds the bottom Mux input from either the original PS-Simulink Converter or the manual voltage. Select the lower input from Manual NTC Voltage to test with the slider. Use 1.65 V for normal, 1.00 V for overtemperature, or 0 V for a sensor fault. Reset the firmware between fault cases. The binding and Mux connection were verified in the model and saved. Live hardware behavior from the slider remains to be tested.

## Local BMS monitoring dashboard

1. Stop the bridge in Terminal 3, then restart the Python relay in Terminal 1 with the same token and port 8080. Leave the Cloudflare tunnel in Terminal 2 running.
2. Open http://127.0.0.1:8080/dashboard in Chrome or Edge on the relay PC. Enter the Terminal 1 relay token and click Connect.
3. Restart the USB bridge with --stream --ntc-axi and run Battery_simulation. The dashboard shares the relay connection, so only the bridge opens COM9.

The dashboard keeps the most recent 300 acknowledged samples in memory. It plots cell voltage, current, requested NTC voltage, FPGA ADC counts, estimated state of charge, and time between replies at the relay. It shows pack state, named fault flags, virtual discharge, and balancing. The event table records state and fault changes reported in replies. During a complete stream outage it shows the age of the last reply. Cell 2 and cell 3 are fixed bench inputs. Restarting the relay clears history.

Verified with a localhost test containing normal and overtemperature replies. The test also checked the relay token and duplicate acknowledgment handling. Live use with the current physical board is pending.

## Standalone Windows BMS Monitor

Close any old Python bridge or serial monitor using COM9. Double-click tools/open_bms_monitor.cmd in File Explorer. The app starts its own local relay and temporary Cloudflare HTTPS tunnel, generates a fresh token in memory, and opens COM9 through the NTC bridge. No separate terminals are needed. Once the app shows COM9 ready, click Copy MATLAB setup, paste into the MATLAB Online Command Window, and press Enter. Click Run in Simulink. Repeat the MATLAB setup each time the app starts because the tunnel address and token change. Close and reopen the app for a new board fault test. The bridge resets the board when it receives the first sample of that session. Closing the app stops its local services.

The launcher uses the installed Python 3.12 with Tk and pySerial. It finds cloudflared on PATH, next to the tool, or in the previous test folder. Set BMS_CLOUDFLARED to override the executable path, or BMS_SERIAL_PORT to override COM9. Manual monitor mode is still available by running bms_monitor.py without --auto against the existing relay on port 8080. The auto-start lifecycle, serial settings, and MATLAB clipboard setup were verified with simulated services. Physical auto-start verification is pending.

The window contains six plots, current pack state, fault names, virtual discharge, virtual balancing, and a state and fault table. The time-between-replies plot uses relay receipt times. Cell 2 and cell 3 are fixed bench values. A Tk smoke test verified the window and a simulated healthy-to-overtemperature transition. Live physical-board verification in this window is pending.

Desktop relay startup fix: the Windows launcher runs without a console error stream. The relay now skips console request logging in that mode. Verified with pythonw.exe by posting a sample and acknowledgment and retrieving telemetry. Close and reopen the desktop window to load the fix.

### Scheduled NTC latch test

Battery_simulation.slx now stores bmsSchedule in its model workspace. Select BMS Inputs switches the Zero-Order Hold between the live Mux (upper input) and Scheduled BMS Inputs (lower input). The saved model selects the schedule and stops at 0.5 s. The schedule holds cell 1 at 4.10 V and current at 0.40 A and applies 1.65 V, 1.00 V, and 1.65 V to the NTC input at simulation times 0, 0.2, and 0.4 s. A Simulink dry run with the relay temporarily disabled produced all six expected readings. In a fresh monitor session, the expected board fault masks are 0, 0, 16, 16, 16, 16, assuming no transport timeout. The physical scheduled run passed in BMS Monitor. Sequence 0 reported ADC 2048, no fault, RUN, and discharge enabled. Sequence 2 reported ADC 1241, fault 16 (overtemperature), FAULT, and discharge disabled. The plot returned to 1.65 V while the fault and discharge lockout remained latched.

If the monitor cannot open a temporary tunnel, check its startup message. Cloudflare returned HTTP 429 during troubleshooting. The monitor now retries provisioning twice and reports persistent rate limiting. Reopen the monitor after a few minutes if both retries fail. Once COM9 is ready, copy the new MATLAB setup.

### Gradual heating and cooling demo

The saved Battery_simulation model uses the scheduled input and stops after 20 seconds of simulation time. Its model workspace contains 201 samples at 0.1-second intervals. The simulated cell starts at 25 C, heats after 3 seconds, and cools after 12 seconds. The schedule converts temperature to raw NTC divider voltage using a 10 kOhm, B3950 model and a 3.3 V supply. The saved schedule and relay reachability were verified in MATLAB Online. A recorded live run remains pending.

## FPGA pack protection RTL

The hardware/ntc/pack_protection.v module evaluates one valid sample of three cell voltages, signed current, and NTC divider voltage. It reuses ntc_protection.v for ADC conversion and thermal protection. It returns an instantaneous fault mask, a warning mask, and the virtual discharge decision. An invalid sample disables discharge. ARM firmware continues to own fault latching, stale-stream timing, and state-of-charge integration.

The RTL uses the existing simulated fault thresholds. Its configurable warning defaults are 3100 mV low, 4100 mV high, 4500 mA discharge, 2700 mA charge, and ADC count 1419 for a temperature warning. Warnings alone allow discharge. Mask bits match the ARM protocol, with bit 1 reserved for the ARM timeout.

Add pack_protection.v and ntc_protection.v as Design Sources and pack_protection_tb.sv as a Simulation Source. Set pack_protection_tb as the simulation top and run Behavioral Simulation. A passing run prints PACK PROTECTION PASS: 15 cases. Vivado 2026.1 parsed and elaborated the sources, but XSim stopped at generated C compilation. The bundled MinGW executable failed to launch with a Windows DLL relocation error in the automated session. The desktop Vivado Tcl Console ran the testbench successfully using the pack_protection_sim simulation set. XSim printed PACK PROTECTION PASS: 15 cases and finished at 150 ns. Integration into the deployed AXI design remains pending.

## Full FPGA protection and the 12-minute bench test

The full-pack build checks three simulated cell voltages, signed current, and NTC voltage in the FPGA. FreeRTOS latches trips, detects UART loss, and reports pack state, estimated state of charge, and virtual balancing. Warnings are live readings. The board reports them as the final field of the extended BMS_RESULT frame.

1. In Vivado, click **Tcl Console** at the bottom. Run the command below and wait for bitstream generation to complete. This creates the separate pack workspace.
   ```tcl
   source {C:/path/to/minddev-z7020-bms/tools/create_pack_hardware.tcl}
   ```
2. In VS Code, open the project folder and choose **Terminal > New Terminal**. Build and load the matched bitstream and firmware over JTAG with the board powered.
   ```powershell
   .\tools\build_protection.ps1 -PackAxi
   $bit = (Resolve-Path '.\vivado_pack_workspace\bms_pack.runs\impl_1\bms_pack_wrapper.bit').Path
   $init = (Resolve-Path '.\vivado_pack_workspace\bms_pack.gen\sources_1\bd\bms_pack\ip\bms_pack_processing_system7_0_0\ps7_init.tcl').Path
   $elf = (Resolve-Path '.\build\protection_pack.elf').Path
   & 'C:\AMDDesignTools\2026.1\Vitis\bin\xsdb.bat' .\tools\load_ntc_protection.tcl $bit $init $elf
   ```
3. Upload **write_bms_suite.m** and **check_bms_suite.m** from the project's **matlab** folder into the current MATLAB Online folder. In **Command Window**, run `write_bms_suite;`. Download **bms_suite.csv** into the Windows project folder.
4. Close BMS Monitor and any serial terminal using PS UART. With the board powered and PS UART connected, run the following in the VS Code terminal. Substitute the current CH340 COM port if needed.
   ```powershell
   $py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
   & $py .\tools\run_bms_suite.py COM9 bms_suite.csv bms_suite_results.csv
   ```
5. Upload **bms_suite_results.csv** to the same MATLAB Online folder. Run `check_bms_suite("bms_suite.csv", "bms_suite_results.csv")` in **Command Window**. Confirm every case passes. The test records board readings from normal operation, warning bands, protective trips, thermal latching, NTC short and open, balancing, stream loss, and reset recovery.

The schedule sends five samples per second with an intentional UART pause during the stream-loss case. The runner logs the board's masks, virtual discharge, balancing, ADC, pack state, state of charge, and timing to the results file.

### Build the pack platform in Vitis on Windows

1. In Vitis, choose **File → New Component → Platform**. Name the component `pack` and set the component location to the `v` folder under the project root. Create that folder first if needed. A short workspace avoids the Windows path-length error when GCC writes nested FreeRTOS dependency files.
2. Select `hardware/minddev_bms_pack.xsa` as the hardware design. Select **freertos** and **ps7_cortexa9_0**, keep **Generate Boot artifacts** checked, and click **Finish**.
3. Select **pack** under **FLOW → Component** and click **Build**. Confirm the green check and **Platform Build Finished successfully** in Output. This exports the Vitis platform and builds the FreeRTOS board support package and Zynq FSBL.

For GitHub, keep the project source folders, build scripts, and this README in the repository. The `v` folder contains a locally generated Vitis workspace, including the BSP and export. Recreate it from the XSA using the steps above. Installations with longer Windows checkout paths may need a shorter checkout path.
### Build the protection application in Vitis

1. In the short Vitis workspace, choose **File → New Component → Application**. Name it `bms_protection`, select the `pack` platform and `freertos_ps7_cortexa9_0` domain, and add the two source files `firmware/protection.c` and `firmware/bms_bench.h`.
2. Open **bms_protection → Settings → UserConfig.cmake**. Add the defined symbols `FREERTOS_BSP`, `SDT`, `BMS_NTC_AXI`, and `BMS_PACK_AXI`. Save the file.
3. In **FLOW → Component**, select **bms_protection** and click **Build**. If prompted and the platform has already built, choose **Only build application** and **Save in Workspace Preference**. Verify the build produced `v/bms_protection/build/bms_protection.elf`. Use this ELF with the pack bitstream in a Vitis JTAG launch.

## Run the full Simulink and FPGA test in BMS Monitor

1. In Vitis, launch the `pack` bitstream with `bms_protection.elf` over JTAG. Click **Continue** if Vitis pauses at `main`. Keep the board powered and close the Vitis serial monitor or any other app using PS UART.
2. In MATLAB Online, open **Battery_simulation** and upload **write_bms_suite.m**, **export_bms_simulink_suite.m**, and **check_bms_suite.m** from the project’s **matlab** folder. Check that the **To Workspace** block logs `bmsSamples` as **Timeseries** from the Mux in this order: battery voltage (V), current (A), NTC voltage (V).
3. In the MATLAB **Command Window**, run the following. It bypasses the live relay block during this simulation run only.
   ```matlab
   load_system("Battery_simulation");
   in = Simulink.SimulationInput("Battery_simulation");
   in = in.setModelParameter("StopTime","60","ReturnWorkspaceOutputs","on");
   in = in.setBlockParameter("Battery_simulation/BMS Live Relay","Commented","on");
   out = sim(in);
   export_bms_simulink_suite(out.bmsSamples);
   ```
   The first minute comes from the existing Simulink model. The remaining cases inject known protection inputs with all three cell voltages under test. Use a healthy initial condition for the simulated baseline. If you want the repeatable schedule by itself, run `write_bms_suite;` and use `bms_suite.csv` instead.
4. Download **bms_simulink_suite.csv** from the MATLAB Online **Files** panel. In Windows File Explorer, open **tools → open_bms_suite.cmd**. Click **Run full suite**, choose the downloaded CSV, and choose where to save the result. The dashboard takes ownership of PS UART (COM9 by default) and runs about 12 minutes. For a different port set `BMS_SERIAL_PORT` before starting the dashboard.
5. Watch the progress bar, case results, voltage/current/NTC charts, and warning and fault cards. The case table shows expected and observed **fault mask / warning mask / virtual discharge / balance mask**. A UART pause during **Stream loss** is intentional. The board must trip and stay latched until the **Reset recovery** phase.
6. Upload **bms_suite_board_results.csv** to MATLAB Online and run `check_bms_suite("bms_simulink_suite.csv", "bms_suite_board_results.csv")` for the per-case report. Use the schedule file you actually ran as the first argument.

The separate **open_bms_monitor.cmd** launcher remains available for live Simulink relay runs. The full-suite launcher opens directly in test mode and uses local UART pacing.

## Start the full FPGA test with Simulink Run over HTTPS

1. Keep the pack firmware running in Vitis and close the Vitis serial monitor. Restart **BMS Monitor** using **tools/open_bms_monitor.cmd** so it starts the HTTPS relay and opens PS UART.
2. In MATLAB Online, update **BmsLiveRelay.m** and **write_bms_suite.m** from the project’s **matlab** folder. Keep the **BMS Live Relay** block enabled in **Battery_simulation**. Stop any current simulation before replacing the class. Reopen the model if MATLAB still has the previous class loaded.
3. When BMS Monitor shows the serial port is ready, click **Copy full-test setup**. Paste once into the MATLAB Command Window and press Enter.
4. In **Battery_simulation**, click **Run**. The relay block sends the named 19-phase schedule over HTTPS once per model run. The dashboard then runs the approximately 12-minute test against the FPGA over USB UART. The model can finish before the board test. Follow the case table, plots, and final result in BMS Monitor.
5. BMS Monitor prints the full path of the saved board result CSV under the case table. To restore the original streaming behavior, use **Copy MATLAB setup** instead and click **Run** again after the suite finishes.

The full-test mode uses the fixed protection schedule from MATLAB. The original live mode sends the model's sensor samples. The schedule rides over HTTPS in one request so the board's sample timeout can be measured locally.
