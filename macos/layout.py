"""Set a Finder icon layout in the staging directory without launching Finder."""

import sys
from pathlib import Path

from ds_store import DSStore

folder = Path(sys.argv[1])
with DSStore.open(str(folder / ".DS_Store"), "w+") as store:
    store["."]["vstl"] = ("type", b"icnv")
    store["."]["vSrn"] = ("long", 1)
    store["."]["bwsp"] = {
        "WindowBounds": "{{260, 200}, {540, 300}}",
        "ShowSidebar": False,
        "ShowToolbar": False,
        "ShowStatusBar": False,
        "ShowPathbar": False,
        "ShowTabView": False,
        "ContainerShowSidebar": False,
        "SidebarWidth": 0,
    }
    store["."]["icvp"] = {
        "viewOptionsVersion": 1,
        "backgroundType": 0,
        "arrangeBy": "none",
        "gridOffsetX": 0.0, "gridOffsetY": 0.0,
        "gridSpacing": 100.0,
        "iconSize": 112.0,
        "textSize": 13.0,
        "labelOnBottom": True,
        "showIconPreview": False,
        "showItemInfo": False,
        "scrollPositionX": 0.0, "scrollPositionY": 0.0,
    }
    store["Duplicate Finder.app"]["Iloc"] = (144, 130)
    store["Applications"]["Iloc"] = (396, 130)
