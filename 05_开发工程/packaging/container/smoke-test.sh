#!/bin/sh
# From the repository root: sh 05_开发工程/packaging/container/smoke-test.sh IMAGE
set -eu
if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    echo "Usage: $0 IMAGE" >&2
    exit 2
fi
image=$1
scratch=$(mktemp -d "${TMPDIR:-/tmp}/machine-sow.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
trap 'exit 1' HUP INT TERM

# The private outer directory limits access to this test. Only its child is
# mounted, with write access for the image's unprivileged UID on Linux.
data="$scratch/data"
mkdir -m 1777 "$data"
i=1
{
    printf '材料名称\n'
    while [ "$i" -le 40 ]; do
        printf '品系%03d\n' "$i"
        i=$((i + 1))
    done
} > "$data/材料.csv"
chmod 644 "$data/材料.csv"

docker run --rm --network=none --mount "type=bind,source=$data,target=/data" \
    "$image" --length 4 --width 10 --port-count 4 --material-file 材料.csv --out-prefix 练习
test -s "$data/练习_机播方案.xlsx"

# Read the host file back through a fresh container. No Python needed on the host.
docker run --rm -i --network=none --mount "type=bind,source=$data,target=/data,readonly" \
    --entrypoint python "$image" - <<'PY'
import os
from pathlib import Path

from openpyxl import load_workbook
from machine_sow import __version__

assert os.geteuid() != 0 and Path.cwd() == Path("/data")
wb = load_workbook("练习_机播方案.xlsx", read_only=True)
assert wb.sheetnames == [
    "参数说明", "田间编号地图", "机播编号地图", "材料地图", "田间-机播对应表",
    "机播装种顺序表", "总表 master_layout", "检查报告", "未安排材料",
], wb.sheetnames
params = dict(wb["参数说明"].values)
assert params["软件版本"] == "v" + __version__
assert (params["地块行数 length"], params["地块列数 width"], params["投种口数量"]) == (4, 10, 4)
assert (params["材料总数"], params["已安排材料数"], params["未安排材料数"]) == (40, 40, 0)
assert wb["田间编号地图"]["B3"].value == 20
assert wb["机播编号地图"]["B2"].value == "1-4-1"
assert wb["材料地图"]["K5"].value == "品系031"
expected = [(i, f"品系{i:03d}") for i in range(1, 41)]
for sheet, index in [("田间-机播对应表", 0), ("机播装种顺序表", 4), ("总表 master_layout", 2)]:
    rows = list(wb[sheet].values)[1:]
    assert sorted((row[index], row[-1]) for row in rows) == expected, sheet
assert wb["机播装种顺序表"]["F2"].value == "品系004"
assert wb["检查报告"]["C6"].value == 40
assert wb["未安排材料"].max_row == 1
wb.close()
print(f"machine-sow {__version__}: 4 x 10 CSV, 40 materials, 9 sheets OK")
PY
