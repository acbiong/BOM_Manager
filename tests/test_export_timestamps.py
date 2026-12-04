import os,sys,unittest,tempfile
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'src'))
from ui.export_names import timestamped
from ui.interactive_windows import QFileDialog
from PyQt5.QtWidgets import QApplication
from unittest.mock import patch
class ExportTimestampTests(unittest.TestCase):
 def test_suffix_extension_replace_and_collision_name(self):
  for original,expected in [('物料.xlsx','物料_20261203_1530.xlsx'),('物料_20260101_0100.xlsx','物料_20261203_1530.xlsx'),('物料 (2).xlsx','物料 (2)_20261203_1530.xlsx')]:
   self.assertEqual(timestamped(original,'20261203_1530'),expected)
 def test_final_user_filename_also_timestamped(self):
  app=QApplication.instance() or QApplication([])
  dialog=QFileDialog();dialog.setAcceptMode(dialog.AcceptSave);dialog._timestamp_export=True
  directory=tempfile.TemporaryDirectory()
  dialog.selectFile(str(Path(directory.name)/'custom.xlsx'))
  try:
   with patch('ui.export_names.datetime') as clock,patch('ui.interactive_windows.QtFileDialog.accept'):
    clock.now.return_value.strftime.return_value='20261203_1530'
    dialog.accept()
   self.assertEqual(Path(dialog.selectedFiles()[0]).name,'custom_20261203_1530.xlsx')
  finally:dialog.close();directory.cleanup()
