"""Import new interpreter captures without replacing existing library recordings."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.db import SessionLocal
from app.models import Gloss
from sqlalchemy import select
from tools import import_trainer_vocabulary as importer

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'New_Interpreter_Signs'
REPORT = ROOT / 'docs' / 'new-interpreter-import-report.json'
importer.TRAINER_DIR = SOURCE
importer.ALIASES.update({'POSSESIVE': 'POSSESSIVE'})
importer.EXCLUDED_GLOSSES.update({'HI_VALIDATION', 'HI_VALIDATION_NEW'})

if REPORT.exists():
    raise SystemExit(f'Report already exists; refusing to overwrite: {REPORT}')

with SessionLocal() as session:
    existing = set(session.scalars(select(Gloss.name)))
    plan = importer.build_plan(existing)
    report = {'note': 'Automatic source selection and detected timestamps require human review. Existing glosses are not replaced.',
              'source': str(SOURCE), 'planned': len(plan), 'records': []}
    REPORT.write_text(json.dumps(report, indent=2), encoding='utf-8')
    for number, row in enumerate(plan, 1):
        try:
            result = importer.import_one(session, row)
        except Exception as exc:
            session.rollback()
            result = {**row, 'outcome': 'failed', 'error': str(exc)}
        report['records'].append(result)
        REPORT.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(f"{number}/{len(plan)} {row['gloss']} {result['outcome']} {result.get('error') or ''}", flush=True)
