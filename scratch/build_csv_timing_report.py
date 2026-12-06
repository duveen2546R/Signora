from docx import Document
from docx.shared import Inches, Pt

d = Document()
s = d.sections[0]
s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Inches(1)
for name in ('Normal', 'Title', 'Heading 1'):
    d.styles[name].font.name = 'Times New Roman'
d.styles['Normal'].font.size = Pt(12)
d.add_heading('Why the CSV avatar sequence takes longer', 0)
d.add_paragraph('Lesson: Learn Subject Pronouns + Not | Basic English Grammar Course')
d.add_paragraph('Estimated avatar time at normal speed: about 18 minutes 19 seconds, plus any preparation or loading delays. This is a calculation from the current library and code, not a timed end-to-end recording.')
d.add_heading('Where the time goes', level=1)
t = d.add_table(rows=1, cols=3)
t.style = 'Table Grid'
for c, value in zip(t.rows[0].cells, ('Component', 'Calculation', 'Time')): c.text = value
for row in [
    ('Recorded signing', '351 sign occurrences + 113 letter occurrences', '17:13.8'),
    ('Transitions', '463 joins × 0.10 seconds', '0:46.3'),
    ('Fingerspelling holds', 'Current CSV plan holds, 0.5 seconds each', '0:18.5'),
    ('Estimated total', '1,033.8 + 46.3 + 18.5 seconds', '18:18.6'),
]:
    for c, value in zip(t.add_row().cells, row): c.text = value
d.add_heading('Why this exceeds the video length', level=1)
d.add_paragraph('The CSV is a sequence of 464 separate sign and letter animations, not a set of instructions to fit those animations inside each subtitle window. Each occurrence contributes its own recorded signing duration, including repeated words and letters. The measured sign portions average about 2.23 seconds per occurrence. Fingerspelled words require multiple letter animations, and each word is separated by holds.')
d.add_paragraph('The CSV subtitle timeline runs from 00:00:00.053 to 00:04:53.059. Those timestamps identify the source dialogue; they do not shorten the recorded motions. In Play together mode the avatar can fall behind and continue after the video ends.')
d.add_heading('What changing speed means', level=1)
d.add_paragraph('The current player scales the signing motions and transitions with the chosen speed but keeps fingerspelling holds at 0.5 seconds. Using the estimate above, 2× would take about 9:19; 3× about 6:19. A seven-minute target requires roughly 2.69×. These are theoretical playback times and exclude loading delays. Faster movement may reduce readability and should be reviewed with an interpreter and students.')
d.add_heading('How this estimate was obtained', level=1)
d.add_paragraph('The CSV contains 502 ordered rows: 351 signs, 113 letters, 35 pause-word rows and 3 pause-phrase rows. Each sign or letter was matched by gloss to a canonical library recording. For each occurrence, the duration of the selected Sign interval was calculated from its frame count and frame rate, then summed. The current composition adds a 0.10-second transition between consecutive sign or letter occurrences, including across chunks. The current CSV unit builder calculates 18.5 seconds of holds around fingerspelled words.')
d.add_paragraph('Actual time can differ due to buffering, user pauses, playback implementation and timing of completion events. This estimate does not establish that the avatar can play the entire sequence correctly or that accelerated signs are understandable. An end-to-end timed test is needed to confirm both.')
d.save('CSV_Avatar_Timing_Breakdown.docx')
