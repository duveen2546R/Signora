import sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, 'backend')
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import Gloss, SignClip
from app.services.compose_service import landmark_path, _raw
from app.ingest.segment import find_phases
from app.services.play_order_csv import parse_play_order

rows = parse_play_order(Path(r'C:\Users\HP\Downloads\lesson06-rules.play-order.csv').read_bytes())
with SessionLocal() as session:
    clips = session.scalars(select(SignClip).join(Gloss).where(SignClip.is_canonical.is_(True)).order_by(SignClip.created_at.desc(), SignClip.id.desc())).all()
    by_name = {}
    for clip in clips:
        by_name.setdefault(clip.gloss.name.casefold(), clip)
    counts = Counter((r.item, r.gloss) for r in rows if r.item in ('sign', 'letter'))
    totals = defaultdict(float)
    for (kind, gloss), count in sorted(counts.items()):
        clip = by_name[gloss.casefold()]
        track = _raw(str(landmark_path(clip)))
        phase = find_phases(track)
        duration = (phase.stroke_end - phase.stroke_start) / track.fps
        total = count * duration
        totals[kind] += total
        print(f'{kind}\t{gloss}\t{count}\t{duration:.3f}\t{total:.3f}')
    print('TOTALS', dict(totals), sum(totals.values()))
