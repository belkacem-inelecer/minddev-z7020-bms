from pathlib import Path
from shutil import copyfile
import vitis

root = Path(__file__).resolve().parents[1]
workspace = root / "vitis_bms_workspace"
client = vitis.create_client()
client.set_workspace(workspace.as_posix())
name = "minddev_platform"
domain = "bms_freertos"
platform = client.get_component(name) if (workspace / name).exists() else client.create_platform_component(
    name=name, hw_design=(root / "hardware/minddev_bms.xsa").as_posix(),
    no_boot_bsp=True, os="freertos", cpu="ps7_cortexa9_0", domain_name=domain
)
platform.build()
xpfm = client.find_platform_in_repos(name)
app = client.create_app_component(
    name="heartbeat", platform=xpfm, domain=domain, template="empty_application"
)
copyfile(root / "firmware/heartbeat.c", workspace / "heartbeat/src/heartbeat.c")
app.build()
