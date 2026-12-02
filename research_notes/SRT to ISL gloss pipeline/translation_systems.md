# English text to sign-language gloss translation systems (priority: ISL, LLMs constrained to a fixed sign vocabulary)

Research date: 2026-12-01. About 20 searches and fetches. Several PDFs (ACL Anthology ICON 2022, LREC 2026 papers, preprints.org) could not be read as text, so some details come from abstracts or search snippets only; this is marked where it applies.

## Rule-based English to ISL systems: rules and evaluation

### Takeaway
English-to-ISL work from 2008 to 2022 is almost all rule-based. The pipeline parses the sentence, reorders it to ISL order (SOV, question word last), drops articles, auxiliaries and copulas, lemmatises, looks each word up in a dictionary (often with synonyms), and fingerspells anything missing. The output is usually HamNoSys/SiGML for a JASigning-style avatar. Evaluation is weak: small private test sets, self-reported BLEU, and 1–5 rating scales. There is no shared benchmark and no rigorous human comprehension protocol.

### Cited Findings
- Ghosh & Mamidi, "English To Indian Sign Language: Rule-Based Translation System Along With Multi-Word Expressions and Synonym Substitution" (ICON 2022, pp. 123–127). The authors formulate fundamental ISL rules and sub-rules, identify the structure of the source text, and transfer it to ISL gloss. They present multi-word-expression detection and synonym substitution as innovations for ISL's limited vocabulary. The abstract reports no dataset size and no evaluation numbers. — [ACL Anthology](https://aclanthology.org/2022.icon-main.17)
- The same work argues that rule-based MT is the right choice because ISL is low-resource with little published content (search-snippet summary). — [ACL Anthology PDF](https://aclanthology.org/2022.icon-main.17.pdf)
- Sugandhi, Kumar & Kaur, "Sign Language Generation System Based on Indian Sign Language Grammar" (ACM TALLIP 19(4), 2020). The pipeline is an ISL parser, HamNoSys, SiGML and a 3D avatar. Reported results: average accuracy scores of 4.2 for English words and 3.8 for sentences on a 1–5 scale, and a BLEU "accuracy" of 0.95. All figures are self-reported in the abstract, and the test-set size is not given there. — [Crossref record](https://api.crossref.org/works/10.1145%2F3384202)
- A related English→ISL HamNoSys/SiGML system describes a dictionary of 5,370 words including synonyms, with words lacking a SiGML entry fingerspelled. Its evaluation is qualitative. Source is a search snippet only; the full paper was not read. — [core.ac.uk](https://core.ac.uk/download/301313221.pdf)
- Dasgupta & Basu (IJCNLP 2008): an early English→ISL prototype that uses grammar transfer. A later survey (snippet) reports 89.4% lexical conversion accuracy on 208 sentences. — [ACL Anthology / MT archive](https://aclanthology.org/www.mt-archive.info/IJCNLP-2008-Dasgupta.pdf)
- Goyal & Goyal (2016, W16-6319): Stanford-parser parse, then ISL reordering rules, then word elimination, then lemmatisation. No evaluation numbers were found; the PDF fetch failed. — [ACL Anthology](https://aclweb.org/anthology/W16-6319.pdf)
- Sharma, Sangal & Singh (2016): phrase-structure parse, then ISL reordering rules. Prototype, with no metrics in the snippets. — [IIIT thesis / related](https://cdn.iiit.ac.in/cdn/web2py.iiit.ac.in/research_centres/publications/download/mastersthesis.pdf.bb00c15d3652ab5c.416268696779616e5f546865736973202d2d206d61696e2e706466.pdf)
- A survey snippet reports 60% correct, 21% semantic-error and 19% incomprehensible output across more than 250 phrases for an unidentified English→ISL system. It could not be attributed reliably, so do not cite it as a specific system's result. — [SCU project report](https://www.cse.scu.edu/~m1wang/projects/NLP_English2IndianSignLanuguage_18w.pdf)
- The rule-based baseline of a deployed ASL system (Alexa, Appendix B) shows the same recipe in its minimal form: uppercase, tokenise, POS-tag, drop unwanted POS, lemmatise, rejoin. — [arXiv 2410.14026](https://arxiv.org/html/2410.14026v1)

### Inferences
- The common rule set for ISL is:
  - SOV reordering
  - WH-word moved to the end of the sentence
  - negation sign after the verb
  - articles, "be"/auxiliaries and most prepositions dropped
  - lemmatised verbs, with tense marked by a time sign (e.g. PAST/FUTURE/time adverb) at the start rather than by inflection
  - synonym lookup, then fingerspelling as the last resort

  It can be implemented in a day with spaCy (dependency parse plus lemma). The specific rules above are generic ISL-grammar knowledge implied by these papers; the individual papers' rule lists could not be read in full text.
- The 0.95 BLEU reported by Sugandhi et al. is not credible as a comparable MT metric. It is almost certainly sentence-level on a tiny in-domain set. Do not quote it as evidence that rule-based systems are near-perfect.

### Gaps
- The full rule lists and test sets of Ghosh & Mamidi 2022 and Goyal & Goyal 2016: the PDFs did not extract.
- INGIT (Kar et al., Hindi→ISL, railway-domain FCG grammar) was not verified in this session.
- No English→ISL system found reports a Deaf-user comprehension study with a proper protocol.

## Neural text-to-gloss and datasets (ISL, PHOENIX-2014T); why gloss is lossy

### Takeaway
No ISL dataset found here is a large English-sentence→ISL-gloss parallel corpus suitable for training an NMT text-to-gloss model. ISL resources are mostly isolated-sign recognition sets (INCLUDE, CISLR) or video↔English sentence sets (iSign, ISL-CSLTR). Neural text-to-gloss numbers come mainly from German PHOENIX-2014T, which is a small, weather-only domain, and from ASL corpora. Even there, BLEU on gloss is modest.

### Cited Findings
- **iSign** (Joshi et al., ACL Findings 2024) is a benchmark for ISL processing with SignVideo2Text, SignPose2Text, Text2Pose, word prediction and sign-semantics tasks. Data and baselines are at exploration-lab.github.io/iSign. It is evaluated with BLEU, METEOR and ROUGE-L, and the authors acknowledge limits caused by ISL grammar. — [arXiv 2407.05404](https://arxiv.org/html/2407.05404) / [ACL Anthology](https://aclanthology.org/2024.findings-acl.643)
- Gloss-free pose→text BLEU-4 on iSign is very low: a 2025 paper reports gains "from 0.55 to 3.43". This shows how hard ISL↔English is at sentence level. — [arXiv 2511.00270](https://arxiv.org/pdf/2511.00270v1)
- **INCLUDE** (AI4Bharat): 263 word signs in 15 categories, about 4,287 videos (4,292 on Zenodo), with an INCLUDE-50 subset. It is isolated-sign recognition only. — [Zenodo](https://zenodo.org/records/4010759)
- **CISLR** (EMNLP 2022): a vocabulary of about 4,700 words (one table lists 4,765 classes and 7,050 videos), isolated signs from dictionary-style videos. — [EMNLP 2022](https://aclweb.org/anthology/2022.emnlp-main.707.pdf)
- **ISL-CSLTR**: 700 annotated videos of 100 spoken-language sentences by 7 signers, plus 1,036 word-level images. Its "large vocabulary" wording is misleading given only 100 sentences. — [Mendeley Data](https://data.mendeley.com/datasets/kcmpdxky7p)
- PHOENIX-2014T text-to-gloss: a Stanford CS224n project reports a text-to-gloss baseline at 50.67 corpus BLEU (attributed to Stoll et al. 2018). This is a different setup from the published figures; treat it as unreliable. — [Stanford CS224n report](https://web.stanford.edu/class/archive/cs/cs224n/cs224n.1244/final-projects/JennaSaraMansuetoLukeCBabbitt.pdf)
- Moryossef et al. 2021 (AT4SSL) wrote rule-based heuristics that turn monolingual text into pseudo-gloss to augment gloss→text training. This gave up to +3.14 BLEU (ASL→English) and +2.20 (DGS→German). The useful point is that rule-based "text→pseudo-gloss" is accepted as a cheap approximation of gloss. — [ACL Anthology](https://preview.aclanthology.org/moar-dois/2021.mtsummit-at4ssl.1)
- Open-source gloss-based baseline (Moryossef et al., AT4SSL 2023). Text-to-gloss has three swappable components: lemmatiser, rule-based reorder/drop, and NMT. Glosses are mapped to lexicon poses (extracted from videos) and the poses are stitched. Languages: DE→DSGS, FR→LSF-CH, IT→LIS-CH. The `spoken-to-signed` PyPI package exposes `--glosser simple|spacylemma|rules|nmt` and a lexicon directory. — [arXiv 2305.17714](https://arxiv.org/abs/2305.17714) / [GitHub](https://github.com/ZurichNLP/spoken-to-signed-translation) / [PyPI](https://pypi.org/project/spoken-to-signed/)
- Gloss evaluation conventions: the DGS baseline scores gloss with SacreBLEU with tokenisation disabled, against corpus-specifically preprocessed references. — [arXiv 2305.17714](https://arxiv.org/pdf/2305.17714)
- A critical 2025 study of SLT metrics finds that BLEU falls to slightly under half its value under paraphrase, while chrF and ROUGE fall much less. BLEU therefore penalises valid paraphrase heavily. — [arXiv 2510.25434](https://arxiv.org/pdf/2510.25434)

### Inferences
- Gloss is lossy. It drops non-manual markers (facial grammar, mouthing), spatial reference, classifier constructions, directional verb agreement and prosody, and it is a written convention that differs between corpora. Back-translation through gloss therefore cannot capture the full meaning. Example: the ASL NMM paper had to add facial-expression channels separately ([arXiv 2502.05661](https://arxiv.org/html/2502.05661)).
- For a small ISL team, training NMT text-to-gloss is not practical: no adequate parallel corpus was found. Rules or LLM prompting are the realistic options.

### Gaps
- Published text→gloss BLEU-4 on PHOENIX-2014T (e.g. Stoll et al. 2018; Saunders et al. 2020 Progressive Transformers, roughly 16–21 BLEU-4 from recollection) was not verified this session; do not quote numbers without checking.
- Whether iSign includes gloss annotations usable for text→gloss was not confirmed.

## LLM-based gloss generation (prompting / fine-tuning) and accuracy vs. rule-based

### Takeaway
Few-shot LLM prompting is now the pragmatic default for text→gloss in low-resource sign languages. Absolute scores are low but beat earlier neural baselines on ASL. Restricting the output to a dictionary helped every metric. Putting grammar rules in the prompt did not help. Human-in-the-loop correction cut annotation time about tenfold.

### Cited Findings
- **ASL with GPT-4o** ("Towards AI-driven Sign Language Generation with Non-manual Markers", CHI 2025; arXiv 2502.05661):
  - Setup: gpt-4o-2024-05-13 with few-shot in-context prompting using ASLLRP sentence–gloss pairs (about 1,474–1,494 examples, split across batches because of the context limit), 3,915 word–gloss dictionary pairs, and 43 out-of-vocabulary words fingerspelled.
  - Best configuration: all examples, preprocessing, output limited to the dictionary, no grammar rules. Scores: BLEU-4 0.276, ROUGE-L 0.664, METEOR 0.560, chrF 0.549, TER 0.526. BLEU-4 ranged from about 0.116 to 0.276 across configurations, against prior ASL work at under 0.002 to 0.124.
  - The dictionary restriction improved every metric. Adding ASL grammar rules generally did not.
  - User study: 30 DHH signers rated 21 videos on a 0–4 scale. They often understood the content but rated signing quality below human signers.
  - — [arXiv 2502.05661](https://arxiv.org/html/2502.05661) / [ACM DL](https://dl.acm.org/doi/full/10.1145/3706598.3713855)
- **Deployed ASL in Alexa Prize TaskBot** (arXiv 2410.14026, 2024):
  - Setup: gpt-3.5-turbo prompted to "translate each step to American Sign Language gloss" and return JSON (temperature 1).
  - Post-processing: punctuation removal, uppercasing, joining hyphenated fingerspelling, and a check that each gloss exists in the video dictionary.
  - Missing-sign fallback chain: decompose the gloss into other signs, then fingerspell, then use a synonym if the word is crucial, otherwise drop it.
  - Results: BERTScore F1 0.80 against rule-based reference glosses. Manual checking fell from about 10 minutes to about 1 minute per sentence, and coverage grew from 1–3 to 150 tasks. Recall@1 for sign retrieval was about 80–98%; LLM output scored higher because it produces synonyms.
  - Lessons: LLM output is more diverse, while rule-based output can be more accurate depending on dictionary size. Stitched per-sign videos from different signers felt disjointed. Recipe ingredients were left as on-screen text at users' request.
  - — [arXiv 2410.14026](https://arxiv.org/html/2410.14026v1)
- **Kazakh-Russian SL pilot** (Kozhirbayev & Imashev, LREC 2026): GPT-4-turbo, Grok 3, DeepSeek-V3 and Gemini 2.0 Flash generated conceptual glosses for 250 Russian sentences against expert glosses, plus fairytale paragraphs. Metrics were METEOR, BLEU, BERTScore and WER. Best METEOR: DeepSeek-V3 0.426 (K-RSL word order) and 0.377 (fairytales); Gemini 2.0 Flash 0.602 on short sentences. — [sign-lang@LREC](https://www.sign-lang.uni-hamburg.de/lrec/pub/2026.lrec-1.781.html)
- **Pseudo-gloss via LLM** (Guo, Li & Cohn, arXiv May 2025): an LLM prompted with about 30 text–gloss example pairs drafts glosses from spoken text for gloss-free SLT training. This is evidence that LLM few-shot glossing is good enough to serve as an intermediate representation. — [arXiv 2505.15438](https://arxiv.org/html/2505.15438v1)
- **GPT-4o vs Gemini vs Ernie** as gloss sign-language translators for hearing-impaired learners (Springer 2024): Gemini outperformed both. — [Springer](https://link.springer.com/article/10.1007/s44282-024-00113-0)
- **SignLLM** (ICCVW 2025) is a multilingual sign-production model with a gloss mode following text→gloss→pose→avatar. **SOKE** (ICCV 2025) retrieves word-level signs from external sign dictionaries as auxiliary conditions for text→3D avatar, which significantly improved precision. — [SignLLM CVF](https://openaccess.thecvf.com/content/ICCV2025W/CV4A11y/papers/Fang_SignLLM_Sign_Language_Production_Large_Language_Models_ICCVW_2025_paper.pdf) / [SOKE arXiv 2411.17799](https://arxiv.org/abs/2411.17799v3)

### Inferences
- For ISL with a limited FBX library, the most promising recipe given this evidence is:
  - few-shot prompting with a strong LLM
  - the available-sign list in the prompt and enforced at decode time
  - a short ISL-order instruction (rules in the prompt are cheap even if gains are unproven)
  - deterministic post-validation that every gloss is in the library, with fingerspelling or drop as the fallback
- Rule-based output can serve as the reference or baseline, as the Alexa paper did.
- No published LLM text→ISL-gloss evaluation was found. The ASL and K-RSL numbers are the nearest analogues.

### Gaps
- No paper found evaluates Claude or Llama specifically for gloss, or fine-tuning (LoRA) on small gloss corpora for ISL.
- No head-to-head LLM vs rule-based study with Deaf comprehension as the outcome.

## Constraining output to an available vocabulary (constrained decoding, retrieval, synonyms, fingerspelling, simplification)

### Takeaway
Restricting output to the sign dictionary measurably improves LLM gloss quality (all metrics, ASL GPT-4o study). Deployed systems wrap the LLM in a lookup-and-fallback chain: decompose, synonym, fingerspell, drop. Simplifying the text to fit a small lexicon trades fingerspelling time against meaning loss. Only one preprint so far measures that trade-off directly.

### Cited Findings
- Dictionary-limited prompting (word–gloss pairs in the prompt plus an instruction to use only that vocabulary) improved BLEU, ROUGE-L, METEOR and chrF. — [arXiv 2502.05661](https://arxiv.org/html/2502.05661)
- Fallback chain in production (Alexa ASL): gloss decomposition, then fingerspelling, then synonym if crucial, otherwise drop. Gloss uniqueness and dictionary presence were checked. — [arXiv 2410.14026](https://arxiv.org/html/2410.14026v1)
- Synonym substitution and MWE detection were explicitly introduced to cope with ISL's limited vocabulary (ICON 2022). — [ACL Anthology](https://aclanthology.org/2022.icon-main.17)
- A 2026 preprint on rewording text for a sign avatar (title includes "what it saves in fingerspelling and what it costs in meaning") makes these points; final numbers were not retrievable:
  - With the avatar's own dictionary, most content words had to be fingerspelled, and fingerspelling took most of the signing time.
  - It compared three methods: similar-sign substitution, small-LM simplification, and a small LM constrained to signable words.
  - The page is bot-protected and was not read; search snippet only.
  - — [preprints.org 202610.1279](https://www.preprints.org/manuscript/202610.1279)
- Text simplification for sign language can be lexical, syntactic or hybrid. One variant moves the topic to sentence-initial position, a common sign-language feature. — [CEUR-WS Vol-3030 paper7](https://ceur-ws.org/Vol-3030/paper7.pdf)
- SOKE's retrieval of dictionary signs as conditions improves generated-sign precision. This is the same principle of grounding output in an available lexicon, applied at the motion level. — [arXiv 2411.17799](https://arxiv.org/abs/2411.17799v3)

### Inferences
- **Recommended practical design:**
  1. Lemmatise each content word.
  2. Look up the library directly.
  3. On a miss, take the nearest library sign by sentence-transformer embedding with a similarity threshold, then WordNet synonyms/hypernyms.
  4. Otherwise fingerspell (names, acronyms) or drop (function words).
- **Enforcement options:**
  - JSON-schema / grammar-constrained decoding with an `enum` of library gloss IDs. This guarantees no out-of-vocabulary signs.
  - Local llama.cpp GBNF / Outlines / vLLM guided decoding for open models.
  - For API models: structured output with an enum where supported, otherwise post-validation and retry.
- Prompt retrieval only scales while the library fits the context window. A few hundred to a few thousand glosses fits easily, so retrieval of the top-k candidate signs per word (embedding search) is only needed for large libraries.
- Simplify before glossing: ask the LLM to paraphrase the subtitle into short SOV clauses using only words from the library list. This is the "constrained simplification" idea; measure meaning loss with back-translation (below).
- These design suggestions are inferences, not reported results. No published work was found that evaluates JSON-enum constrained decoding specifically for gloss.

### Gaps
- No peer-reviewed quantitative study found on "limited sign lexicon paraphrasing" beyond the 2026 preprint, whose numbers were unavailable.
- No study found on fingerspelling-rate vs comprehension trade-offs for ISL.

## Meta-linguistic / grammar-lesson content and proper nouns

### Takeaway
Little published guidance. Deployed systems fingerspell names and out-of-vocabulary words, and leave some content as on-screen text instead of signing it. Meta-linguistic content (e.g. "the word 'run' has three meanings") does not map onto gloss and needs a captions-plus-fingerspelling strategy.

### Cited Findings
- Out-of-vocabulary words, including names, are fingerspelled. In the GPT-4o ASL study, 43 OOV words were fingerspelled. — [arXiv 2502.05661](https://arxiv.org/html/2502.05661)
- The Alexa ASL system joins hyphenated fingerspelling (F-I-N-G-E-R) and, at users' request, left ingredients (lists of nouns) as static text rather than signing them. — [arXiv 2410.14026](https://arxiv.org/html/2410.14026v1)
- The ISL HamNoSys system with a 5,370-word dictionary fingerspells words without a SiGML entry (snippet). — [core.ac.uk](https://core.ac.uk/download/301313221.pdf)

### Inferences
- Detect proper nouns with NER/POS (spaCy PROPN, PERSON/ORG/GPE) and route them to fingerspelling. Better still, use a name sign if one is in the library, plus an on-screen caption.
- For grammar-lesson YouTube content, quoted words, word-about-word statements and examples should be shown as captions. Fingerspell the quoted English word and sign only the surrounding explanation. Otherwise an LLM will "translate" the example sentence and destroy the lesson.

### Gaps
- No paper found on signing meta-linguistic or educational English-grammar content.

## Evaluation: Deaf-user intelligibility and automated metrics

### Takeaway
Automated gloss metrics (BLEU, chrF, METEOR, BERTScore, WER/TER) are the norm but poorly reflect sign quality, and BLEU especially punishes paraphrase. Credible systems add Deaf-signer ratings (0–4 or 1–5 scales on meaning similarity, translation quality, facial expression) and comprehension tests, and co-create with Deaf organisations.

### Cited Findings
- GPT-4o ASL study: 30 DHH signers, 21 videos, at least 3 raters each, 0–4 scales for similarity to the English meaning, ASL translation quality and facial-expression accuracy. — [arXiv 2502.05661](https://arxiv.org/html/2502.05661)
- Alexa ASL: BERTScore was considered the most informative automatic metric. An expert evaluator found stitched sign videos disjointed. User satisfaction ratings were unchanged after adding signing. — [arXiv 2410.14026](https://arxiv.org/html/2410.14026v1)
- The paraphrase sensitivity of BLEU versus chrF/ROUGE is documented (BLEU roughly halves). — [arXiv 2510.25434](https://arxiv.org/pdf/2510.25434)
- Irish SL avatar work (Smith & Nolan): manual evaluation with 15 sign-language users on comprehension and naturalness of facial configuration; little difference in comprehension (snippet). — [LREC 2010 Morrissey / related](https://aclanthology.org/www.mt-archive.info/LREC-2010-Morrissey.pdf)
- EASIER project (2024): end-user evaluations of avatar and app with deaf and hearing groups in local languages. An editable speech-to-sign system (arXiv 2506.14677, 2025) reports that edit-in-the-loop feedback improved comprehension and usability with deaf users and interpreters. — [EAMT 2024](https://aclanthology.org/2024.eamt-2.25.pdf) / [arXiv 2506.14677](https://arxiv.org/html/2506.14677v2)
- Sugandhi et al. 2020 (ISL) used 1–5 accuracy ratings (4.2 words / 3.8 sentences) plus BLEU. — [Crossref](https://api.crossref.org/works/10.1145%2F3384202)

### Inferences
- **Automated checks for a small team:**
  - Gloss chrF and BERTScore against a handful of reference glosses produced by an ISL signer.
  - Library coverage: the percentage of content words signed directly, via synonym, fingerspelled, or dropped.
  - LLM back-translation (gloss → English), scored with BERTScore against the subtitle, as a cheap proxy for meaning preservation. It is a proxy only, because gloss is lossy.
- **Human checks:** a small ISL-signer panel rating meaning (0–4), plus a comprehension quiz (watch the avatar, answer questions) compared against captions-only.

### Gaps
- No ISL-specific comprehension-test protocol or validated intelligibility instrument was found.

## Production systems and projects: pipelines and lessons

### Takeaway
Production avatar systems split into two families:
- gloss/notation-driven synthesis: eSign/ViSiCAST HamNoSys→SiGML→JASigning, ISL HamNoSys systems, SignON via an AMR interlingua to BML/SiGML
- motion-capture or video stitching keyed by gloss: Kara (mocap + MetaHuman, input = gloss text), sign.mt/ZurichNLP (pose lexicon stitching), Alexa ASL (video dictionary)

The recurring lessons: transitions between stitched signs are the weak point, Deaf co-creation is essential, and missing vocabulary dominates quality.

### Cited Findings
- **SignON** (EU H2020, ended December 2023):
  - Uses AMR as an interlingua. Text→AMR was built by fine-tuning mBART on machine-translated AMR 3.0, then decoded to avatar representations such as BML/SiGML.
  - Deaf-led organisations held leading consortium roles, with roundtables, focus groups and workshops.
  - Code, models and deliverables are on GitHub, Hugging Face and the project site.
  - No AMR-specific avatar comprehension results were found.
  - — [KU Leuven](https://lirias.kuleuven.be/retrieve/721547) / [UU paper](https://dspace.library.uu.nl/bitstream/handle/1874/437854/s10209-023-01042-6.pdf?sequence=1) / [CORDIS](https://cordis.europa.eu/project/id/101017255/reporting)
- **sign.mt**: open-source, real-time, multilingual, bidirectional app that works offline with preloaded models. Spoken text goes to SignWriting sentence by sentence; pose animation is an interim baseline. — [arXiv 2310.05064](https://arxiv.org/html/2310.05064v2) / [EMNLP 2024 demo](https://aclanthology.org/2024.emnlp-demo.19)
- **ZurichNLP spoken-to-signed**: text→gloss→pose→video, with swappable glossers and a lexicon directory. This architecture matches SignSure's (gloss → FBX lexicon). — [GitHub](https://github.com/ZurichNLP/spoken-to-signed-translation)
- **Kara Technologies** (NZ): "The input to our system is sign language gloss text". Uses Vicon motion capture to animate MetaHuman avatars; the CEO argues mocap preserves nuance better than hand animation. Offers an API for emergency messages. In 2025 it added Māori concepts and signs. — [Vicon case study](https://vicon.com/resources/case-studies/a-new-language-of-motion-capture) / [1News](https://www.1news.co.nz/2025/11/26/sign-language-ai-avatars-to-include-maori-concepts-signs/)
- **Signapse**: only a Devpost hackathon page was found (YOLOv5/MediaPipe recognition, video-based rendering). It is not reliable evidence about Signapse Ltd's commercial pipeline. — [Devpost](https://devpost.com/software/signapse-dx9wkv)
- A patent (US12430833B2) contrasts word-level avatar systems, which lack inflection and smooth transitions, with phonetic-representation-based generative signing. — [Google Patents](https://patents.google.com/patent/US12430833B2/en)

### Inferences
- SignSure's design (an LLM or rules producing gloss IDs from a fixed FBX library, played by a mocap avatar) is essentially the Kara / ZurichNLP pattern. Its main quality risks are vocabulary coverage and inter-sign transitions (co-articulation), not the gloss model.

### Gaps
- No primary-source detail found on pipelines for Hand Talk (Brazil, Hugo avatar), Signapse Ltd (BSL photo-realistic), eSign/ViSiCAST evaluation numbers, AI4Bharat text→ISL production, or Indian government/IIT ISL avatar projects (e.g. ISLRTC dictionary, IIT Delhi/Madras avatars). These need targeted follow-up.
