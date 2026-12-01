from pathlib import Path
import json
import shutil
import zipfile

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely import from_wkt
from shapely.geometry import box, Polygon

from machine_sow.planning.models import Project, Region, LayoutParameters
from machine_sow.planning.geometry import generate_layout, apply_layout, statistics, Cancelled, validate_regions
from machine_sow.planning.sowing import generate_plan_from_layout
from machine_sow.planning.store import ProjectStore
from machine_sow.planning.imagery import inspect_image, read_preview, calibrate_distance, calibrate_control_points
from machine_sow.planning.materials import read_source, allocate, apply_allocation
from machine_sow.planning.export import export_workbook


def example(length=20,width=10,n=2):
    p=Project(name="测试田",boundary=box(0,0,length,width).wkt)
    r=Region("A",p.boundary,parameters=LayoutParameters(5,.5,n),machine_spacing=.5)
    p.regions=[r]
    new,changes=generate_layout(p,r.uid);apply_layout(p,new,changes)
    return p


def test_hand_calculated_capacity_and_rows():
    p=example()
    assert statistics(p)["plots"]==40
    assert statistics(p)["rows"]==80
    assert sum(e["状态"]!="空口" for e in generate_plan_from_layout(p))==80
    for plot in p.all_plots():
        assert from_wkt(plot.geometry).area==5
        for a,b in plot.row_lines: assert np.linalg.norm(np.array(a)-b)==5


def _survey_box(x0,y0,x1,y1):
    from shapely import affinity
    return affinity.translate(affinity.rotate(box(x0,y0,x1,y1),27,origin=(0,0)),341420,4589700)


@pytest.mark.parametrize("kind",["region","road"])
def test_rotated_shared_boundary_accepts_roundoff_without_changing_geometry(kind):
    field=_survey_box(-48,-28,48,28);road=_survey_box(-1,-28,1,28)
    assert not field.covers(road)
    assert 0<road.difference(field).area<1e-8
    p=Project(boundary=field.wkt)
    if kind=="region":p.regions=[Region("A",road.wkt)]
    else:p.exclusions=[{"kind":"道路","geometry":road.wkt}]
    before=p.to_dict();validate_regions(p)
    assert p.to_dict()==before
    p.scale_ready=False
    with pytest.raises(ValueError):validate_regions(p)


@pytest.mark.parametrize("width",[2,1e-8])
@pytest.mark.parametrize("kind",["region","road"])
def test_metric_tolerance_rejects_true_escape_even_for_tiny_area(width,kind):
    field=_survey_box(-48,-28,48,28);road=_survey_box(0,-28.01,width,0)
    p=Project(boundary=field.wkt)
    if kind=="region":p.regions=[Region("A",road.wkt)]
    else:p.exclusions=[{"kind":"道路","geometry":road.wkt}]
    with pytest.raises(ValueError):validate_regions(p)


def test_crs_display_retains_bound_transformation_and_handles_custom_names():
    from pyproj import CRS
    from machine_sow.planning.imagery import crs_label
    bound=CRS.from_proj4("+proj=utm +zone=30 +ellps=GRS80 +towgs84=0,0,0,0,0,0,0 +units=m +no_defs").to_wkt()
    assert "含基准转换" in crs_label(bound)
    assert "EPSG:25830" in crs_label("EPSG:25830")
    assert "局部" in crs_label(None)
    assert "自定义" in crs_label("not a valid CRS")
    custom=CRS.from_proj4("+proj=tmerc +lon_0=101.123 +lat_0=12.345 +k=0.9999 +datum=WGS84 +units=m").to_wkt()
    assert "自定义" in crs_label(custom)
    assert len(crs_label(custom.replace('unknown','长名称'*200)))<140


@pytest.mark.parametrize("n",[1,2,3,4])
@pytest.mark.parametrize("ports",[2,4])
@pytest.mark.parametrize("corner",["左上","右上","左下","右下"])
def test_multiline_plots_ports_and_empty_slots(n,ports,corner):
    p=example(15,3.5,n)
    r=p.regions[0];r.port_count=ports;r.machine_start=corner
    for plot in r.plots:
        plot.material={"entry_uid":plot.uid,"name":str(plot.number),"material_id":"000001"}
    events=generate_plan_from_layout(p)
    active=[e for e in events if e["状态"]=="播种"]
    assert len(active)==len(r.plots)*n
    assert len({e["机播编号"] for e in events})==len(events)
    for plot in r.plots:
        group=[e for e in active if e["小区ID"]==plot.uid]
        assert len(group)==n and {e["材料"] for e in group}=={str(plot.number)}
    for e in events:
        assert 1<=e["投种口"]<=ports
    if events:
        assert len(events)%ports==0


def test_hole_concavity_and_stable_region():
    p=example()
    p.boundary=Polygon([(0,0),(40,0),(40,10),(30,10),(30,5),(20,5),(20,10),(0,10)]).wkt
    a=p.regions[0];a.locked=True
    old=json.dumps([plot.__dict__ for plot in a.plots],sort_keys=True)
    b=Region("B",box(20,0,30,5).wkt,parameters=LayoutParameters(2,.4,3),machine_spacing=.4)
    p.regions.append(b)
    p.exclusions=[{"kind":"禁种区","geometry":box(24,1,25,2).wkt}]
    new,changes=generate_layout(p,b.uid);apply_layout(p,new,changes)
    assert json.dumps([plot.__dict__ for plot in a.plots],sort_keys=True)==old
    for plot in p.regions[1].plots:
        shape=from_wkt(plot.geometry)
        assert from_wkt(b.boundary).covers(shape)
        assert shape.intersection(box(24,1,25,2)).area==0


def test_recompute_retains_ids_and_moves_removed_materials():
    p=example()
    ids={q.uid for q in p.all_plots()}
    r,c=generate_layout(p,p.regions[0].uid);apply_layout(p,r,c)
    assert {q.uid for q in p.all_plots()}==ids
    for q in p.all_plots(): q.material={"name":"A","entry_uid":q.uid}
    p.regions[0].parameters.row_length=6
    r,c=generate_layout(p,p.regions[0].uid);apply_layout(p,r,c)
    assert c["removed"]==40 and len(p.unassigned)==40


def test_cancel_does_not_mutate_project():
    p=example(); before=p.to_dict()
    with pytest.raises(Cancelled): generate_layout(p,p.regions[0].uid,lambda:True)
    assert p.to_dict()==before


def test_bad_geometry_and_missing_scale_block_calculation():
    p=example();p.scale_ready=False
    with pytest.raises(ValueError,match="尺度"): generate_layout(p,p.regions[0].uid)
    p.scale_ready=True;p.regions.append(Region("B",p.boundary))
    with pytest.raises(ValueError,match="重叠"):validate_regions(p)


def test_mismatched_machine_spacing_blocks_export():
    p=example();p.regions[0].machine_spacing=.6
    with pytest.raises(ValueError,match="行距"):generate_plan_from_layout(p)


def test_lateral_aisles_create_separate_operations():
    p=example();p.regions[0].parameters.side_gap=1
    r,c=generate_layout(p,p.regions[0].uid);apply_layout(p,r,c)
    events=generate_plan_from_layout(p)
    assert len({e["作业块"] for e in events})==len({q.grid_col for q in r.plots})


def test_store_lock_roundtrip_move_backup_and_snapshot(tmp_path):
    p=example();path=tmp_path/"原目录"/"工程.sqlite"
    with ProjectStore(path) as store:
        store.save(p)
        with pytest.raises(ValueError,match="另一实例"):ProjectStore(path)
        p.published=True;store.save(p)
        assert store.load().to_dict()==p.to_dict()
        p.name="禁止覆盖"
        with pytest.raises(ValueError,match="冻结"):store.save(p)
        p.begin_edit();store.save(p)
        store.portable(tmp_path/"项目.zip")
    shutil.copytree(path.parent,tmp_path/"搬家")
    with ProjectStore(tmp_path/"搬家"/"工程.sqlite") as store:
        assert store.load().revision==2
    assert path.with_suffix(".backup.sqlite").exists()
    with zipfile.ZipFile(tmp_path/"项目.zip") as z: assert "manifest.json" in z.namelist()


def test_affine_calibration_and_collinear_rejection():
    reference={"path":"fake"}
    r=calibrate_distance(reference,(0,0),(100,0),20,0)
    assert r["transform"]==pytest.approx([.2,0,0,0,-.2,0])
    r=calibrate_control_points(reference,[[0,0,10,20],[100,0,30,20],[0,100,10,0],[100,100,30,0]],None)
    assert r["transform"]==pytest.approx([.2,0,10,0,-.2,20])
    assert r["rmse_m"]<1e-10
    with pytest.raises(ValueError,match="共线"):
        calibrate_control_points(reference,[[0,0,0,0],[1,1,1,1],[2,2,2,2]],None)


def test_geotiff_preview_preserves_metric_transform(tmp_path):
    path=tmp_path/"正射.tif"
    with rasterio.open(path,"w",driver="GTiff",width=100,height=100,count=3,dtype="uint8",crs="EPSG:32650",transform=from_origin(500000,4000000,.2,.2)) as ds:
        ds.write(np.full((3,100,100),120,dtype=np.uint8))
    ref=inspect_image(str(path));pixels,t=read_preview(ref,max_size=25)
    assert pixels.shape==(25,25,4)
    assert t==pytest.approx([.8,0,500000,0,-.8,4000000])
    pixels,t=read_preview(ref,(500005,3999985,500015,3999995),max_size=20)
    assert pixels.shape==(20,20,4)


def test_material_text_fields_empty_errors_and_export(tmp_path):
    source=tmp_path/"材料.csv";source.write_text("材料名称,材料编号,自定义\n000001,000123,备注\n",encoding="utf-8-sig")
    cols,rows,meta=read_source(source)
    p=example();r=p.regions[0]
    allocation=allocate(p,r.uid,rows,meta,"材料名称","材料编号")
    apply_allocation(p,r.uid,allocation)
    material=next(q.material for q in p.all_plots() if q.material)
    assert material["name"]=="000001" and material["material_id"]=="000123"
    assert material["fields"]["自定义"]=="备注"
    path=export_workbook(p,tmp_path/"输出.xlsx")
    from openpyxl import load_workbook
    wb=load_workbook(path);assert len(wb.worksheets)==9
    rows[0]["fields"]["材料名称"]="";rows[0]["fields"]["材料编号"]=""
    with pytest.raises(ValueError,match="缺少材料"):
        allocate(p,r.uid,rows,meta,"材料名称","材料编号")


def test_legacy_reader_preserves_numeric_looking_identifiers(tmp_path):
    from machine_sow.materials import read_material_file
    source=tmp_path/"ids.csv";source.write_text("材料编号,材料名称\n000123,000001\n",encoding="utf-8-sig")
    df=read_material_file(source)
    assert df.iloc[0].tolist()==["000123","000001"]


def test_changed_material_source_cannot_silently_replace_import_provenance(tmp_path):
    source=tmp_path/"materials.csv";source.write_text("材料名称\nA\n",encoding="utf-8-sig")
    _,_,meta=read_source(source);p=example();p.sources=[meta]
    source.write_text("材料名称\nB\n",encoding="utf-8-sig")
    with ProjectStore(tmp_path/"project.sqlite") as store:
        with pytest.raises(ValueError,match="来源文件已改变"):store.save(p)


def test_saved_assets_are_not_recopied_each_save_and_snapshots_survive_save_as(tmp_path):
    source=tmp_path/"材料.csv";source.write_text("材料名称\nA\n",encoding="utf-8-sig")
    _,rows,meta=read_source(source);p=example();p.sources=[meta]
    first=tmp_path/"one"/"工程.sqlite"
    with ProjectStore(first) as store:
        store.save(p);p=store.load();store.save(p)
        assert len(list((first.parent/"工程_附件").iterdir()))==1
        p.published=True;store.save(p);p=store.load()
        with ProjectStore(tmp_path/"two"/"副本.sqlite") as copy:
            copy.save(p);copy.copy_snapshots_from(store);restored=copy.load();copy.save(restored)
            import sqlite3
            with sqlite3.connect(copy.path) as db:
                assert db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]==1
            copy.portable(tmp_path/"portable.zip")
    with zipfile.ZipFile(tmp_path/"portable.zip") as z:
        assert sum(name.endswith(".csv") for name in z.namelist())==1


def test_rotation_preserves_row_lengths_and_physical_left_port():
    p=example();r=p.regions[0];r.parameters.angle=90
    new,c=generate_layout(p,r.uid);apply_layout(p,new,c)
    events=generate_plan_from_layout(p)
    for event in events:
        if event["状态"]=="空口":continue
        delta=np.array([event["终点X_m"]-event["起点X_m"],event["终点Y_m"]-event["起点Y_m"]])
        assert np.linalg.norm(delta)==pytest.approx(5)
        assert abs(delta[0])<1e-8
    by_operation={}
    for e in events:
        if e["状态"]!="空口":by_operation.setdefault((e["作业块"],e["趟数"],e["本趟序号"]),[]).append(e)
    for pair in by_operation.values():
        if len(pair)!=2:continue
        left,right=sorted(pair,key=lambda e:e["投种口"])
        direction=np.array([left["终点X_m"]-left["起点X_m"],left["终点Y_m"]-left["起点Y_m"]])
        lateral=np.array([left["起点X_m"]-right["起点X_m"],left["起点Y_m"]-right["起点Y_m"]])
        assert direction[0]*lateral[1]-direction[1]*lateral[0]>0


def test_streaming_workbook_keeps_dimensions_dynamic_fields_and_text(tmp_path):
    from openpyxl import load_workbook

    p = example()
    p.regions[0].plots[0].material = {"name": "=1+1", "material_id": "0007", "entry_uid": "#N/A"}
    p.unassigned = [{"名称": "第一条"}, {"备注": "#REF!", "名称": "=SUM(1,2)"}]
    path = export_workbook(p, tmp_path / "机播方案.xlsx")
    with path.open("rb") as file:
        wb = load_workbook(file, read_only=True)
        try:
            events = wb["机播装种顺序"]
            assert (events.max_row, events.max_column) == (81, 22)
            entry = next(row for row in events.iter_rows(min_row=2) if row[5].value == p.regions[0].plots[0].uid)
            assert [(cell.value, cell.data_type) for cell in entry[12:15]] == [
                ("=1+1", "s"), ("0007", "s"), ("#N/A", "s")]
            assert list(wb["未安排材料"].values) == [("名称", "备注"), ("第一条", None), ("=SUM(1,2)", "#REF!")]
        finally:
            wb.close()
    wb = load_workbook(path)
    try:
        for sheet in wb:
            assert sheet.freeze_panes == "A2"
            assert sheet.auto_filter.ref == sheet.dimensions
    finally:
        wb.close()


def test_cancel_during_sheet_write_preserves_output_and_reclaims_temps(tmp_path, monkeypatch):
    from openpyxl.worksheet._write_only import WriteOnlyWorksheet
    from openpyxl.worksheet._writer import ALL_TEMP_FILES

    p = example(50, 15)
    path = tmp_path / "output.xlsx"
    path.write_bytes(b"previous workbook")
    before = set(ALL_TEMP_FILES)
    event_rows = []
    append = WriteOnlyWorksheet.append

    def counted_append(sheet, row):
        if sheet.title == "机播装种顺序":
            event_rows.append(None)
        return append(sheet, row)

    monkeypatch.setattr(WriteOnlyWorksheet, "append", counted_append)
    with pytest.raises(Cancelled):
        export_workbook(p, path, lambda: len(event_rows) >= 10)
    assert path.read_bytes() == b"previous workbook"
    assert set(ALL_TEMP_FILES) == before
    assert list(tmp_path.iterdir()) == [path]


def test_recompute_matches_legacy_ring_order_and_retains_material():
    from shapely import reverse

    p = example()
    old = p.regions[0].plots[0]
    old.geometry = reverse(from_wkt(old.geometry)).wkt
    old.material = {"entry_uid": "legacy-entry", "name": "0001"}
    region, changes = generate_layout(p, p.regions[0].uid)
    assert (changes["added"], changes["removed"]) == (0, 0)
    assert region.plots[0].uid == old.uid
    assert region.plots[0].material == old.material


def test_survey_roundoff_preserves_identity_geometry_and_row_coordinates():
    import math
    from shapely import affinity

    y = 4589700.00000005   # At the rounding boundary of the 1e-7 m identity key.
    boundary = box(341420, y, 341430, y + 2).wkt
    p = Project(boundary=boundary)
    r = Region("A", boundary, parameters=LayoutParameters(5, .5, 2), machine_spacing=.5)
    p.regions = [r]
    apply_layout(p, *generate_layout(p, r.uid))
    old = p.regions[0].plots[0]
    old.material = {"entry_uid": "cross-platform", "name": "0001"}
    jitter = -math.ulp(y)
    old.geometry = affinity.translate(from_wkt(old.geometry), yoff=jitter).wkt
    for line in old.row_lines:
        for point in line:
            point[1] += jitter
    region, changes = generate_layout(p, r.uid)
    assert changes["removed"] == changes["added"] == 0
    assert region.plots[0] == old
    assert region.plots[0].row_lines is not old.row_lines

    # Changing internal row geometry at the same footprint must update the rows.
    p.regions[0].parameters.rows_per_plot = 4
    p.regions[0].parameters.row_spacing = .25
    region, _ = generate_layout(p, r.uid)
    assert region.plots[0].uid == old.uid
    assert len(region.plots[0].row_lines) == 4

    # A real displacement outside the identity precision is a different plot.
    p.regions[0].parameters.offset_x = 2e-7
    region, changes = generate_layout(p, r.uid)
    assert old.uid not in {plot.uid for plot in region.plots}
    assert changes["unassigned"][0]["entry_uid"] == "cross-platform"
