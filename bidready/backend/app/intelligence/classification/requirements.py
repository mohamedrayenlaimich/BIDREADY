from __future__ import annotations

from dataclasses import dataclass, replace
import re
from uuid import UUID

from app.intelligence.classification.context import (
    ACTOR_AUTHORITY,
    ACTOR_COMMITTEE,
    ACTOR_CONTRACTOR,
    ACTOR_SUPPLIER,
    ACTOR_UNKNOWN,
    CLAUSE_AUTHORITY_DISCRETION,
    CLAUSE_CONDITIONAL,
    CLAUSE_CONTRACTUAL,
    CLAUSE_EVALUATION,
    CLAUSE_IMPERATIVE,
    CLAUSE_INFORMATIONAL,
    CLAUSE_NON_OBLIGATION,
    CLAUSE_OBLIGATION,
    CLAUSE_PERMISSION,
    CLAUSE_PROHIBITION,
    LIFECYCLE_UNKNOWN,
    ClauseAnalysis,
    analyze_clause,
)
from app.intelligence.extraction.document import ExtractionBlock
from app.intelligence.text_utils import (
    extract_lot_identifiers,
    fold_text,
    has_terminal_punctuation,
    looks_like_blank_template,
    normalized_key,
    split_sentences,
)
from app.intelligence.validation.evidence import EvidenceOccurrence
from app.schemas.analysis import ObligationType, RequirementCategory

# Kept as public names for existing callers and tests.
OBLIGATION_PATTERN = re.compile(
    r"\b(?:must|shall|required\s+to|is\s+required\s+to|are\s+required\s+to|"
    r"should|may|submit|provide|attach|include|furnish|deliver|"
    r"confirm|describe|certify|demonstrate|ensure|state|specify|"
    r"doit|doivent|devra|devront|est\s+tenu(?:e)?\s+de|sont\s+tenu(?:e)?s\s+de|"
    r"fournir|pr[ée]senter|soumettre|joindre|remettre|"
    r"livrer|garantir|garantit|certifier|attester|justifier|"
    r"obligatoire|exig[ée]e?|requise?|peut|peuvent|facultative?)\b",
    re.IGNORECASE,
)
MANDATORY_PATTERN = re.compile(
    r"\b(?:must|shall|required|mandatory|doit|doivent|devra|devront|"
    r"est\s+tenu(?:e)?\s+de|sont\s+tenu(?:e)?s\s+de|garantit|obligatoire|"
    r"exig[ée]e?|requise?|ne\s+(?:peut|peuvent|doit|doivent)\s+"
    r"(?:pas|en\s+aucun\s+cas|jamais|aucunement))\b",
    re.IGNORECASE,
)
NEGATED_OBLIGATION_PATTERN = re.compile(
    r"\b(?:n['’]est\s+pas\s+(?:tenu(?:e)?\s+de|obligatoire|exig[ée]e?|requise?)|"
    r"ne\s+sont\s+pas\s+(?:tenu(?:e)?s\s+de|obligatoires|exig[ée]e?s|requises?)|"
    r"sans\s+obligation\s+de|is\s+not\s+required|are\s+not\s+required|"
    r"not\s+mandatory)\b",
    re.IGNORECASE,
)
NEGATED_PROHIBITION_PATTERN = re.compile(
    r"\b(?:ne\s+(?:peut|peuvent|doit|doivent)\s+"
    r"(?:pas|en\s+aucun\s+cas|jamais|aucunement)|must\s+not|shall\s+not)\b",
    re.IGNORECASE,
)
SENTENCE_BOUNDARY_PATTERN = re.compile(
    r"(?<!\b[A-Z]\d)(?<!\b\d)(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bvs)(?<!\bNo)(?<=[.!?])\s+"
)
REQUIREMENT_CODE_PATTERN = re.compile(
    r"^\s*(?:[•\-–—*]\s*)?([A-Z]\d+|\d+)\.\s+",
)
COLON_LABEL_PATTERN = re.compile(
    r"^\s*(?:[•\-–—*]\s*)?([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ0-9 /\-']{1,40}):\s+",
)
EVALUATION_CRITERION_PATTERN = re.compile(
    r"\b\d+\s*(?:points?|pts|%)\b",
    re.IGNORECASE,
)
BULLET_ITEM_PATTERN = re.compile(
    r"^(?:[•\-–—*]\s+|[A-Z]?\d+[.)]\s+|\([a-z0-9]+\)\s+)"
)
MAX_CANDIDATES = 500

_EVALUATION_TEXT_PATTERN = re.compile(
    r"\b(?:seront?\s+evaluee?s?|sont\s+evaluee?s?|evalue(?:e|es|s)?\s+selon|"
    r"evaluated\s+(?:according|based|on)|evaluation\s+criteria|"
    r"criteria\s+for\s+(?:evaluation|award)|award\s+criteria|"
    r"notation|scoring|bareme|ponderation|"
    r"prix\s+le\s+plus\s+bas|lowest\s+(?:price|evaluated)|least\s+cost|"
    r"most\s+economically\s+advantageous|mieux[- ]disant|moins[- ]disant|"
    r"attribution\s+(?:sera\s+)?au\s+mieux[- ]disant)\b"
)
_EVALUATION_EXCLUSION = re.compile(
    r"\b(?:methodology|methodologie|installation|configuration|"
    r"soumissionnaires?\s+doivent?|bidder\s+must)\b"
)
_ADMIN_STRONG = re.compile(
    r"\b(?:business\s+registration|legal\s+registration|"
    r"registration\s+certificate|tax\s+compliance|tax\s+certificate|"
    r"social\s+security|insolvent|liquidation|signed\s+offer\s+letter|"
    r"offer\s+letter|confirm\s+acceptance|i/we\s+certify|"
    r"pieces?\s+administratives?|registre\s+national\s+des\s+entreprises|"
    r"situation\s+fiscale|administration\s+fiscale|attestation\s+fiscale|"
    r"attestation\s+de\s+situation\s+fiscale|quitus\s+fiscal|"
    r"registre\s+de\s+commerce|extrait\s+du\s+registre|cnss|"
    r"securite\s+sociale|declaration\s+sur\s+l[' ]honneur|"
    r"cachet\s+et\s+la\s+signature|non\s+faillite|certificat\s+de\s+non|"
    r"declaration\s+fiscale|immatriculation)\b"
)
_FINANCIAL_STRONG = re.compile(
    r"\b(?:bid\s+bond|bank\s+guarantee|performance\s+bond|"
    r"financial\s+guarantee|financial\s+statement|turnover|"
    r"financial\s+offer|unit\s+price|line\s+total|grand\s+total|"
    r"applicable\s+taxes|tunisian\s+dinars?|dinars?|currency|"
    r"prices?\s+must|price\s+must|cautionnement|cautions?\s+personnelles?|"
    r"garantie\s+financiere|garantie\s+bancaire|garantie\s+provisoire|"
    r"garantie\s+definitive|garantie\s+de\s+bonne\s+execution|"
    r"garantie\s+de\s+soumission|garantie\s+d[' ]execution|"
    r"offre\s+financiere|bordereaux?\s+des\s+prix|prix\s+offerts?|"
    r"fermes?\s+et\s+non\s+revisables?|toutes\s+taxes\s+comprises|"
    r"hors\s+taxes|chiffre\s+d[' ]affaires|bilan\s+financier|"
    r"etats\s+financiers|depot\s+de\s+garantie|retenue\s+de\s+garantie|"
    r"conditions?\s+financieres?|capacite\s+financiere)\b"
)
_FINANCIAL_HEADING = (
    "financial", "financiere", "pricing", "price schedule", "prix",
    "commercial offer", "offre financiere", "bordereau des prix",
    "cautionnement", "les garanties", "conditions financieres",
)
_CONTRACT_HEADING = (
    "contract condition", "contractual", "terms and conditions",
    "general conditions", "conditions du marche", "conditions d'ex",
    "clauses contractuelles", "clauses administratives", "cadre juridique",
    "penalites", "garantie", "reception", "delai de livraison",
)
_LEGAL_STRONG = re.compile(
    r"\b(?:confidentiality|confidentialite|not\s+disclose|third\s+parties|"
    r"procuring\s+entity\s+may\s+inspect|at\s+no\s+additional\s+cost|"
    r"final\s+acceptance|warranty|warranties|warranty\s+repairs|"
    r"lawful|legal|legislation|regulation|insurance|assurance|liability|"
    r"responsabilite|indemnity|arbitration|litige|cadre\s+juridique|"
    r"decret|marches\s+publics|penalite|penalites|resiliation|"
    r"reception\s+provisoire|reception\s+definitive|"
    r"delai\s+de\s+garantie|duree\s+de\s+garantie|"
    r"garantit\s+le\s+materiel|vice\s+de\s+fabrication|"
    r"defaut\s+de\s+matiere|force\s+majeure|maintenance|"
    r"contractuel|contractual|clause\s+contractuelle)\b"
)
_TECHNICAL_TESTING = re.compile(
    r"\b(?:essais?|tests?|testing|controle\s+technique|verification\s+technique)\b"
)
_TECHNICAL_SUBJECT = re.compile(
    r"\b(?:materiel|equipements?|logiciels?|systemes?|installation|"
    r"performance|specifications?\s+techniques?|composants?|produits?)\b"
)
_TECHNICAL_CONFORMANCE = re.compile(
    r"\b(?:specifications?\s+techniques?|conforme|conformite|normes?|"
    r"caracteristiques?|neuf|neuve|performances?|capacite|processeur|"
    r"memoire|logiciel|technique|technical|datasheet|compliance\s+matrix)\b"
)
_TECHNICAL_STRONG = re.compile(
    r"\b(?:technique|technical|specification|specifications|materiel|"
    r"equipement|equipements|logiciel|logiciels|norme|normes|conforme|"
    r"caracteristique|performance|processeur|memoire|datasheet|"
    r"compliance\s+matrix|installation|configuration|maintenance\s+preventive)\b"
)
_DELIVERY_PATTERN = re.compile(
    r"\b(?:livraison|livrer|livre|livres|livree|livrees|delai\s+de\s+livraison|"
    r"delivery|deliver|delai|delay|jours?|days?)\b"
)
_SUBMISSION_STRONG = re.compile(
    r"\b(?:submit|submission|submitted|envelope|enveloppe|deadline|"
    r"bid\s+validity|tender\s+validity|offer\s+validity|validite\s+de\s+l[' ]offre|"
    r"validite\s+des\s+offres|searchable\s+pdf|subject\s+line|"
    r"late\s+submissions?|clarifications?\s+questions?|"
    r"modifier\s+(?:son|sa|leur)?\s*offre|periode\s+de\s+validite|"
    r"delai\s+de\s+validite|"
    r"presenter\s+leurs\s+offres|presentees\s+comme\s+suit|soumis\s+en\s+ligne|"
    r"offre\s+electronique|voie\s+postale|rapide[- ]poste|depot\s+des\s+offres|"
    r"date\s+limite|eclaircissements|tuneps|remise\s+des\s+offres|"
    r"presentation\s+des\s+offres|soumission\s+en\s+ligne)\b"
)
_SUBMISSION_HEADING = (
    "submission instruction", "timetable", "clarification",
    "depot des offres", "presentation des offres", "remise des offres",
    "validite des offres", "validite de l'offre", "soumission",
)
_ELIGIBILITY_STRONG = re.compile(
    r"\b(?:eligible|eligibility|qualification|licensed|license|"
    r"completed|client\s+references?|completion\s+certificates?|"
    r"comparable\s+contracts?|manufacturer\s+authorization|"
    r"authorized\s+reseller|five\s+years|years\s+of\s+experience|"
    r"conditions?\s+de\s+participation|peuvent\s+participer|"
    r"capacite\s+technique|capacite\s+financiere|references?|"
    r"marches\s+similaires|autorisation\s+du\s+fabricant|"
    r"revendeur\s+agree|justifiants?\s+des\s+garanties|agrement|"
    r"moyens\s+humains|moyens\s+materiels|experience\s+similaire)\b"
)
_ADMIN_GENERIC = re.compile(
    r"\b(?:tax|fiscal|social\s+security|cnss|registration\s+certificate|"
    r"business\s+registration|legal\s+registration|declaration|insolvent|"
    r"liquidation|offer\s+letter|confirm\s+acceptance|administratif|"
    r"administratives?|administrative|attestation|certificat|quitus|"
    r"immatriculation|pieces?\s+administratives?|documents?\s+administratifs?)\b"
)
_GENERIC_DOCUMENTS = re.compile(r"\bdocuments?\b")


@dataclass(frozen=True)
class RequirementCandidate:
    source_document_id: UUID
    page_number: int | None
    section_heading: str | None
    evidence_excerpt: str
    title: str
    category: RequirementCategory
    mandatory: bool
    confidence: float
    requirement_code: str | None = None
    obligation_type: ObligationType = "mandatory"
    condition_text: str | None = None
    actor: str = ACTOR_UNKNOWN
    lifecycle_stage: str = LIFECYCLE_UNKNOWN
    clause_type: str = CLAUSE_OBLIGATION
    extraction_confidence: float | None = None
    classification_confidence: float | None = None
    evidence_quality: str | None = None
    warnings: tuple[str, ...] = ()
    occurrences: tuple[EvidenceOccurrence, ...] = ()


def extract_requirement_code(text: str) -> str | None:
    match = REQUIREMENT_CODE_PATTERN.match(text)
    if match:
        return match.group(1)
    return None


def build_requirement_title(text: str, code: str | None = None) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^\s*[•\-–—*]\s*", "", cleaned)
    if code:
        cleaned = re.sub(rf"^{re.escape(code)}\.\s*", "", cleaned)
    colon_match = COLON_LABEL_PATTERN.match(text)
    if colon_match and not code:
        label = colon_match.group(1).strip()
        rest = text[colon_match.end():].strip()
        summary = f"{label}: {rest}"
    else:
        summary = f"{code}: {cleaned}" if code else cleaned
    if len(summary) <= 110:
        return summary
    cut = summary[:107].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}..."


def _is_contract_heading(section_heading: str | None) -> bool:
    heading = fold_text(section_heading or "")
    return any(term in heading for term in _CONTRACT_HEADING)


def classify_category(
    text: str,
    section_heading: str | None = None,
    *,
    actor: str | None = None,
) -> RequirementCategory:
    value = fold_text(text)
    heading = fold_text(section_heading or "")

    # 1. Evaluation criteria and award rules.
    eval_heading = any(
        term in heading
        for term in (
            "evaluation", "evaluation", "award criteria", "scoring",
            "notation", "criteres", "criteria", "bareme",
        )
    )
    if (eval_heading and EVALUATION_CRITERION_PATTERN.search(value)) or (
        _EVALUATION_TEXT_PATTERN.search(value)
        and not _EVALUATION_EXCLUSION.search(value)
    ) or (
        eval_heading
        and any(term in value for term in ("points", "criteres", "criteria"))
        and not _EVALUATION_EXCLUSION.search(value)
    ):
        return "EVALUATION"

    # 2. Administrative identity, registration, declarations and certificates.
    if _ADMIN_STRONG.search(value):
        return "ADMINISTRATIVE"

    # 3. Financial guarantees, bonds, pricing and financial capacity.
    if _FINANCIAL_STRONG.search(value) or (
        any(term in heading for term in _FINANCIAL_HEADING)
        and not (
            _SUBMISSION_STRONG.search(value)
            or _TECHNICAL_STRONG.search(value)
            or _ELIGIBILITY_STRONG.search(value)
        )
    ):
        return "FINANCIAL"

    # 4. Supplier/contractor delivery obligations with a deadline are contractual.
    if (
        actor in {ACTOR_SUPPLIER, ACTOR_CONTRACTOR}
        and _DELIVERY_PATTERN.search(value)
        and not _TECHNICAL_CONFORMANCE.search(value)
        and not _SUBMISSION_STRONG.search(value)
    ):
        return "LEGAL"

    # 5. Contractual clauses, warranties and legal conditions.
    if _is_contract_heading(section_heading) or _LEGAL_STRONG.search(value):
        if "warranty statement" not in value:
            return "LEGAL"

    # 6. Technical testing and acceptance tests (not generic legal clauses).
    if _TECHNICAL_TESTING.search(value) and _TECHNICAL_SUBJECT.search(value):
        if "reception definitive" not in value and "final acceptance" not in value:
            return "TECHNICAL"

    # 7. Submission and procedural instructions.
    submission_heading = any(term in heading for term in _SUBMISSION_HEADING)
    if (
        _SUBMISSION_STRONG.search(value)
        or (
            submission_heading
            and not (
                _TECHNICAL_STRONG.search(value)
                or _ELIGIBILITY_STRONG.search(value)
                or _ADMIN_STRONG.search(value)
            )
        )
    ):
        if not any(term in value for term in ("tax", "fiscal", "business registration", "cnss")):
            return "SUBMISSION"

    # 8. Eligibility and experience.
    if _ELIGIBILITY_STRONG.search(value):
        return "ELIGIBILITY"

    # 9. Administrative documents (including generic post-award document duties).
    if _ADMIN_GENERIC.search(value):
        return "ADMINISTRATIVE"
    if _GENERIC_DOCUMENTS.search(value) and not _TECHNICAL_STRONG.search(value):
        return "ADMINISTRATIVE"

    return "TECHNICAL"


def _contract_context(
    category: RequirementCategory,
    section_heading: str | None,
    *,
    is_contract_clause: bool,
) -> bool:
    return (
        is_contract_clause
        or category == "LEGAL"
        or _is_contract_heading(section_heading)
    )


def classify_obligation(
    text: str,
    category: RequirementCategory,
    section_heading: str | None = None,
    *,
    is_eval_row: bool = False,
    is_contract_clause: bool = False,
) -> tuple[bool, ObligationType, str | None]:
    analysis = analyze_clause(text, section_heading)
    if is_eval_row or category == "EVALUATION":
        return False, "evaluation", None
    if _contract_context(category, section_heading, is_contract_clause=is_contract_clause):
        mandatory = bool(
            analysis.positive_obligation
            or analysis.prohibition
            or is_contract_clause
        )
        return mandatory, "contractual", None
    if analysis.non_obligation:
        return False, "optional", None
    if analysis.conditional:
        return False, "conditional", analysis.condition_text
    if analysis.prohibition:
        return True, "mandatory", None
    if analysis.soft_optional and not analysis.positive_obligation:
        return False, "optional", None
    is_mandatory = bool(analysis.positive_obligation or analysis.imperative)
    return is_mandatory, ("mandatory" if is_mandatory else "optional"), None


def _is_irrelevant_candidate(
    text: str,
    analysis: ClauseAnalysis,
    *,
    is_eval_row: bool,
    is_contract_clause: bool,
    category: RequirementCategory,
) -> bool:
    stripped = text.strip()
    folded = fold_text(stripped)
    if looks_like_blank_template(stripped):
        return True
    if re.match(
        r"^(?:elements?\s+a\s+fournir\b|"
        r"apres\s+avoir\s+apprecie\s+a\s+mon\s+point\s+de\s+vue\b)",
        folded,
    ):
        return True
    if is_eval_row or is_contract_clause:
        return False
    if analysis.clause_type == CLAUSE_INFORMATIONAL:
        return True
    if analysis.authority_discretion:
        return True
    if analysis.actor in {ACTOR_AUTHORITY, ACTOR_COMMITTEE} and analysis.clause_type in {
        CLAUSE_OBLIGATION,
        CLAUSE_PERMISSION,
        CLAUSE_PROHIBITION,
        CLAUSE_NON_OBLIGATION,
    }:
        return True
    return False


def _split_block_segments(block: ExtractionBlock) -> list[str]:
    text = block.text.strip()
    if not text:
        return []
    if block.kind == "paragraph" and BULLET_ITEM_PATTERN.match(text) and len(text) <= 800:
        return [text]
    if block.kind == "table":
        return [text]
    return [segment for segment in split_sentences(text) if segment]


def _is_evaluation_row(block: ExtractionBlock, excerpt: str) -> bool:
    heading = fold_text(block.section_heading or "")
    if not any(
        term in heading
        for term in ("evaluation", "scoring", "notation", "criteres", "bareme")
    ):
        return False
    if fold_text(excerpt).startswith("total"):
        return False
    return bool(EVALUATION_CRITERION_PATTERN.search(fold_text(excerpt)))


def _is_contract_condition(block: ExtractionBlock, excerpt: str) -> bool:
    if not _is_contract_heading(block.section_heading):
        return False
    return bool(BULLET_ITEM_PATTERN.match(excerpt))


def _classification_confidence(
    text: str,
    category: RequirementCategory,
    heading: str | None,
    analysis: ClauseAnalysis,
) -> float:
    score = 0.58
    if heading:
        score += 0.08
    if analysis.actor_explicit and analysis.actor != ACTOR_UNKNOWN:
        score += 0.1
    if analysis.lifecycle_stage != LIFECYCLE_UNKNOWN:
        score += 0.08
    if analysis.clause_type in {
        CLAUSE_OBLIGATION,
        CLAUSE_PROHIBITION,
        CLAUSE_PERMISSION,
        CLAUSE_CONDITIONAL,
        CLAUSE_NON_OBLIGATION,
        CLAUSE_EVALUATION,
        CLAUSE_IMPERATIVE,
    }:
        score += 0.08
    folded = fold_text(text)
    if category == "TECHNICAL" and not _TECHNICAL_STRONG.search(folded):
        score -= 0.16
    if category != "TECHNICAL":
        score += 0.04
    if analysis.soft_optional:
        score -= 0.06
    if analysis.actor == ACTOR_UNKNOWN and analysis.clause_type != CLAUSE_EVALUATION:
        score -= 0.05
    return round(max(0.35, min(0.95, score)), 2)


def score_classification_confidence(
    text: str,
    category: RequirementCategory,
    heading: str | None,
    analysis: ClauseAnalysis | None = None,
) -> float:
    return _classification_confidence(
        text,
        category,
        heading,
        analysis or analyze_clause(text, heading),
    )


def score_evidence_confidence(
    block: ExtractionBlock,
    excerpt: str,
) -> tuple[float, tuple[str, ...]]:
    return _extraction_confidence(block, excerpt)


def _extraction_confidence(block: ExtractionBlock, excerpt: str) -> tuple[float, tuple[str, ...]]:
    score = 0.94
    warnings: list[str] = []
    if block.kind == "table":
        score -= 0.04
    if block.reconstructed:
        score -= 0.05
        warnings.append(
            "Evidence paragraph was reconstructed from wrapped PDF lines; "
            "verify it against the source layout."
        )
    if block.ocr_derived:
        score -= 0.25
        warnings.append(
            "Text was read with OCR; compare the evidence with the original scanned page."
        )
    complete = has_terminal_punctuation(excerpt.strip()) or " | " in excerpt
    if not complete:
        score -= 0.1
        warnings.append(
            "Evidence excerpt does not end at a clear sentence boundary; "
            "compare it with the original document."
        )
    if len(excerpt.strip()) < 30:
        score -= 0.05
        warnings.append("Evidence excerpt is short; review its surrounding context.")
    return round(max(0.35, min(0.95, score)), 2), tuple(warnings)


def _lot_signature(excerpt: str, heading: str | None) -> tuple[str, ...]:
    return tuple(sorted(extract_lot_identifiers(excerpt, heading)))


def detect_requirements(
    source_document_id: UUID,
    blocks: list[ExtractionBlock],
) -> list[RequirementCandidate]:
    candidates: list[RequirementCandidate] = []
    index_by_key: dict[tuple[str, str, tuple[str, ...]], int] = {}

    for block in blocks:
        if block.kind == "heading":
            continue
        for excerpt in _split_block_segments(block):
            if len(excerpt) < 20 or len(excerpt) > 2_000:
                continue
            analysis = analyze_clause(excerpt, block.section_heading)
            is_eval_row = _is_evaluation_row(block, excerpt)
            is_contract_clause = _is_contract_condition(block, excerpt)
            has_modal_signal = (
                analysis.positive_obligation
                or analysis.prohibition
                or analysis.permission
                or analysis.soft_optional
                or analysis.non_obligation
                or analysis.conditional
                or analysis.imperative
            )
            if not (
                has_modal_signal
                or is_eval_row
                or is_contract_clause
                or analysis.evaluation_rule
            ):
                continue

            category = classify_category(
                excerpt,
                block.section_heading,
                actor=analysis.actor,
            )
            if is_eval_row:
                category = "EVALUATION"
            if _is_irrelevant_candidate(
                excerpt,
                analysis,
                is_eval_row=is_eval_row,
                is_contract_clause=is_contract_clause,
                category=category,
            ):
                continue

            mandatory, obligation_type, condition_text = classify_obligation(
                excerpt,
                category,
                block.section_heading,
                is_eval_row=is_eval_row,
                is_contract_clause=is_contract_clause,
            )
            occurrence = EvidenceOccurrence(
                source_document_id=source_document_id,
                page_number=block.page_number,
                section_heading=block.section_heading,
                evidence_excerpt=excerpt,
                ocr_derived=block.ocr_derived,
                reconstructed=block.reconstructed,
            )
            key = (
                normalized_key(excerpt),
                category,
                _lot_signature(excerpt, block.section_heading),
            )
            if not key[0]:
                continue
            if key in index_by_key:
                existing_index = index_by_key[key]
                existing = candidates[existing_index]
                if all(
                    (item.source_document_id, item.page_number, item.evidence_excerpt)
                    != (occurrence.source_document_id, occurrence.page_number, occurrence.evidence_excerpt)
                    for item in existing.occurrences
                ):
                    candidates[existing_index] = replace(
                        existing,
                        occurrences=existing.occurrences + (occurrence,),
                        warnings=tuple(
                            dict.fromkeys((*existing.warnings, *analysis.ambiguity_warnings))
                        ),
                    )
                continue
            if len(candidates) >= MAX_CANDIDATES:
                return candidates

            extraction_conf, evidence_warnings = score_evidence_confidence(block, excerpt)
            classification_conf = score_classification_confidence(
                excerpt, category, block.section_heading, analysis
            )
            confidence = round(
                max(
                    0.3,
                    min(
                        0.95,
                        extraction_conf * 0.55 + classification_conf * 0.45,
                    ),
                ),
                2,
            )
            warnings = list(
                dict.fromkeys(
                    (
                        *analysis.ambiguity_warnings,
                        *evidence_warnings,
                        *(
                            ("Conditional requirement; confirm whether it applies.",)
                            if obligation_type == "conditional"
                            else ()
                        ),
                    )
                )
            )
            code = extract_requirement_code(excerpt)
            title = build_requirement_title(excerpt, code)
            index_by_key[key] = len(candidates)
            candidates.append(
                RequirementCandidate(
                    source_document_id=source_document_id,
                    page_number=block.page_number,
                    section_heading=block.section_heading,
                    evidence_excerpt=excerpt,
                    title=title,
                    category=category,
                    mandatory=mandatory,
                    confidence=confidence,
                    requirement_code=code,
                    obligation_type=obligation_type,
                    condition_text=condition_text,
                    actor=analysis.actor,
                    lifecycle_stage=analysis.lifecycle_stage,
                    clause_type=analysis.clause_type,
                    extraction_confidence=extraction_conf,
                    classification_confidence=classification_conf,
                    evidence_quality=(
                        "ocr"
                        if block.ocr_derived
                        else ("incomplete" if not has_terminal_punctuation(excerpt.strip()) and " | " not in excerpt else ("reconstructed" if block.reconstructed else "exact"))
                    ),
                    warnings=tuple(warnings),
                    occurrences=(occurrence,),
                )
            )
    return candidates
