from pathlib import Path
import plistlib,subprocess,shutil,json
root=Path(__file__).resolve().parent.parent
support=Path.home()/'Library/Application Support/我的开口'
runtime=support/'runtime';runtime.mkdir(parents=True,exist_ok=True)
python=support/'venv/bin/python'
if not python.exists():raise SystemExit('请先建立桌面版音频环境：'+str(python))
# Keep operational data outside Desktop privacy access; source remains editable there.
data=support/'projects'
if not (root/'projects').exists():(root/'projects').mkdir()
if not data.exists():shutil.copytree(root/'projects',data)
if not (root/'projects').is_symlink():
    (root/'projects').rename(root/'projects.桌面安装前备份')
    (root/'projects').symlink_to(data,target_is_directory=True)
for name in ['index.html','studio.html','studio.css','studio.js','server.py','audition_flow.py','workflow.py','speaker_qc.py']:
    shutil.copy2(root/name,runtime/name)
shutil.copytree(root/'skill',runtime/'skill',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','.DS_Store'))
settings={'python':str(python),'data':str(data)}
(runtime/'runtime.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2))
(root/'runtime.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2))
app=Path.home()/'Desktop/我的开口.app';contents=app/'Contents';resources=contents/'Resources';binary=contents/'MacOS';resources.mkdir(parents=True,exist_ok=True);binary.mkdir(exist_ok=True)
(resources/'project-path.txt').write_text(str(runtime)+'\n')
info={'CFBundleExecutable':'MyKaikou','CFBundleIdentifier':'local.rika.kaikou','CFBundleName':'我的开口','CFBundleDisplayName':'我的开口','CFBundleVersion':'1','CFBundleShortVersionString':'0.1.0','CFBundlePackageType':'APPL','CFBundleIconFile':'MyKaikou.icns','LSMinimumSystemVersion':'12.0','NSHighResolutionCapable':True,'NSMicrophoneUsageDescription':'用于你主动开启麦克风后录制自己的参考声音，录音保存在本机。','NSAppTransportSecurity':{'NSAllowsLocalNetworking':True}}
(contents/'Info.plist').write_bytes(plistlib.dumps(info))
info['CFBundleURLTypes']=[{'CFBundleURLName':'local.rika.kaikou','CFBundleURLSchemes':['rikakaikou'],'CFBundleTypeRole':'Viewer'}]
(contents/'Info.plist').write_bytes(plistlib.dumps(info))
subprocess.run(['xcrun','swift',str(root/'desktop/Icon.swift'),str(resources)],check=True)
subprocess.run(['iconutil','-c','icns',str(resources/'MyKaikou.iconset'),'-o',str(resources/'MyKaikou.icns')],check=True)
subprocess.run(['xcrun','swiftc','-O',str(root/'desktop/MyKaikou.swift'),'-o',str(binary/'MyKaikou'),'-framework','Cocoa','-framework','WebKit','-parse-as-library'],check=True)
subprocess.run(['codesign','--force','--sign','-',str(app)],check=True)
print(app)
