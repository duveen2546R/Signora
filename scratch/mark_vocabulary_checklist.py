from pathlib import Path
import re
import sqlite3
import unicodedata
from collections import Counter
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r'E:\Vocabulary_Checklists_New_Words_Per_Video.docx')
DEST = ROOT / 'Vocabulary_Checklist_Library_Marked.docx'

def norm(value):
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKC', value).casefold().replace('’', "'"))

db = sqlite3.connect(f'file:{(ROOT / "backend/data/signsure.db").as_posix()}?mode=ro', uri=True)
rows = db.execute('SELECT g.name, g.english FROM glosses g JOIN sign_clips c ON c.gloss_id=g.id WHERE c.is_canonical=1').fetchall()
names = {norm(name) for name, _ in rows}
# Numeral recordings correspond to explicit number names, not merely similar signs.
number_names = dict(zip(('zero','one','two','three','four','five','six','seven','eight','nine','ten','hundred','thousand'), ('0','1','2','3','4','5','6','7','8','9','10','100','1000')))
document = Document(SOURCE)
counts = Counter()
pending = []
previous = []
for table_index, table in enumerate(document.tables):
    for row in table.rows:
        for cell in row.cells:
            word = cell.text.strip()
            controls = cell._tc.xpath('.//w:sdt[w:sdtPr/w14:checkbox]')
            if not word or not controls:
                continue
            key = norm(word)
            matched = (key in names or (key in number_names and number_names[key] in names)) and key not in {'baby', 'talk', 'read'}
            control = controls[0]
            checked = control.find('.//' + qn('w14:checked'))
            symbol = control.find('.//' + qn('w:sym'))
            was_checked = checked.get(qn('w14:val')) == '1'
            if matched:
                checked.set(qn('w14:val'), '1')
                if symbol is not None:
                    symbol.set(qn('w:char'), '2612')
                counts['matched'] += 1
            else:
                pending.append((table_index, word))
                if was_checked:
                    previous.append(word)
                counts['unmatched'] += 1
            counts['total'] += 1
document.save(DEST)
print('counts', dict(counts), 'preexisting_checked_without_exact_match', previous)
print('unmatched', pending)
print('output', DEST)
