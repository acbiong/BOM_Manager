#!/usr/bin/env python3
"""Windows/Linux通用测试入口，完整报告写入test_reports。"""
import datetime
import os
import platform
from pathlib import Path
import py_compile
import subprocess
import sys
import tempfile
root=Path(__file__).resolve().parents[1]
os.chdir(root)
(root/'test_reports').mkdir(exist_ok=True)
report=root/'test_reports'/('test_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.txt')
env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
# Windows runners may expose an 8.3 TEMP alias; use one canonical path in
# subprocess fixtures and application path comparisons.
if os.name == 'nt':
    canonical_temp = str(Path(tempfile.gettempdir()).resolve())
    env.update(TEMP=canonical_temp, TMP=canonical_temp, TMPDIR=canonical_temp)
    # The offscreen plugin does not discover native Windows fonts itself.
    env.setdefault('QT_QPA_FONTDIR',str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'))
failed=False
# Windows Qt can retain native widgets/styles between otherwise independent
# unittest modules. Give every module its own QApplication/process so earlier
# windows cannot affect later first-paint timings or stylesheet lifetime.
commands=[[sys.executable,'tests/audit_requirements.py']]
if os.name == 'nt':
    test_files=sorted((root/'tests').glob('test_*.py'))
    if not test_files:raise SystemExit('No test modules discovered')
    commands.extend([sys.executable,'-X','faulthandler','tools/run_test_module.py',str(path)] for path in test_files)
else:
    commands.append([sys.executable,'-m','unittest','discover','-s','tests','-q'])
passed_steps=0
with report.open('w',encoding='utf-8') as output:
    output.write(f'BOM管理系统测试报告\n时间：{datetime.datetime.now().astimezone().isoformat()}\n项目：{root}\nPython：{sys.executable}\n平台：{platform.platform()}\n')
    for args in commands:
        output.write('\n$ '+subprocess.list2cmdline(args)+'\n');output.flush()
        try:
            result=subprocess.run(args,env=env,stdout=output,stderr=subprocess.STDOUT,
                                  timeout=180 if os.name == 'nt' else None)
            output.write(f'[exit={result.returncode}]\n')
            passed_steps+=int(result.returncode==0)
            failed=failed or result.returncode!=0
        except subprocess.TimeoutExpired:
            output.write('[TIMEOUT after 180 seconds; failed]\n');failed=True
        output.flush()
    output.write(f'\nTEST_STEPS {passed_steps}/{len(commands)} (including requirement audit)\n')
    try:
        for source in (root/'src').rglob('*.py'):
            dest=root/'.tmp'/'compile'/source.relative_to(root/'src').with_suffix('.pyc')
            dest.parent.mkdir(parents=True,exist_ok=True)
            py_compile.compile(str(source),cfile=str(dest),doraise=True)
        output.write('\nCOMPILE_OK\n')
    except Exception as exc:
        output.write(str(exc));failed=True
# Native Qt/Windows tools can mix locale-encoded diagnostics with Python UTF-8.
# Preserve undecodable bytes visibly, rather than masking actual test results
# with a UnicodeDecodeError while printing the report.
text=report.read_bytes().decode('utf-8',errors='backslashreplace')
report.write_text(text,encoding='utf-8')
print(text)
print('报告：',report)
raise SystemExit(1 if failed else 0)
