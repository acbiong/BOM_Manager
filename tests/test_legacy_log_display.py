import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'src'))
from services.legacy_log_display import optimize
class LegacyLogTests(unittest.TestCase):
 def test_summary_and_revision_preserve_real_deletion(self):
  mats=[dict(base_code=c,version=v) for c,v in [('R','100'),('P','100'),('P','101'),('C','100'),('D','100')]]
  def row(i,time,p,c,detail):return dict(id=i,object_type='bom',object_id=1,action='update',changed_at=time,material_code=c,material_name=c,detail=f'父项：{p} {p}\n物料：{c} {c}\n物料位置：（未填写）\n{detail}')
  add='新增物料；数量：1；单位：pcs；备注：';delete='删除物料（含关系属性及替代料）'
  rows=[row(1,'2026-11-01 12:00:00','R100','P100',add),row(2,'2026-11-01 12:00:00','P100','C100',add),row(3,'2026-11-01 12:00:00','P100','D100',add)]
  rows += [row(4,'2026-11-02 12:00:00','R100','P100',delete),row(5,'2026-11-02 12:00:00','P100','C100',delete),row(6,'2026-11-02 12:00:00','P100','D100',delete),row(7,'2026-11-02 12:00:00','R100','P101',add),row(8,'2026-11-02 12:00:00','P101','C100',add)]
  result=optimize(rows,mats)
  self.assertEqual(len(result),3);self.assertEqual(result[0]['detail'],'新创建BOM，包含3个物料')
  self.assertTrue(any('物料版本更新' in r['detail'] for r in result));self.assertTrue(any('D100' in r['detail'] and delete in r['detail'] for r in result))
  self.assertEqual(len(rows),8)
