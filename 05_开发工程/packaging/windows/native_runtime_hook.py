"""Use the matching GDAL/PROJ data shipped with rasterio, without a system GIS install."""
import os
from pathlib import Path
import sys

root=Path(sys._MEIPASS)
os.environ["GDAL_DATA"]=str(root/"rasterio"/"gdal_data")
os.environ["PROJ_DATA"]=str(root/"rasterio"/"proj_data")
os.environ["PROJ_LIB"]=str(root/"rasterio"/"proj_data")
os.environ["PROJ_NETWORK"]="OFF"
