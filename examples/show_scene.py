"""Open two empty viewports with a shared event loop."""

import rebimboca as bim

if __name__ == "__main__":
    building = bim.Scene(background="#dce4e8")
    detail = building.derive(background="#f5ead7")
    bim.show(building, detail)
