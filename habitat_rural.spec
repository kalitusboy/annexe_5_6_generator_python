# PyInstaller:  pyinstaller habitat_rural.spec
# ينتج مجلداً dist/HabitatRural/ فيه HabitatRural.exe — انسخ بجانبه مجلد templates/ (ملفا PDF).
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(['run.py'],
             datas=[('app/static', 'app/static'), ('assets', 'assets')],
             hiddenimports=collect_submodules('reportlab.graphics') + ['openpyxl'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True,
          name='HabitatRural',
          console=True,
          icon='assets/app.ico')
coll = COLLECT(exe, a.binaries, a.datas, name='HabitatRural')
