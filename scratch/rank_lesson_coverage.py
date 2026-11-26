import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'backend'))
from app.core.db import SessionLocal
from app.services.subtitle_service import parse_subtitles, build_translation_units
from app.services.video_plan_service import resolve_caption

lessons = json.loads((root / 'extension/subtitles/lessons.json').read_text(encoding='utf-8'))['lessons']
with SessionLocal() as session:
    for lesson in lessons:
        text = (root / 'extension/subtitles' / lesson['file']).read_text(encoding='utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
        transformed = []
        for block in re.split(r'\n\s*\n', text.strip()):
            lines = block.split('\n')
            i = next(i for i, line in enumerate(lines) if '-->' in line)
            captions = [line for line in lines[i+1:] if line.strip()]
            transformed.append('\n'.join(lines[:i+1] + ([captions[-1]] if len(captions) > 1 else captions)))
        units = build_translation_units(parse_subtitles(lesson['file'], ('\n\n'.join(transformed)+'\n').encode()))
        results = [resolve_caption(session, u.text, preserve_articles=lesson['videoId']=='iJt12OE3c7k') for u in units]
        items = [item for result in results for item in result.items]
        print(json.dumps({'index':lesson['playlistIndex'],'title':lesson['title'],'id':lesson['videoId'],'units':len(units),'resolvable':sum(r.status in ('ready','literal-preview') for r in results),'unsupported':sum(r.status=='unsupported' for r in results),'direct':sum(not i.fingerspelled for i in items),'letters':sum(i.fingerspelled for i in items)}), flush=True)
