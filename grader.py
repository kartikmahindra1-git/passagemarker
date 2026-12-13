"""
grader.py - core logic for the passage-based question generator and
rubric-based answer grader (prototype).

Pure Python standard library, no installs needed. The scoring here is a
transparent heuristic baseline. In production the `grade` function would be
replaced or complemented by an LLM grader (see llm_grade) calibrated against
teacher-marked answers.
"""
import re
import os
import json
from collections import Counter

STOP = set("""a an the and or but if then so of to in on at by for from with without into onto over under about
is are was were be been being am do does did done has have had having it its this that these those there here
as not no nor than too very can could may might must shall should will would i you he she we they them his her
their our your my me him us what which who whom whose when where why how also such more most much many some any
each other another all both few own same just only s t""".split())

CONNECTIVES = ["because", "therefore", "as a result", "however", "for example", "for instance",
               "this shows", "this suggests", "which means", "since", "although", "thus",
               "consequently", "in contrast", "this is why", "due to", "leads to", "so that"]


def words(text):
    return re.findall(r"[a-z']+", text.lower())


def stem(w):
    w = w.strip("'")
    for suf in ("ingly", "ing", "edly", "ed", "ies", "es", "ly", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[: -len(suf)]
            if suf == "ies":
                w += "y"
            break
    return w


def content_stems(text):
    return [stem(w) for w in words(text) if w not in STOP and len(w) > 2]


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if len(p.split()) >= 5]


# ---------------------------------------------------------------- questions
LEVELS = {
    "Recall": "According to the passage, what is said about {a} and {b}? Answer in one or two paragraphs.",
    "Inference": "Why does the passage treat {a} as significant in relation to {b}? Support your answer with details from the text.",
    "Evaluation": "How convincing is the passage's argument concerning {a}? Justify your view using evidence from the passage.",
}


def _keywords(sentence, freq, n=2):
    seen, out = set(), []
    for w in sorted(set(words(sentence)), key=lambda x: (-freq.get(stem(x), 0), x)):
        s = stem(w)
        if w in STOP or len(w) < 4 or s in seen:
            continue
        seen.add(s)
        out.append(w)
        if len(out) == n:
            break
    while len(out) < n:
        out.append("the topic")
    return out


def _rank_sentences(passage):
    sents = sentences(passage)
    freq = Counter(content_stems(passage))
    scored = []
    for s in sents:
        st = content_stems(s)
        scored.append((sum(freq[x] for x in set(st)) / (len(st) ** 0.5 + 1), s))
    scored.sort(reverse=True)
    return [s for _, s in scored], freq


def build_rubric(passage, question, n_points=3):
    """Pick the passage sentences most relevant to the question as key points."""
    sents = sentences(passage)
    q = set(content_stems(question))
    ranked = sorted(sents, key=lambda s: -len(q & set(content_stems(s))))
    points = ranked[:n_points]
    return {"key_points": points, "weights": [round(50 / len(points), 1)] * len(points)}


def generate_questions(passage, n=3):
    ranked, freq = _rank_sentences(passage)
    if not ranked:
        raise ValueError("Passage is too short: need at least one sentence of 5+ words.")
    out, used = [], set()
    for level, tmpl in list(LEVELS.items())[:n]:
        for sent in ranked:
            a, b = _keywords(sent, freq)
            if stem(a) not in used:
                break
        used.add(stem(a))
        q = tmpl.format(a=a, b=b)
        out.append({"level": level, "question": q, "rubric": build_rubric(passage, q)})
    return out


# ------------------------------------------------------------------ grading
def _coverage(point, answer_stems):
    ps = set(content_stems(point))
    return len(ps & answer_stems) / len(ps) if ps else 0.0


def _ramp(x, lo, hi):
    return max(0.0, min(1.0, (x - lo) / (hi - lo)))


def _ngrams(ws, n=4):
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def grade(answer, passage, rubric):
    """Return a dict with total (0-100), per-criterion scores and feedback."""
    a_words = words(answer)
    n_words = len(a_words)
    a_stems = set(content_stems(answer))
    feedback, strengths = [], []

    # 1. Content accuracy (50): coverage of rubric key points
    content, covered, missed = 0.0, [], []
    for pt, wt in zip(rubric["key_points"], rubric["weights"]):
        cov = _coverage(pt, a_stems)
        credit = _ramp(cov, 0.25, 0.70)
        content += wt * credit
        (covered if credit >= 0.6 else missed).append(pt)

    # copy detection: mostly lifted from the passage?
    p_grams, a_grams = _ngrams(words(passage)), _ngrams(a_words)
    copied = len(a_grams & p_grams) / len(a_grams) if a_grams else 0.0
    if copied > 0.6:
        content *= 0.8
        feedback.append("Much of your answer repeats the passage word for word. Rephrase the ideas in your own words to show understanding.")

    # 2. Reasoning and evidence (20)
    low = answer.lower()
    n_conn = sum(1 for c in CONNECTIVES if c in low)
    reasoning = 12 * _ramp(n_conn, 0, 3)
    p_stems = set(content_stems(passage))
    grounded = len(a_stems & p_stems) / len(a_stems) if a_stems else 0
    reasoning += 8 * _ramp(grounded, 0.15, 0.5)

    # 3. Completeness (15): target roughly 60-220 words
    comp = 15 * _ramp(n_words, 15, 60)
    if n_words > 300:
        comp *= 0.7

    # 4. Clarity (15): sentence length, variety, no padding
    sents = [s for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if s]
    avg = n_words / len(sents) if sents else 0
    clarity = 6 * (1.0 if 8 <= avg <= 28 else 0.5)
    uniq = len(set(a_words)) / n_words if n_words else 0
    clarity += 5 * _ramp(uniq, 0.4, 0.65)
    clarity += 4 * (1.0 if sents and all(s[0].isupper() for s in sents) else 0.4)

    total = content + reasoning + comp + clarity
    if content < 5:  # fluent but off-topic or empty: cap so filler cannot pass
        relevance = _ramp(grounded, 0.05, 0.35)  # share of answer vocabulary found in the passage
        total = min(total, 25) * (0.3 + 0.7 * relevance)
        feedback.insert(0, "Your answer does not address the key ideas the question is asking about. Re-read the question and the passage first.")

    # feedback
    if covered:
        strengths.append(f"You covered {len(covered)} of {len(rubric['key_points'])} expected key ideas.")
    for m in missed:
        feedback.append("Add this idea (in your own words): " + m)
    if n_conn < 2:
        feedback.append("Explain your reasoning: use linking words such as 'because', 'therefore' or 'for example' to connect ideas.")
    else:
        strengths.append("You linked ideas with clear reasoning.")
    if n_words < 60:
        feedback.append("Develop your answer further; aim for one to two full paragraphs (about 60-200 words).")
    if uniq < 0.4 and n_words > 30:
        feedback.append("Avoid repeating the same words; add new points instead.")
    if not strengths:
        strengths.append("You made an attempt; build on it using the points below.")

    band = ("Excellent" if total >= 85 else "Good" if total >= 70 else
            "Satisfactory" if total >= 50 else "Needs improvement")
    return {
        "total": round(total),
        "band": band,
        "criteria": {
            "Content accuracy (50)": round(content, 1),
            "Reasoning and evidence (20)": round(reasoning, 1),
            "Completeness (15)": round(comp, 1),
            "Clarity (15)": round(clarity, 1),
        },
        "strengths": strengths,
        "improve": feedback,
        "needs_teacher_review": 40 <= total <= 60 or copied > 0.6,
    }


# --------------------------------------------- optional LLM upgrade path
def llm_grade(answer, passage, question, rubric, model=None):
    """OPTIONAL and UNTESTED in this prototype package: ask an LLM to grade
    against the same rubric. Needs `pip install anthropic` and ANTHROPIC_API_KEY.
    Always keep teacher moderation on top of this."""
    import anthropic
    client = anthropic.Anthropic()
    prompt = (
        "You are a strict, fair examiner. Grade the student answer out of 100 using ONLY this rubric.\n"
        f"Passage:\n{passage}\n\nQuestion: {question}\n\nKey points (50 marks total): {json.dumps(rubric['key_points'])}\n"
        "Other criteria: reasoning and evidence (20), completeness (15), clarity (15).\n"
        f"Student answer:\n{answer}\n\n"
        'Reply with JSON only: {"total": int, "criteria": {...}, "strengths": [..], "improve": [..]}'
    )
    msg = client.messages.create(model=model or os.getenv("GRADER_MODEL", "claude-sonnet-5-5"),
                                 max_tokens=800, temperature=0,
                                 messages=[{"role": "user", "content": prompt}])
    return json.loads(msg.content[0].text)
