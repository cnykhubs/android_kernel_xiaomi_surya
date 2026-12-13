#!/usr/bin/env python3
# Regenerate Surya_MIUI_Camera.ipynb from the current build.py / recovery.py.
#
# The Colab notebook embeds both scripts verbatim; test_recovery.py asserts the
# embedded sources match the repository files. Because the scripts contain both
# single and double triple-quote delimiters, they are embedded as base64 (only
# safe characters) and decoded at runtime, which avoids any quoting conflict.
#
# Usage:  python3 generate_notebook.py
import base64
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FOLDER = REPO / 'packaging' / 'miuicamera'
build_src = (FOLDER / 'build.py').read_text(encoding='utf-8')
recovery_src = (FOLDER / 'recovery.py').read_text(encoding='utf-8')

build_b64 = base64.b64encode(build_src.encode('utf-8')).decode('ascii')
recovery_b64 = base64.b64encode(recovery_src.encode('utf-8')).decode('ascii')

header = '''#@title ▶ Build and download the Surya camera module (one click)
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile
from google.colab import files

work = Path('/content/surya-miui-camera')
work.mkdir(exist_ok=True)
module = work / 'Surya-MiuiCamera-V14.0.2.0.SJGMIXM-KSU-test.zip'


def run_step(title, command):
    print(title, flush=True)
    with subprocess.Popen(command, cwd=work, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace') as proc:
        last = ''
        for line in proc.stdout:
            print(line, end='', flush=True)
            if line.strip():
                last = line.strip()
        status = proc.wait()
    if status:
        raise RuntimeError(f'{title} gagal (kode {status}): {last or "tidak ada keluaran"}')
'''.rstrip('\n')

footer = '''
(work / 'build.py').write_text(base64.b64decode(BUILD_B64).decode('utf-8'), encoding='utf-8')
(work / 'recovery.py').write_text(base64.b64decode(RECOVERY_B64).decode('utf-8'), encoding='utf-8')

if not module.exists():
    if shutil.disk_usage(work).free < 12 * 1024**3:
        raise RuntimeError('Perlu ruang kosong setidaknya 12 GiB di runtime')
    if not Path('/usr/sbin/debugfs').is_file():
        run_step('Pembaruan paket', ['apt-get', '-qq', 'update'])
        run_step('Instalasi debugfs', ['apt-get', '-qq', 'install', '-y', 'e2fsprogs'])
    run_step('Persiapan Brotli', [sys.executable, '-m', 'pip', 'install', '-q', 'Brotli==1.2.1'])
    run_step('Pembuatan modul', [sys.executable, '-u', str(work / 'recovery.py')])

with ZipFile(module) as z:
    if z.testzip() or 'module.prop' not in z.namelist() or 'system/app/SuryaMiuiCamera/SuryaMiuiCamera.apk' not in z.namelist():
        raise RuntimeError('ZIP modul tidak valid. Hapus ZIP modul di folder runtime lalu coba lagi.')
print('Modul siap:', module.name, round(module.stat().st_size / 2**20, 1), 'MiB')
files.download(str(module))
'''.lstrip('\n').rstrip('\n')

embed_block = (
    "BUILD_B64 = '" + build_b64 + "'\n"
    "RECOVERY_B64 = '" + recovery_b64 + "'"
)

code_lines = []
code_lines.extend(header.split('\n'))
code_lines.append('import base64')
code_lines.append(embed_block)
code_lines.extend(footer.split('\n'))

code_source = [line + '\n' for line in code_lines]

markdown_source = [
    '# POCO X3 NFC • MIUI Camera → KernelSU Next\n',
    '**Surya Global V14.0.2.0.SJGMIXM • Target LineageOS 22 / Android 15**\n',
    '\n',
    'Tekan **▶ sekali** pada satu-satunya sel kode di bawah, pakai runtime **hosted CPU** Google Colab. Jangan pilih runtime lokal. ROM resmi Xiaomi (±2,9 GB) masuk ke penyimpanan sementara Colab, bukan HP. Tidak perlu menyambungkan Google Drive atau memasukkan token.\n',
    '\n',
    'Jika berhasil, browser hanya mengunduh ZIP modul uji. Kalau diblokir, buka panel Files dan unduh **Surya-MiuiCamera-V14.0.2.0.SJGMIXM-KSU-test.zip**. Jangan unduh atau flash ZIP ROM. Jika gagal, kirim teks error terakhir. Setelah selesai, hapus runtime.\n',
    '\n',
    '**Eksperimental:** bukan port yang sudah diuji. Modul menambahkan APK, pustaka native, system.prop, sepolicy.rule, dan skrip post-fs-data.sh / service.sh / uninstall.sh secara systemless. APK MIUI Android 12 mungkin membutuhkan framework Xiaomi yang tidak ada di LineageOS. Pertahankan kamera bawaan. Instal hanya lewat KernelSU Next dengan dukungan mount aktif; jika bermasalah nonaktifkan modul lalu reboot. Tidak mengganti HAL atau menonaktifkan SELinux.\n',
]

notebook = {
    'nbformat': 4,
    'nbformat_minor': 0,
    'metadata': {
        'kernelspec': {
            'name': 'python3',
            'display_name': 'Python 3',
            'language': 'python',
        },
        'colab': {
            'name': 'Surya_MIUI_Camera.ipynb',
        },
    },
    'cells': [
        {
            'cell_type': 'markdown',
            'metadata': {},
            'source': markdown_source,
        },
        {
            'cell_type': 'code',
            'metadata': {},
            'source': code_source,
            'outputs': [],
            'execution_count': None,
        },
    ],
}

out = FOLDER / 'Surya_MIUI_Camera.ipynb'
out.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
print('wrote', out, out.stat().st_size, 'bytes')
