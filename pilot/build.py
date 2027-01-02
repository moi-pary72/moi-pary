"""Build only code and Tyumen frontend. Never copy a checkout or schedules."""
from pathlib import Path
import shutil
import sys

def build(dest):
    root = Path(__file__).resolve().parents[1]
    dest.mkdir(exist_ok=False)
    for name in ('sync.py','seed_builder.py','xls_biff.py','academic_weeks.json'):
        shutil.copyfile(root/'scripts'/name, dest/name)
    shutil.copyfile(root/'pilot'/'handler.py', dest/'handler.py')
    shutil.copyfile(root/'pilot'/'tyumen.py', dest/'tyumen.py')
    for name in ('view.html','view.py','directory.json'):
        shutil.copyfile(root/'pilot'/name, dest/name)
    (dest/'requirements.txt').write_text('xlrd==2.0.1\nopenpyxl==3.1.5\ndefusedxml==0.7.1\n')
    html = (root/'index.html').read_text()
    html = '\n'.join(line for line in html.splitlines() if 'Cloudflare Web Analytics' not in line)
    html = html.replace('Мои пары 72', 'Мои пары').replace('Мои пары <b>72</b>', 'Мои пары')
    html = html.replace('Тюменская область','Тюмень').replace('Тюменской области','Тюмени')
    if 'cloudflareinsights' in html or '<script src=' in html:
        raise ValueError('review third-party dependencies')
    (dest/'index.html').write_text(html)

if __name__ == '__main__':
    build(Path(sys.argv[1]))
