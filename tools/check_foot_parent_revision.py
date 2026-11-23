"""Reproduce the reported deletion on a disposable backup, never the user DB."""
import hashlib,json,sqlite3,sys,tempfile,os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from database.database import Database
from services.services import Services
from services import material_history as history,history_selection as selection
from services.snapshot_bom import validate_parent_version
from PyQt5.QtWidgets import QApplication
from ui.parent_revision import ParentRevisionDialog
app=QApplication.instance() or QApplication([])
source=Path('/home/biong/Documents/BOM/数据库/mobius_foot_MFH1_bom.db')
before=hashlib.sha256(source.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(dir='.tmp') as directory:
    path=Path(directory)/'copy.db'
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as original,sqlite3.connect(path) as target:
        original.execute('PRAGMA query_only=ON');original.backup(target)
    db=Database(str(path));primary=Services(db)
    sku=next(s for s in primary.skus() if s['base_code']+s['version']=='BC3-0000534080')
    service=primary.for_sku(sku['id']);root=sku['material_id']
    old=service.bom(root);node=next(r for r in old if r['base_code']+r['version']=='BC2-0101116080')
    parent=node['parent_material_id'];material=service.material_snapshot(parent)
    assert material['version']=='061',material
    rows=[dict(r,alternate_material_ids=[a['material_id'] for a in service.alternates(r['id'])],replace_children=True) for r in old if not r['node_id'].startswith(node['node_id'])]
    mode=selection.select(service,parent)
    conflicts=history.collect_conflicts(service,root,rows,{},mode)
    assert parent in {r['material_id'] for r in conflicts},conflicts
    dialog=ParentRevisionDialog(service,conflicts);dialog.show();app.processEvents()
    assert dialog.table.item(0,4).text()=='061'
    assert dialog.grab().save('test_reports/foot_parent_revision.png')
    dialog.close()
    try:validate_parent_version(material,'061')
    except ValueError as error:rejection=str(error)
    else:raise AssertionError('same version accepted')
    others={s['id']:primary.for_sku(s['id']).bom(s['material_id']) for s in primary.skus() if s['id']!=sku['id']}
    mapping=history.save(service,root,rows,{},mode,{r['material_id']:str(int(service.material_snapshot(r['material_id'])['version'])+1).zfill(3) for r in conflicts})
    saved=service.bom(root)
    assert not any(r['material_id']==node['material_id'] and r['parent_material_id']==mapping[parent] for r in saved)
    assert service.material_snapshot(mapping[parent])['version']=='062'
    assert all(primary.for_sku(s['id']).bom(s['material_id'])==others[s['id']] for s in primary.skus() if s['id']!=sku['id'])
    report=dict(passed=True,current_version='061',rejected_same_version=rejection,saved_version='062',other_boms_unchanged=True)
    db.close()
assert before==hashlib.sha256(source.read_bytes()).hexdigest()
report['source_database_unchanged']=True
Path('test_reports/foot_parent_revision.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False))
