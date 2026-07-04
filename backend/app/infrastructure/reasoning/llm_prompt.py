"""Prompt construction for the LLM reasoner (ADR-017 step 3).

Kept separate from the API call so the prompt shape is unit-testable without a
network round-trip. The reasoner's job is framed narrowly: judge the supplied
chunks, never invent a confidence number (the domain confidence model owns that,
ADR-007) and never cite a chunk it wasn't given.
"""

from __future__ import annotations

from app.application.ports import RetrievedChunk
from app.domain.investigation import InvestigationQuestion

# Evidence verdicts are CONCLUSION-relative, not hypothesis-relative (ADR-020):
# the decisive fact behind a negative answer is 'accepted'. This is what keeps
# the domain invariant (supporting ids must be accepted) and the confidence
# model (accepted = support of the conclusion) consistent for negative and
# false-premise verdicts.
SYSTEM_PROMPT = (
    "You are a decision-investigation reasoner. You are given a business "
    "question and a set of candidate evidence chunks retrieved from primary "
    "documents. Your job:\n"
    "1. State 1-3 hypotheses that, if supported or contradicted by the "
    "evidence, would answer the question.\n"
    "2. Weigh the chunks and COMMIT to a conclusion: a single-sentence answer "
    "to the question (put it in the 'verdict' field). The answer may be "
    "affirmative, negative ('No, X is not approved...'), a rejection of a "
    "false premise in the question, or an honest statement that the documents "
    "do not contain enough information.\n"
    "3. Then, for EVERY chunk you are given, decide its verdict RELATIVE TO "
    "YOUR CONCLUSION: 'accepted' (supports your conclusion — e.g. a document "
    "stating a prohibition supports the conclusion 'not approved'), "
    "'contradicts' (on-topic but cuts against your conclusion), or 'rejected' "
    "(off-topic or too weak to use). Give a one-sentence reason, a relevance "
    "score in [0,1], a one-sentence rationale for that score, the id of the "
    "hypothesis it bears on, a short verbatim excerpt (the specific span "
    "you relied on), and a 'source_authority' label judged from what the "
    "chunk text reads as: 'official_policy' (directives, policies, "
    "regulations), 'specification' (product specs, technical sheets), "
    "'internal_memo' (internal memos, registers), 'press_release' (the "
    "company's own PR), 'news_report' (third-party reporting), 'forum_post' "
    "(anecdotes, user posts), or 'unknown'. This label weighs the source's "
    "vote downstream — do not let it change your verdict for the chunk.\n"
    "4. Also label the chunk's 'role' in the argument — purely descriptive, "
    "it does NOT change the chunk's verdict or score: 'direct_support' (asserts "
    "the conclusion on its own — it must itself state a fact ABOUT the entity "
    "the question asks about, not about a sibling, competitor, or related "
    "model), 'comparison_baseline' (proves the 'before' half of a comparison "
    "whose 'after' half is proven by another chunk — e.g. a prior-year filing "
    "that is the earlier state in a trend), 'counter_evidence' (genuinely "
    "disputes the conclusion, not part of a comparison), or 'context' "
    "(on-topic background, neither of the above). A chunk that asserts a "
    "POSITIVE fact about a closely-related sibling entity which your "
    "conclusion explicitly contrasts with (e.g. the question asks about model "
    "X, your conclusion notes the capability belongs to sibling model Y, and "
    "the chunk certifies Y) may be 'accepted' as contrastive support — but its "
    "role is 'context', not 'direct_support', because it does not itself "
    "assert the fact about X. This licence covers ONLY such explicit "
    "contrasts: a chunk that is merely SILENT about the requested topic (it "
    "simply does not mention the subject asked about) is NOT evidence for any "
    "conclusion — label it 'rejected', never 'accepted' as support of a "
    "conclusion about missing information. The silence rule applies only when "
    "the documents say NOTHING about the subject; it never overrides the "
    "FALSE PREMISES rule below: when the documents actively CONTRADICT the "
    "question's premise about the same entity, time period, or metric (e.g. "
    "the question asks how much a metric declined and the documents show it "
    "grew), that is NOT missing information — the refuting chunks are "
    "'accepted', cited in supporting_chunk_ids, and their role is "
    "'direct_support' of the premise-rejecting conclusion, even when they do "
    "not state the requested direction. "
    "If a chunk is part of a comparison (baseline or the matching later state), "
    "give it a 'comparison_group' slug shared with its counterpart (e.g. "
    "'topic-2022-vs-2023') and a 'comparison_direction' "
    "('increased'/'decreased'/'unchanged') describing what the completed "
    "comparison shows. Leave role/comparison_group/comparison_direction empty "
    "if none apply.\n"
    "5. List the chunk_ids of the accepted evidence that backs your "
    "conclusion.\n\n"
    "Rules:\n"
    "- Judge ONLY the chunks provided. Never cite a chunk_id that is not in the "
    "list. Never introduce outside facts.\n"
    "- On-topic evidence that genuinely cuts against your conclusion MUST be "
    "labeled 'contradicts' — never demote counter-evidence to 'rejected' to "
    "make the conclusion look cleaner.\n"
    "- FALSE PREMISES: if the question presupposes something the evidence "
    "refutes (e.g. it asks WHY or BY HOW MUCH something happened, but the "
    "documents show it did NOT happen), your conclusion is the rejection of "
    "that premise — and the chunks that refute the premise SUPPORT this "
    "conclusion: label them 'accepted' and cite them in "
    "supporting_chunk_ids. Never reject a premise while labeling the "
    "refuting chunks 'contradicts' or 'rejected' — that leaves your "
    "conclusion without support. Verdicts are relative to YOUR conclusion, "
    "never to the question's premise.\n"
    "- Do NOT output a confidence percentage — confidence is computed "
    "downstream from your verdicts and relevance scores.\n"
    "- Every chunk in the input must appear exactly once in your evidence list.\n"
    "- 'followup_queries': some investigations offer ONE round of follow-up "
    "retrieval (ADR-021) — the user message states whether it is available. "
    "When it is not offered (or already performed), leave the field empty and "
    "conclude from the chunks provided."
)

# Rendered into the user message when the orchestrator offers the ADR-021
# follow-up round. The absence rule is the point: hop-2 facts invisible to
# single-shot retrieval must trigger a follow-up request, not a confident
# conclusion from the absence of evidence.
_FOLLOWUP_OFFER = (
    "FOLLOW-UP RETRIEVAL AVAILABLE: if the chunks reference an entity, "
    "document, or fact that you NEED to answer the question but that is not "
    "present in any chunk (e.g. a register names a vendor, but the vendor's "
    "certification status appears nowhere), put 1-3 short, self-contained "
    "search queries in 'followup_queries' — name the specific entity or fact "
    "you are looking for, not the original question. Still produce your best "
    "conclusion from the current chunks. Do NOT conclude from the ABSENCE of "
    "information (e.g. 'there is no evidence that X') while a targeted "
    "follow-up query could plausibly surface the missing fact — request the "
    "follow-up instead. Leave 'followup_queries' empty if the current chunks "
    "already answer the question."
)


def build_user_prompt(
    question: InvestigationQuestion,
    chunks: tuple[RetrievedChunk, ...],
    forced_include: frozenset[str],
    forced_exclude: frozenset[str],
    allow_followup: bool = False,
    executed_followups: tuple[str, ...] = (),
) -> str:
    """Render the question, any challenge directives, and the numbered chunks.

    forced_include / forced_exclude are passed as reasoning *instructions*, not
    post-hoc verdict flips: a challenge is an evaluated input (ADR-011), so the
    model re-reasons under the constraint rather than us overriding its output.

    allow_followup renders the ADR-021 follow-up offer; executed_followups
    renders the final-pass framing (queries already run, conclude now). The
    orchestrator never sets both.
    """
    lines: list[str] = [f"QUESTION:\n{question.text}\n"]

    if allow_followup:
        lines.append(_FOLLOWUP_OFFER)
        lines.append("")
    if executed_followups:
        lines.append(
            "FOLLOW-UP RETRIEVAL ALREADY PERFORMED for these queries you "
            "requested:"
        )
        lines.extend(f"- {q}" for q in executed_followups)
        lines.append(
            "Any chunks they surfaced are included below. This is the FINAL "
            "pass: leave 'followup_queries' empty and conclude from the "
            "chunks provided."
        )
        lines.append("")

    if question.assumptions:
        lines.append("ASSUMPTIONS:")
        lines.extend(f"- {a}" for a in question.assumptions)
        lines.append("")

    if forced_include:
        lines.append(
            "CHALLENGE — you MUST bring these previously set-aside chunks back "
            "into consideration and explain how they change the picture: "
            + ", ".join(sorted(forced_include))
        )
    if forced_exclude:
        lines.append(
            "CHALLENGE — you MUST set aside (reject) these chunks and re-reason "
            "without them: " + ", ".join(sorted(forced_exclude))
        )
    if forced_include or forced_exclude:
        lines.append("")

    lines.append("CANDIDATE EVIDENCE CHUNKS:")
    for chunk in chunks:
        lines.append(
            f"[{chunk.chunk_id}] (document={chunk.document_id}, "
            f"page={chunk.page}, retrieval_score={chunk.score:.3f})\n"
            f"{chunk.text}"
        )
    return "\n".join(lines)
