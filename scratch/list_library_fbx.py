from pathlib import Path
import sqlite3

root = Path(__file__).resolve().parents[1]
database = sqlite3.connect(f'file:{(root / "backend/data/signsure.db").as_posix()}?mode=ro', uri=True)
rows = database.execute('''SELECT g.name, c.source_csv FROM sign_clips c
    JOIN glosses g ON g.id = c.gloss_id WHERE c.is_canonical = 1
    ORDER BY g.name COLLATE NOCASE, c.take''').fetchall()
fbx = [(name, source) for name, source in rows if source.lower().endswith('.fbx')]
destination = root / 'Library_FBX_Signs_and_Filenames.txt'
if destination.exists():
    raise SystemExit(f'Refusing to overwrite existing file: {destination}')
lines = [f'{name} - {Path(source).name}' for name, source in fbx]
destination.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(f'{len(fbx)} files listed in {destination}')
