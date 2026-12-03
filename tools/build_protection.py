from pathlib import Path
from shutil import copyfile
import vitis

root = Path(__file__).resolve().parents[1]
workspace = root / "vitis_bms_workspace"
name = "protection"
client = vitis.create_client()
client.set_workspace(workspace.as_posix())
if (workspace / name / "vitis-comp.json").exists():
    app = client.get_component(name)
else:
    xpfm = workspace / "minddev_platform/export/minddev_platform/minddev_platform.xpfm"
    if not xpfm.is_file():
        raise FileNotFoundError("Build the FreeRTOS platform first")
    app = client.create_app_component(
        name=name, platform=xpfm.as_posix(), domain="bms_freertos", template="empty_application"
    )
copyfile(root / "firmware/protection.c", workspace / name / "src/protection.c")
app.build()
