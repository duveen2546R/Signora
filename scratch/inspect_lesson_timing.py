import gzip
import json
import sqlite3
from pathlib import Path

root = Path(__file__).resolve().parents[1]
db = sqlite3.connect(f'file:{(root / "backend/data/signsure.db").as_posix()}?mode=ro', uri=True, timeout=3)
db.row_factory = sqlite3.Row
plan = db.execute('SELECT * FROM video_plans WHERE youtube_video_id=? AND status=? ORDER BY created_at DESC LIMIT 1', ('iJt12OE3c7k', 'ready')).fetchone()
print('PLAN', {k: plan[k] for k in ('id','created_at','policy_version','coverage')}, flush=True)
units = db.execute('SELECT * FROM video_plan_units WHERE plan_id=? ORDER BY ordinal', (plan['id'],)).fetchall()
for unit in units:
    path = Path(unit['motion_path'] or '')
    if not path.is_file():
        continue
    data = json.loads(gzip.decompress(path.read_bytes()))
    fingerspelled = json.loads(unit['fingerspelled_words'] or '[]')
    segments = data.get('segments', [])
    if fingerspelled and len(segments) > 2:
        print('UNIT', unit['ordinal'], unit['start_ms'], unit['end_ms'], unit['source_text'], 'spelled', fingerspelled, 'fps', data['fps'], 'frames', data['frameCount'], 'segments', segments[:30], flush=True)
        if unit['ordinal'] > 7:
            break
