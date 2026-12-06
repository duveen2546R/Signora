import csv
from pathlib import Path

source = Path(r'C:\Users\HP\Downloads\lesson06-rules.play-order.csv')
target = Path('lesson06-rules.updated-signs.csv')
with source.open(encoding='utf-8-sig', newline='') as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)

result = []
replacements = 0
i = 0
while i < len(rows):
    row = rows[i]
    if row['item'] == 'letter' and row['word'] in ('STUDENTS', 'WOMAN'):
        word = row['word']
        end = i
        while end < len(rows) and rows[end]['item'] == 'letter' and rows[end]['word'] == word:
            end += 1
        assert ''.join(r['gloss'] for r in rows[i:end]) == word
        replacement = dict(row)
        replacement.update(item='sign', gloss='WOMEN' if word == 'WOMAN' else word,
                           filename='women_01.fbx' if word == 'WOMAN' else 'students_01.fbx', word='')
        result.append(replacement)
        replacements += 1
        i = end
    else:
        result.append(dict(row))
        i += 1

assert replacements == 3
for n, row in enumerate(result, 1):
    row['step'] = str(n)
with target.open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(result)
print(f'{len(rows)} original rows; {len(result)} updated rows; {replacements} word replaced')
