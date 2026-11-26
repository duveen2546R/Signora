import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.core.db import SessionLocal
from app.services.subtitle_service import parse_subtitles, build_translation_units
from app.services.video_plan_service import create_plan, prepare_plan, serialize_plan

root = Path(__file__).resolve().parents[1]
lessons = json.loads((root / 'extension/subtitles/lessons.json').read_text(encoding='utf-8'))['lessons']
for lesson in lessons:
    text = (root / 'extension/subtitles' / lesson['file']).read_text(encoding='utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    blocks = re.split(r'\n\s*\n', text.strip())
    transformed = []
    for block in blocks:
        lines = block.split('\n')
        i = next(i for i, line in enumerate(lines) if '-->' in line)
        captions = [line for line in lines[i+1:] if line.strip()]
        transformed.append('\n'.join(lines[:i+1] + ([captions[-1]] if len(captions) > 1 else captions)))
    data = ('\n\n'.join(transformed) + '\n').encode()
    start = time.monotonic()
    with SessionLocal() as session:
        plan, reused = create_plan(session, lesson['videoId'], hashlib.sha256(data).hexdigest(), build_translation_units(parse_subtitles(lesson['file'], data)))
        if not reused:
            prepare_plan(plan.id)
        session.expire_all()
        result = serialize_plan(session.get(type(plan), plan.id), session)
        print(json.dumps({'lesson': lesson['lesson'], 'title': lesson['title'], 'video': lesson['videoId'], 'reused': reused, 'seconds': round(time.monotonic()-start, 1), 'status': result['status'], 'coverage': result['coverage'], 'lastSubtitleSeconds': max((u['endMs'] for u in result['units']), default=0)/1000, 'motionSeconds': sum((u['motionDurationMs'] or 0) for u in result['units'])/1000, 'unsupported': [{'text':u['text'], 'issues':u['issues']} for u in result['units'] if u['status'] in ('unsupported','motion-rejected')]}), flush=True)
