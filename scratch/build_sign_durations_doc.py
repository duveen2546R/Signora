from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt

lines = Path('scratch/csv_duration_data.txt').read_text(encoding='utf-8').splitlines()
d = Document()
for style in ('Normal', 'Title', 'Heading 1'):
    d.styles[style].font.name = 'Times New Roman'
d.styles['Normal'].font.size = Pt(10)
d.add_heading('CSV sign-by-sign timing breakdown', 0)
d.add_paragraph('Each line shows the selected canonical recording’s Sign interval, how many times that gloss occurs in the CSV, and their product. Times are seconds at normal speed. The actual sequence is in CSV step order; this table groups identical glosses to make the total easy to check.')
d.add_paragraph('Sign occurrences: 786.533 seconds. Letter occurrences: 197.967 seconds. Together: 984.500 seconds (16:24.5). Estimated transitions: 463 × 0.1 = 46.3 seconds. Current fingerspelling holds: 18.5 seconds. Estimated total: 1,049.3 seconds (17:29.3), excluding loading or user pauses.')
d.add_paragraph('Correction: the previous 17:13.8 figure for signing alone used an inconsistent selection among duplicate canonical recordings. This table follows the player’s newest-recording selection rule. Durations are rounded for display; totals use unrounded frame durations.')
for kind, title in [('sign', 'Signs'), ('letter', 'Fingerspelled letters')]:
    d.add_heading(title, level=1)
    t = d.add_table(rows=1, cols=4)
    t.style = 'Table Grid'
    for cell, value in zip(t.rows[0].cells, ['Gloss', 'Occurrences', 'Seconds each', 'Total seconds']): cell.text = value
    for line in lines:
        parts = line.split('\t')
        if len(parts) != 5 or parts[0] != kind: continue
        for cell, value in zip(t.add_row().cells, parts[1:]): cell.text = value
d.add_heading('How the seven-minute target compares', level=1)
d.add_paragraph('At 1×, estimated playback is 17:29.3. At 2×, motion and transitions take 515.4 seconds and holds remain 18.5 seconds: about 8:54. At 3×, the estimate is about 6:02. About 2.57× is needed to fit 420 seconds, excluding loading delays. Fast signing must be checked for readability.')
d.add_paragraph('This is a calculation from library frames, not a timed end-to-end playback. The selected Sign intervals may be automatically detected rather than manually reviewed. Loading, transitions, pauses, and playback speed can change the observed result.')
d.save('CSV_Sign_Duration_Detail.docx')
