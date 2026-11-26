import unittest
import test_material_history as fixture
from services import material_history as h
from services.snapshot_bom import ParentRevisionRequired

class GradePositionRevisionTests(unittest.TestCase):
 setUpClass=classmethod(fixture.MaterialHistoryTests.setUpClass.__func__)
 setUp=fixture.MaterialHistoryTests.setUp
 tearDown=fixture.MaterialHistoryTests.tearDown
 rows=fixture.MaterialHistoryTests.rows
 def test_grade_position_remark_save_without_code_revision_and_keep_history(self):
  rows=self.rows();rows[-1].update(position='P1',remark='新备注')
  edits={self.c:{**self.new.material_snapshot(self.c),'grade':'A'}}
  self.assertFalse(h.collect_conflicts(self.new,self.r,rows,edits,'fork'))
  self.assertEqual(h.save(self.new,self.r,rows,edits,'fork'),{})
  self.assertEqual(self.new.material_snapshot(self.p)['version'],'100')
  self.assertEqual(self.new.material_snapshot(self.c)['grade'],'A')
  self.assertEqual(self.new.bom(self.r)[-1]['position'],'P1')
  self.assertEqual(self.new.bom(self.r)[-1]['remark'],'新备注')
  self.assertEqual(self.old.material_snapshot(self.c)['grade'],'')
  self.assertNotEqual(self.old.bom(self.r)[-1]['position'],'P1')
  logs='\n'.join(r[0] for r in self.new.db.conn.execute('SELECT detail FROM change_logs'))
  self.assertIn('新备注',logs);self.assertIn('物料等级',logs)
 def test_grade_sync_preserves_parent_code_and_quantity_still_requires_revision(self):
  edits={self.c:{**self.new.material_snapshot(self.c),'grade':'B'}}
  self.assertEqual(h.save(self.new,self.r,self.rows(),edits,'sync'),{})
  self.assertEqual(self.other.material_snapshot(self.c)['grade'],'B')
  self.assertEqual(self.other.material_snapshot(self.p)['version'],'100')
  rows=self.rows();rows[-1].update(quantity=9,position='P2',remark='备注')
  with self.assertRaises(ParentRevisionRequired):h.save(self.new,self.r,rows,edits,'fork')

 def test_mp_flag_fork_and_sync_keep_material_and_parent_code_versions(self):
  for mode,value in (('fork','P'),('sync','M')):
   edits={self.c:{**self.new.material_snapshot(self.c),'mp_flag':value}}
   self.assertFalse(h.collect_conflicts(self.new,self.r,self.rows(),edits,mode))
   self.assertEqual(h.save(self.new,self.r,self.rows(),edits,mode),{})
   self.assertEqual(self.new.material_snapshot(self.c)['mp_flag'],value)
   for mid in (self.c,self.p):self.assertEqual(self.new.material_snapshot(mid)['version'],'100')
   self.assertEqual(self.old.material_snapshot(self.c)['mp_flag'],'M')
  self.assertEqual(self.other.material_snapshot(self.c)['mp_flag'],'M')
  edits={self.c:{**self.new.material_snapshot(self.c),'mp_flag':'P'}}
  rows=self.rows();rows[-1]['quantity']=9
  with self.assertRaises(ParentRevisionRequired):h.save(self.new,self.r,rows,edits,'fork')
