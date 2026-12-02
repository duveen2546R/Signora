# ISL grammar for English-to-gloss production (text-to-gloss for a concatenative avatar)

Scope note: these notes are about Indian Sign Language (ISL). Most of the descriptive linguistics was
published under the name Indo-Pakistani Sign Language (IPSL); the same researchers treat ISL as the
Indian variety of IPSL (see Regional variation). ASL material is used only where clearly labelled, and
only for the question of how much non-manual markers matter.

Source quality: the strongest ISL/IPSL descriptive sources (Zeshan 2000 book; Zeshan 2003 grammar
outline; Sinha 2012 thesis / 2018 book; Aboh, Pfau & Zeshan 2005) were **not readable in full** in
this session (paywalled, 403 or 404). The cited rules below come mostly from (a) the Zeshan &
Palfreyman typology chapter (readable, ISL/IPSL examples), (b) two English-to-ISL machine
translation papers that state the rules they implement and give glossed examples (Dasgupta et al.
2008, corpus from the AYJNIHH ISL workbook; Ghosh & Mamidi 2022, who consulted ISLRTC signers), and
(c) NIOS school ISL course material (search snippets only; the chapter PDFs are scanned images).
Treat the MT-paper glosses as "engineer-level" ISL: plausible and partly expert-checked, not
Deaf-community-validated corpora.

## 1. Word order: SOV, verb-final, time and location first, topic–comment

### Takeaway
ISL is verb-final: all arguments precede the verb (SOV for transitive clauses), but the order among
the preverbal arguments is relatively free. Adjectives and numerals mostly follow the noun; adverbs
follow the verb in MT rule sets. Time-first and location-first ordering are widely assumed but I
found no readable primary source stating them for ISL (see Gaps).

### Cited Findings
- "Arguments of the verb are always preverbal (Sinha 2003)… the order among these arguments is
  relatively free" — excerpt of Sinha, *Indian Sign Language: A Linguistic Analysis of Its Grammar*
  (Gallaudet UP 2018), surfaced via search of the [JSTOR table of contents](https://www.jstor.org/stable/j.ctv2rcnfqg);
  book details at [Gallaudet University Press](https://gupress.gallaudet.edu/Books/I/Indian-Sign-Language).
  Clause structure and clause types are Chapter 5 (pp. 130–168) of that book.
- "ISL has essentially a Subject-Object-Verb word order"; English "I have a computer" → ISL
  "I COMPUTER HAVE" — [Dasgupta, Dandapat & Basu 2008, IJCNLP workshop](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Rule "VERB(root) → NOUN(obj)" becomes "[NOUN][VERB]" because "ISL follows SOV structure… we put
  all the nouns to the left of the verb": "He eats mangoes" → "HE MANGO EAT" — [Ghosh & Mamidi, ICON 2022](https://aclanthology.org/2022.icon-main.17).
- Adverbs come after the verb: "He ran quickly" → "HE RUN QUICKLY" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- Relative clauses follow the noun, like adjectives, and the main verb is final: "I saw the book
  which you bought" → "I BOOK YOU BUY SEE" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- An embedded clause precedes the main verb: "I know what he is talking about" → "I HE TALK_ABOUT
  KNOW" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- Intransitive and predicate-adjective clauses: subject precedes predicate, copula dropped:
  "The woman is deaf" → "WOMAN DEAF"; dummy subjects dropped: "It is raining outside" →
  "OUTSIDE RAINING" (note: location first) — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Comitative/companion before the verb, completive at the end: "I had dinner with Sita" →
  "I SITA WITH NIGHT FOOD FINISH" (also shows lexical substitution dinner → NIGHT FOOD) —
  [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Hindi and ISL "show the same word order" in most cases (reason the Hindi→ISL INGIT system needed
  little reordering) — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Zeshan's grammar outline covers "word classes… marking of basic syntactic relations… pronominal
  paradigm… possessive constructions… number marking… negatives, interrogatives, subordinate
  clauses, and discourse organization", and describes IPSL as unrelated to other known sign
  languages — abstract of [Zeshan 2003, *Sign Language Studies* 3(2):157–212](https://muse.jhu.edu/article/37893)
  (full text not accessed).
- Rule-based systems for ISL are typically built on dependency/constituency reordering into SOV:
  [Sharma, Sangal & Singh, NLPAI 2016](https://aclweb.org/anthology/W16-6319.pdf);
  [SJSU master's project (Jaison 2024)](https://scholarworks.sjsu.edu/etd_projects/1426) (search
  snippets only).

### Inferences
- The minimum reordering a text-to-gloss stage needs: move objects, complements and embedded
  clauses before the verb; keep the verb (plus any aspect/negation/question element) at the end;
  drop copula, articles and dummy "it/there". The project's current English-order output
  ("I NOT STUDENT") violates the most robust rule (negator after the predicate; see §2).
- Because "order among arguments is relatively free", an S-O-V rule is a safe default rather than the
  only grammatical order; a system does not need a fine-grained argument-ordering model.
- Hypothesis to verify: time expressions first (e.g. YESTERDAY I MARKET GO). The Dasgupta
  location-first example ("OUTSIDE RAINING") is consistent with a scene-setting-first order, but no
  readable source in this session states time-first for ISL.

### Gaps
- Unsourced: the common claim that ISL teaching puts time signs at the sentence start.
- No readable primary source on topic–comment marking (topic eyebrow raise) in ISL, nor an explicit
  ISL statement of "time first, then location, then participants, then verb". Sinha 2018 ch. 5 and
  Zeshan 2000 should be checked.
- No source on ditransitives or how directional verbs reorder arguments (see §5).

## 2. Negation

### Takeaway
Negation is clause-final in ISL/IPSL: the negative particle comes after the predicate ("I STUDENT
NOT", "HE DOCTOR NOT"). ISL has several negators with different meanings (plain NOT, contrastive
NO-NO, negative existential NOT-EXIST, negative imperative, DON'T-WANT), and a negative facial
expression/headshake accompanies the negation.

### Cited Findings
- Clause-final negative particles are pervasive across sign languages regardless of the surrounding
  spoken language's word order; all known sign languages have more than one negating particle —
  [Zeshan & Palfreyman, "Typology of sign languages", Cambridge Handbook of Linguistic Typology](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- IPSL examples (from Zeshan 2014) showing particle choice changes meaning, all clause-final:
  "PROBLEM NOT" = basic clause negation; "PROBLEM NO-NO" = contrastive negation (refuting a previous
  or implied claim); a negative-imperative particle = warning not to create a problem;
  "PROBLEM NOT-EXIST" = negative existential ("there is no problem") — [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- "He is not a doctor" → "HE DOCTOR NOT"; implemented as moving the negative word to the end of the
  sentence — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- "I am not late" → "I {LATE + NOT}", where the braces mark a parallel non-manual component on LATE;
  "for negative sentences, a negation mark is used after the verb" — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- NIOS ISL course: 'NOT' goes at the end of the sentence (examples place it after the verb); the
  module lists DON'T WANT, NO / DON'T and NOT as negation forms, and says the sign NOT and the
  negative facial expression are both important — [NIOS ISL course, Ch 10](https://www.nios.ac.in/media/documents/230-ISL/Ch-10.pdf)
  (via search snippets; PDF is scanned images and was not machine-readable).
- Non-manual negation (head movements, facial expression) and independent negative particles are the
  two negation strategies; particles are the dominant manual strategy — [Zeshan 2004, "Hand, head
  and face: negative constructions in sign languages"](https://pure.mpg.de/pubman/item/item_58368_2/component/file_58369/Zeshan_2004_hand.pdf)
  (search-result summary only; full text not read). Regional variation in IPSL negatives is the topic of a chapter in Zeshan (ed.)
  *Interrogative and Negative Constructions in Sign Languages* (2006) (title only seen).

### Inferences
- Correct target for the project's example "I'm not a student": **I STUDENT NOT** (with a headshake
  over at least NOT, ideally over STUDENT NOT). By direct analogy with "He is not a doctor → HE
  DOCTOR NOT" and "I am not late → I LATE NOT".
- "We don't put an a in front" → roughly **WE FRONT A(fingerspelled) PUT NOT** (verb final, NOT after
  verb). "Don't do X" (imperative) should use the negative-imperative/DON'T sign, not NOT;
  "there is no X / I don't have X" should use NOT-EXIST / NOT-HAVE rather than NOT. A text-to-gloss
  rule should therefore map English negation by construction type (copular/verbal → NOT; existential
  or possession → NOT-EXIST; imperative → DON'T; refutation → NO-NO; "never" → NEVER/NOT +
  time), not by the single word "not".
- Since the library holds citation-form signs, one recorded NOT is achievable; the headshake that
  should spread over the predicate cannot be produced by concatenation unless the avatar's head/face
  is animated separately.

### Gaps
- Exact ISL forms and labels for NEVER, NOT-HAVE and the imperative negator were not verified from a
  readable source; Zeshan 2000 and the ISLRTC dictionary should be consulted.
- Whether ISL allows negation by headshake alone (without the manual NOT) — reported for ASL
  (see §6) — was not confirmed for ISL.

## 3. Questions

### Takeaway
WH-signs go at the end of the clause in ISL/IPSL ("YOUR BIRTHDAY TIME QUESTION"). IPSL has a
general/generic question sign (related to the indefinite sign and identical to a pan-Indian hand
gesture) that can stand in for many WH-words. Yes/no questions keep statement order and are marked
non-manually (brow raise / question face), which concatenated citation signs cannot express.

### Cited Findings
- Several sign languages only allow clause-final question words; "this is the case, for instance, in
  Indo-Pakistani Sign Language (Zeshan 2006c)" — [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- "The generic interrogative in IPSL, which is related to the general indefinite sign, is identical
  to a pan-Indian hand gesture", and questioning facial expressions are parallel to hearing
  gesturers' — [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- Polar (yes/no) questions in sign languages do not use subject–verb inversion; they are marked
  non-manually — [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- "WH-interrogative markers… always occur at the end of the sentence": "When is your birthday?" →
  "YOUR BIRTHDAY TIME+QUESTION"; yes/no: "Is the man deaf?" → "MAN {DEAF} yes-no" (non-manual yes/no
  marker over DEAF) — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- WH-word moved to sentence end; "Did you do your homework?" → "YOU HOMEWORK DO WHAT" (a WH sign used
  as a general question marker); negative WH-question: ISLRTC expert signers put the negator before
  the WH-word: "Who will not go with me?" → "I WITH GO NOT WHO" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- NIOS ISL course: "sign the question word (where, who, when etc.) at the end of the sentence";
  yes/no questions rely on facial expression; "WHAT TIME" = TIME + QUESTION —
  [NIOS ISL course, Ch 10](https://www.nios.ac.in/media/documents/230-ISL/Ch-10.pdf) (search snippets).
- Aboh, Pfau & Zeshan (2005), "When a wh-word is not a wh-word: the case of Indian Sign Language"
  (Yearbook of South Asian Languages and Linguistics, 11–43), is the key analysis of the clause-final
  question sign — [MPI record](https://www.mpi.nl/publications/item_57493) (full text not accessed).
  Earlier work found wh-signs consistently clause-final; Kulshreshtha found that emotional state
  (anger, surprise, excitement) can lead signers to double the wh-sign at clause-initial and final
  position — [Kulshreshtha, Hamburg conference abstract](https://www.idgs.uni-hamburg.de/forschung/tagungen/expressing-emotions-in-sign-languages/programm/programm-pdfs/kulshreshtha---the-effect-of-emotional-state-on-the-position-of-wh.pdf);
  journal version [Sign Language & Linguistics](https://www.jbe-platform.com/content/journals/10.1075/sll.00096.kul).
- Question-word paradigms vary across sign languages, while question non-manuals are more similar
  across sign languages — [Zeshan 2004, interrogatives](https://pure.mpg.de/pubman/item/item_58963_3/component/file_58964/Zeshan_2004_interrogative.pdf) (search snippet; PDF returned 403).

### Inferences
- Default rule: WH-word(s) to clause-final position; negation precedes the WH-sign when both occur
  (single ISLRTC-informed data point). Where a specific WH sign is missing from the library, the
  generic question sign is a grammatical fallback.
- Yes/no questions: in a concatenative system without facial animation, a statement and a yes/no
  question are **identical** strings ("MAN DEAF"). Appending the generic question sign at the end is
  a manual workaround (ISL permits a clause-final question sign, and Ghosh & Mamidi's "YOU HOMEWORK
  DO WHAT" does this) — but whether Deaf viewers accept it for polar questions is unverified.
- Sources disagree in notation: Dasgupta marks yes/no purely non-manually; Ghosh & Mamidi add a
  manual WHAT. The latter may reflect the generic interrogative sign rather than literal "what".

### Gaps
- No readable source with Deaf-validated ISL forms for each WH-sign or for the generic question sign
  (its handshape/movement); no measured intelligibility of "statement + generic question sign" as a
  yes/no-question substitute.

## 4. Copula, articles, plurals, pronouns, possessives, tense/aspect

### Takeaway
No copula and no articles; plural by reduplication or by numeral/quantifier after the noun;
pronouns are pointing signs; tense is not inflected — time is given by time adverbs and a completive
(FINISH-type) sign at the end of the clause.

### Cited Findings
- "Since ISL does not have any articles or conjunctions, they are removed from the generated output";
  "The woman is deaf" → "WOMAN DEAF" (no copula) — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
  (Note: the "no conjunctions" claim is disputed in practice — Ghosh & Mamidi keep some function
  words, and their stop-word list was built from expert signers' translations, "not all stop-words in
  English are removed" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).)
- Plurality: "Numbers are handled in two ways in ISL: (a) Reduplication: repeat the noun to signal
  plurality (b) Numbers follow the noun"; "He has three sons" → "HE SON THREE HAVE" —
  [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- Adjectives follow the noun: "He has a blue book" → "HE BOOK BLUE HAVE" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17);
  "The beautiful girl is playing" → "GIRL BEAUTIFUL PLAY", **but** colour adjectives precede the noun:
  "I see a black cat" → "I BLACK CAT SEE" — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
  **Sources disagree** on colour adjectives (Ghosh & Mamidi: BOOK BLUE; Dasgupta: BLACK CAT).
- IPSL numerals use a "digital" system: 275 is signed TWO SEVEN FIVE; numerals 6–9 vary regionally —
  [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- Pronouns: all known sign languages use index-finger pointing for person reference —
  [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf);
  ISL signs ME and YOU have fixed places of articulation — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Tense/aspect: completive FINISH at clause end in "I SITA WITH NIGHT FOOD FINISH" ("I had dinner with
  Sita") — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
  Ghosh & Mamidi instead keep the English auxiliary before the verb ("He was eating" → "HE WAS
  EATING") — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17); this conflicts with
  the no-inflection/time-adverb account and looks like an engineering artefact, not ISL grammar.
- Time expressions: NIOS describes ISL time signs built by combining a number with a time unit (e.g.
  number + YEAR) — [NIOS ISL course, Ch 9](https://www.nios.ac.in/media/documents/230-ISL/Ch-9.pdf) (search snippet).
- For comparison only (ASL): pre-verbal FINISH marks perfect, post-verbal FINISH perfective
  (Fischer & Gough 1999), cited in [Palfreyman 2013](https://core.ac.uk/download/41884873.pdf) (snippet).

### Inferences
- Gloss rules: drop a/an/the and forms of "be"; English past tense → (time adverb if present at
  clause start) + verb + FINISH at end when completion matters; future → time adverb (TOMORROW /
  LATER) or a WILL/FUTURE sign at start (form unverified); plural -s → numeral/MANY after the noun,
  or repeat the noun sign (repetition is reproducible by concatenation).
- Possessives: Zeshan's outline covers possessive constructions (abstract only); the form is a gap.

### Gaps
- Unsourced recollection to verify: IPSL marks possession with a dedicated possessive sign (often
  glossed POSS) after the possessor.
- Readable primary description of ISL possessive, the exact completive sign (often glossed FINISH /
  HO-GAYA in teaching material — unverified), and future marking. Zeshan 2000 and Sinha 2018 needed.

## 5. Conjunctions, conditionals, "because", comparison, directional verbs, and meta-linguistic content

### Takeaway
Little readable ISL-specific material: sources say ISL largely lacks English-style conjunctions;
clauses are juxtaposed in temporal order with the conditional/causal relation shown by non-manuals or
a sign. Directional (agreement) verbs and classifier constructions are the biggest sources of MT error
and cannot be produced by concatenating citation forms. For talking about English letters/words,
ISL uses its two-handed manual alphabet (fingerspelling).

### Cited Findings
- Clauses in a multi-clause sentence "will be processed in order" — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- ISL discourse markers occur clause-final ("it's over, what else we can do?") or clause-initial
  ("well, I have nothing to say"); the head nod non-manual occurs only clause-finally after the last
  manual sign — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Directional verbs: "I help you" → "HELP + <hand movement from I to YOU>"; classifier constructions,
  e.g. "Put the cup on the table" uses a cup-shaped hand moving to show "put" —
  [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- 7% of their errors came from directional verbs and ~4% from compound sentences (accuracy 89.4%
  overall on 208 workbook sentences, 96.4% without directional verbs); "representing ISL signs by
  pre-recorded video will result in loss of information related to discourse, classifier predicate,
  and directionality of sign" — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- The ISL manual alphabet is two-handed (unlike ASL's one-handed alphabet); ISL fingerspelling is
  "severely under-resourced" — [Continuous Fingerspelling Dataset for ISL, WSLP 2025](https://aclanthology.org/2025.wslp-main.6);
  [Mendeley ISL alphabet dataset](https://data.mendeley.com/datasets/7tsw22y96w).
- Out-of-vocabulary words: fingerspelling is the fallback, "but that approach does not give accurate
  results always"; synonym substitution via WordNet otherwise (e.g. "say" wrongly became the noun
  STATE) — [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).

### Inferences
- Meta-linguistic content (the project's "we put an s… we don't put an a in front"): the letters and
  English words being discussed must be **fingerspelled**, not looked up as content signs; a gloss
  layer should mark them, e.g. `fs-S`, `fs-A`, and the word "front" here is spatial (before the
  word), so a plausible ISL rendering is WORD FRONT fs-A PUT NOT. An avatar-only rendering of
  letter-level content will probably need on-screen text alongside. (Inference; no ISL source on
  meta-linguistic signing found.)
- Conditionals ("if"), "because" and comparison: with no readable ISL source, the conservative gloss
  choice is clause order (condition/cause clause first) plus whatever IF / WHY / BECAUSE sign exists
  in the ISLRTC dictionary — a hypothesis to check with Deaf signers.

### Gaps
- Unsourced and to verify: that Indian Deaf teachers of English write or point to the English word
  when discussing it; that ISL conditionals are marked by condition-first order plus brow raise
  (true of many sign languages, not confirmed for ISL here).
- No readable ISL source on conditionals, causal clauses, comparatives, or on quoting English words.
  Zeshan 2003 lists "subordinate clauses" among its topics (abstract) — needs the full text.

## 6. Non-manual markers: which are obligatory and what is lost without them

### Takeaway
Non-manuals carry grammar in ISL: yes/no questions are marked only non-manually, negation is
accompanied by a negative face/headshake, and the head-nod discourse marker is clause-final. A
concatenation of citation signs with a neutral face therefore loses the statement/question
distinction outright and weakens negation. ISL-specific comprehension measurements were not found;
ASL avatar studies show facial movement is a recurring complaint and a comprehension factor.

### Cited Findings
- ISL signs combine manual and non-manual components (facial expression, eye gaze, head/body posture);
  some signs are non-manual only, e.g. YES is a head nod — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- NIOS ISL course (co-authored with ISLRTC staff): manual and non-manual components together make a
  sign meaningful — [NIOS Practical 3.3](https://www.nios.ac.in/media/documents/230-ISL/Practical-3.3.pdf) (snippet).
- Non-manual behaviours are relevant to the grammar of most clause types across sign languages,
  including negation; question faces in IPSL parallel those of hearing Indian gesturers —
  [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- ASL (comparison only): a statement becomes a yes/no question solely by a raised-brow, head-forward
  face; negation is a headshake with furrowed brows over the verb phrase, and "the word NOT is
  actually optional, but the facial expression" is required; WH-questions require a WH face; these
  must be time-coordinated with specific manual signs and are "crucial for the interpretation of
  signed sentences and acceptance of this technology" — [Kacorri & Huenerfauth, HCII 2015](https://terpconnect.umd.edu/~hernisa/pub/2015-uahci-kacorri-huenerfauth.pdf).
- Lack of facial/body expression is a recurring complaint in signing-avatar user studies, and adding
  emotional facial expression to a human-looking avatar improved native signers' comprehension in a
  study by Smith and Nolan — reported in search snippets from [Frontiers in Psychology 2022](https://www.frontiersin.org/articles/10.3389/fpsyg.2022.730917)
  and [Kacorri & Huenerfauth 2015](https://terpconnect.umd.edu/~hernisa/pub/2015-uahci-kacorri-huenerfauth.pdf)
  (which snippet came from which paper was not verified; both are ASL/BSL-context, not ISL);
  2025 DGS avatar evaluation recommends improving mouthing and facial animation —
  [arXiv 2508.05358](https://arxiv.org/pdf/2508.05358) (both via search snippets).

### Inferences
- Obligatory for intelligibility (priority order for this project): (1) yes/no-question face (else
  questions read as statements); (2) WH-question face (partly redundant with clause-final WH sign);
  (3) negative headshake (partly redundant with manual NOT, which ISL sources always include);
  (4) topic/conditional brow raise (marks clause boundaries in "if"/topic sentences).
  Mouthing is used in ISL too but was not covered by any source read here.
- Because the project's avatar plays motion-captured citation signs: facial non-manuals (brow raise,
  question face, furrowed brows) are not captured by the suit at all; head movement may be present
  in a capture, but only within that one sign's clip. A headshake or brow raise that must span
  several concatenated signs cannot come from per-sign clips, so it needs a separate head/face
  layer timed over the phrase. (CLAUDE.md's "head, neck and individual fingers are not tracked"
  refers to the validation pipeline's angles, not to what the Rokoko captures contain.)

### Gaps
- No ISL-specific study quantifying comprehension loss without non-manuals; no ISL avatar
  evaluation found.

## 7. English → ISL gloss example pairs (from sources)

| # | English | ISL gloss | Source |
|---|---|---|---|
| 1 | He eats mangoes | HE MANGO EAT | [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17) |
| 2 | He ran quickly | HE RUN QUICKLY | same |
| 3 | He has a blue book | HE BOOK BLUE HAVE | same |
| 4 | He has three sons | HE SON THREE HAVE | same |
| 5 | I saw the book which you bought | I BOOK YOU BUY SEE | same |
| 6 | I know what he is talking about | I HE TALK_ABOUT KNOW | same |
| 7 | Did you do your homework? | YOU HOMEWORK DO WHAT | same |
| 8 | He is not a doctor | HE DOCTOR NOT | same |
| 9 | Who will not go with me? | I WITH GO NOT WHO (ISLRTC signers) | same |
| 10 | A woman sells newspapers | WOMAN PAPER SELL (after synonym substitution) | same |
| 11 | I had dinner with Sita | I SITA WITH NIGHT FOOD FINISH | [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf) |
| 12 | I have a computer | I COMPUTER HAVE | same |
| 13 | I help you | HELP (moving from I-locus to YOU-locus) | same |
| 14 | The woman is deaf | WOMAN DEAF | same |
| 15 | It is raining outside | OUTSIDE RAINING | same |
| 16 | I am not late | I {LATE + NOT} (non-manual on LATE) | same |
| 17 | The beautiful girl is playing | GIRL BEAUTIFUL PLAY | same |
| 18 | I see a black cat | I BLACK CAT SEE | same |
| 19 | When is your birthday? | YOUR BIRTHDAY TIME+QUESTION | same |
| 20 | Is the man deaf? | MAN {DEAF}yes-no (question face) | same |
| 21 | (paraphrase) "It's not a problem" / "There is no problem" | PROBLEM NOT (basic) / PROBLEM NOT-EXIST (negative existential) | [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf) (glosses and meanings only; English wording mine) |
| 22 | (paraphrase) "No, it is NOT a problem" (refuting) | PROBLEM NO-NO (contrastive) | same |
| 23 | 275 | TWO SEVEN FIVE | same |

Inferred (not from a source; derived from the rules above): "I'm not a student" → I STUDENT NOT
(headshake); "We put an s and we don't put an a in front" → WE fs-S PUT; FRONT fs-A PUT NOT (or
WORD FRONT fs-A PUT NOT), headshake on the second clause.

### Gaps
- None of the example sets is from a Deaf-annotated ISL corpus; Dasgupta's sentences come from the
  AYJNIHH introductory ISL workbook (better provenance), Ghosh & Mamidi's are rule outputs, one
  checked with ISLRTC signers. The 95.8% "accuracy" Ghosh & Mamidi report was manual evaluation on
  741 simple-Wikipedia sentences, evaluator background not stated.

## 8. Regional variation and ISLRTC resources

### Takeaway
ISL grammar is described as largely uniform across India with lexical (sign-form) variation, e.g.
numerals 6–9; ISLRTC's dictionary is the standard lexicon (10,000 terms in its 3rd edition, 2021).
No ISLRTC-published grammar was found.

### Cited Findings
- Vasishta, Woodward & De Santis (1980) found ISL in different parts of India "almost identical in its
  structure, with differentiation in signs" — as cited by [Ghosh & Mamidi 2022](https://aclanthology.org/2022.icon-main.17).
- IPSL is used with lexical variation but shared grammar across southern/central Pakistan and
  north-western India; the extent of regional varieties elsewhere in India is not well documented —
  [book chapter on Indo-Pakistani Sign Language, Taylor & Francis](https://www.taylorfrancis.com/books/9781135632960/chapters/10.4324/9781410607447-14)
  (search snippet; author not confirmed, probably Zeshan).
- IPSL numerals 6–9 vary regionally, but all varieties use the same digital construction —
  [Zeshan & Palfreyman](https://knowledge.lancashire.ac.uk/id/eprint/14271/1/11.2%20PalfreymanN.pdf).
- ISLRTC dictionary: 1st edition 2018 with ~3,000 terms; 3rd edition inaugurated February 2021 with
  10,000 terms across everyday, legal, academic, technical and medical categories —
  [Outlook India](https://outlookindia.com/national/from-just-3-000-to-10-000-words-now-indian-sign-language-dictionary-grows-to-help-hearing-impaired-news-322677);
  [Hindustan Times via PressReader](https://www.pressreader.com/india/hindustan-times-st-noida/20210219/282140704088781).
  Ghosh & Mamidi also cite "only 10000 words in the ISL dictionary" — [ICON 2022](https://aclanthology.org/2022.icon-main.17).
- NIOS offers a secondary-level ISL course whose practical manual lists an ISLRTC author —
  [NIOS Practical Manual ISL](https://www.nios.ac.in/media/documents/230-ISL/Practical-Manual-ISL.pdf).
- Regional variation in IPSL question words and negatives is the subject of a chapter in Zeshan (ed.)
  2006, *Interrogative and Negative Constructions in Sign Languages* (title seen in search only).

### Inferences
- Grammar rules (verb-final, clause-final NOT and WH) can be applied nationally; the sign library
  should record which regional variant each captured sign is (e.g. Delhi vs Mumbai) so the avatar
  does not mix variants in one sentence.

### Gaps
- No ISLRTC grammar publication or ISLRTC statement of grammar rules was found online; ISLRTC staff
  were consulted informally by Ghosh & Mamidi only. No documentation of Delhi/Mumbai/Kolkata/Chennai
  grammatical (as opposed to lexical) differences was found.

## 9. Which rules cannot be expressed by concatenating citation-form signs

### Takeaway
Word order, particle placement and lexical choice can be fixed in text-to-gloss; non-manual
grammar, directional verbs, classifiers and spatial reference cannot be produced from a sequence of
isolated citation clips.

### Cited Findings
- "Representing ISL signs by pre-recorded video will result in loss of information related to
  discourse, classifier predicate, and directionality of sign"; directional verbs caused 7% of errors
  — [Dasgupta et al. 2008](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf).
- Yes/no questions are marked non-manually ("MAN {DEAF}yes-no") — same source; see §3 and §6.

### Inferences
- **Expressible by reordering and lexical choice** (implement in text-to-gloss): verb-final SOV;
  dropping copula/articles/dummy subjects; adjective and numeral after noun; clause-final NOT (with
  the right negator type); clause-final WH-sign (negator before WH); completive FINISH and time
  adverbs instead of tense; plural by numeral/MANY or noun repetition; fingerspelling of letters,
  names and out-of-vocabulary words; lexical substitutions (dinner → NIGHT FOOD).
- **Not expressible by concatenation** (needs separate animation or is lost): yes/no question marking
  (only non-manual), negative headshake spreading over the predicate, topic/conditional brow raise,
  directional (agreement) verbs that move between referent loci (HELP from I to YOU), classifier
  predicates (put the cup on the table), spatial reference set up by pointing to loci, mouthing,
  and prosodic clause boundaries.

### Gaps
- No ISL study measuring how intelligible concatenated citation signs (with correct ISL order but
  no non-manuals) are to Deaf viewers; this would need a small user test with ISL signers.
