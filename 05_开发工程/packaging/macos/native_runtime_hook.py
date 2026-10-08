"""Use the bundled GIS resources, independent of system GDAL/PROJ installs."""
import os
from pathlib import Path
import sys

root = Path(sys._MEIPASS)
os.environ["GDAL_DATA"] = str(root / "rasterio" / "gdal_data")
os.environ["PROJ_DATA"] = str(root / "rasterio" / "proj_data")
os.environ["PROJ_LIB"] = str(root / "rasterio" / "proj_data")
os.environ["PROJ_NETWORK"] = "OFF"
