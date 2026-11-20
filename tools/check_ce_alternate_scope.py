"""Read-only reproduction: bearing under three different parent BOMs."""
import sys,sqlite3,json,hashlib,os
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from services.services import Services
from services.history_selection import references
p=Path('/home/biong/Documents/BOM/数据库/mobius_lite_ce_bom.db');before=hashlib.sha256(p.read_bytes()).hexdigest()
c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;c.execute('PRAGMA query_only=ON')
s=Services(SimpleNamespace(conn=c,path=str(p)))
sku=next(r for r in s.skus() if r['base_code']+r['version']=='BC3-0000792100');sc=s.for_sku(sku['id'])
mid=c.execute("SELECT id FROM materials WHERE base_code||version='BC2-3000018100'").fetchone()[0]
node=next(r for r in sc.bom(sku['material_id']) if r['material_id']==mid);parent=node['parent_material_id']
old=references(sc,mid);new=references(sc,mid,parent)
assert len(old)==2 and new==[],(old,new)
assert before==hashlib.sha256(p.read_bytes()).hexdigest()
Path('test_reports/ce_alternate_scope.json').write_text(json.dumps(dict(passed=True,old_sku_ids=[r['id'] for r in old],correct_scope=new,parent=parent,database_unchanged=True),indent=2))
print('CE_ALTERNATE_SCOPE_OK')
c.close()
