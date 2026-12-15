from __future__ import annotations

from dataclasses import dataclass
import re
from uuid import UUID

from app.intelligence.extraction.document import ExtractionBlock
from app.schemas.analysis import ObligationType, RequirementCategory

OBLIGATION_PATTERN = re.compile(
    r"\b(?:"
    r"must|shall|required\s+to|is\s+required\s+to|are\s+required\s+to|"
    r"should|may|submit|provide|attach|include|furnish|deliver|"
    r"confirm|describe|certify|demonstrate|ensure|state|specify|"
    r"doit|doivent|devra|devront|est\s+tenu(?:e)?\s+de|sont\s+tenu(?:e)?s\s+de|"
    r"fournir|pr[ée]senter|soumettre|joindre|remettre|"
    r"livrer|garantir|certifier|attester|justifier|"
    r"obligatoire|exig[ée]e?|requise?|"
    r"peut|peuvent|facultative?"
    r")\b",
    re.IGNORECASE,
)
MANDATORY_PATTERN = re.compile(
    r"\b(?:"
    r"must|shall|required|mandatory|"
    r"doit|doivent|devra|devront|est\s+tenu(?:e)?\s+de|sont\s+tenu(?:e)?s\s+de|"
    r"obligatoire|exig[ée]e?|requise?|"
    r"ne\s+(?:peut|peuvent|doit|doivent)\s+(?:pas|en\s+aucun\s+cas|jamais|aucunement)"
    r")\b|"
    r"^(?:[•\-\*]\s*)?(?:[A-Z]?\d+[.)]\s+)?(?:"
    r"provide|submit|confirm|describe|attach|include|furnish|deliver|"
    r"fournir|pr[ée]senter|soumettre|joindre|remettre|livrer"
    r")\b",
    re.IGNORECASE,
)
NEGATED_OBLIGATION_PATTERN = re.compile(
    r"\b(?:"
    r"n['’]est\s+pas\s+(?:tenu(?:e)?\s+de|obligatoire|exig[ée]e?|requise?)|"
    r"ne\s+sont\s+pas\s+(?:tenu(?:e)?s\s+de|obligatoires|exig[ée]e?s|requises?)|"
    r"sans\s+obligation\s+de|"
    r"is\s+not\s+required|are\s+not\s+required|not\s+mandatory"
    r")\b",
    re.IGNORECASE,
)
NEGATED_PROHIBITION_PATTERN = re.compile(
    r"\b(?:ne\s+(?:peut|peuvent|doit|doivent)\s+(?:pas|en\s+aucun\s+cas|jamais|aucunement)|must\s+not|shall\s+not)\b",
    re.IGNORECASE,
)
CONDITIONAL_PATTERN = re.compile(
    r"\b("
    r"where\s+applicable|if\s+applicable|(?<!not\s)subject\s+to\s+[^.;]+|unless\s+[^.;]+|"
    r"le\s+cas\s+[ée]ch[ée]ant|s['’]il\s+y\s+a\s+lieu|selon\s+le\s+cas|(?<!non\s)sous\s+r[ée]serve\s+de\s+[^.;]+"
    r")\b",
    re.IGNORECASE,
)
SOFT_OPTIONAL_PATTERN = re.compile(
    r"\b(?:may|should|optional|preferred|recommended|peut|peuvent|devrait|devraient|facultative?)\b",
    re.IGNORECASE,
)
REQUIREMENT_CODE_PATTERN = re.compile(
    r"^\s*(?:[•\-\*]\s*)?([A-Z]\d+|\d+)\.\s+",
)
COLON_LABEL_PATTERN = re.compile(
    r"^\s*(?:[•\-\*]\s*)?([A-Za-z][A-Za-z0-9 /\-]{1,40}):\s+",
)
EVALUATION_CRITERION_PATTERN = re.compile(
    r"\b\d+\s*(?:points?|pts|%)\b",
    re.IGNORECASE,
)
BULLET_ITEM_PATTERN = re.compile(
    r"^(?:[•\-\*]\s+|[A-Z]?\d+[.)]\s+|\([a-z0-9]+\)\s+)"
)
SENTENCE_BOUNDARY_PATTERN = re.compile(
    r"(?<!\b[A-Z]\d)(?<!\b\d)(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bvs)(?<!\bNo)(?<=[.!?])\s+"
)
MAX_CANDIDATES = 500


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


def extract_requirement_code(text: str) -> str | None:
    match = REQUIREMENT_CODE_PATTERN.match(text)
    if match:
        return match.group(1)
    return None


def build_requirement_title(text: str, code: str | None = None) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^\s*[•\-\*]\s*", "", cleaned)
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


def classify_obligation(
    text: str,
    category: RequirementCategory,
    section_heading: str | None = None,
    *,
    is_eval_row: bool = False,
    is_contract_clause: bool = False,
) -> tuple[bool, ObligationType, str | None]:
    heading = (section_heading or "").casefold()
    if is_eval_row or category == "EVALUATION":
        return False, "evaluation", None

    has_must = bool(
        re.search(
            r"\b(?:must|shall|required|mandatory|doit|doivent|devra|devront|"
            r"est\s+tenu(?:e)?\s+de|sont\s+tenu(?:e)?s\s+de|obligatoire|exig[ée]e?|requise?)\b",
            text,
            re.IGNORECASE,
        )
    )
    has_prohibition = bool(NEGATED_PROHIBITION_PATTERN.search(text))
    has_negated_obligation = bool(NEGATED_OBLIGATION_PATTERN.search(text))

    if is_contract_clause or category == "LEGAL" or any(
        term in heading
        for term in (
            "contract condition",
            "contractual",
            "terms and conditions",
            "general conditions",
            "conditions du march",
            "conditions d'ex",
            "clauses administratives",
        )
    ):
        return (has_must or has_prohibition or is_contract_clause), "contractual", None

    if has_negated_obligation:
        return False, "optional", None

    cond_match = CONDITIONAL_PATTERN.search(text)
    if cond_match:
        return False, "conditional", f"Conditional requirement: {cond_match.group(1).strip()}"

    if has_prohibition:
        return True, "mandatory", None

    if SOFT_OPTIONAL_PATTERN.search(text) and not has_must:
        return False, "optional", None

    is_mandatory = bool(MANDATORY_PATTERN.search(text))
    return is_mandatory, ("mandatory" if is_mandatory else "optional"), None


def classify_category(
    text: str,
    section_heading: str | None = None,
) -> RequirementCategory:
    value = text.casefold()
    heading = (section_heading or "").casefold()

    # 1. Evaluation criteria
    eval_heading = any(
        term in heading
        for term in (
            "evaluation",
            "évaluation",
            "award criteria",
            "scoring",
            "notation",
            "critères",
            "criteres",
        )
    )
    if (
        eval_heading and EVALUATION_CRITERION_PATTERN.search(value)
    ) or (
        (
            eval_heading
            or any(
                term in value
                for term in (
                    "evaluation",
                    "évaluation",
                    "scoring",
                    "award criteria",
                    "critères d'évaluation",
                    "criteres d'evaluation",
                    "barème",
                    "bareme",
                    "pondération",
                    "ponderation",
                    "points",
                )
            )
        )
        and not any(
            term in value
            for term in ("methodology", "installation", "configuration", "soumissionnaires doivent")
        )
    ):
        return "EVALUATION"

    # 2. Administrative identity/registration/declaration checks before generic "legal"
    if any(
        term in value
        for term in (
            "business registration",
            "legal registration",
            "registration certificate",
            "tax compliance",
            "tax certificate",
            "social security",
            "insolvent",
            "liquidation",
            "signed offer letter",
            "offer letter",
            "confirm acceptance",
            "i/we certify",
            "pièces administratives",
            "pieces administratives",
            "registre national des entreprises",
            "situation fiscale",
            "administration fiscale",
            "attestation fiscale",
            "cnss",
            "sécurité sociale",
            "securite sociale",
            "déclaration sur l'honneur",
            "declaration sur l'honneur",
            "cachet et la signature",
            "non faillite",
        )
    ):
        return "ADMINISTRATIVE"

    # 3. Contractual / Legal conditions (keep distinct from bidder technical/submission duties)
    is_contract_section = any(
        term in heading
        for term in (
            "contract condition",
            "contractual",
            "terms and conditions",
            "general conditions",
            "conditions du march",
            "conditions d'ex",
            "pénalités",
            "penalites",
            "cadre juridique",
        )
    )
    if is_contract_section or any(
        term in value
        for term in (
            "confidentiality",
            "not disclose",
            "third parties",
            "procuring entity may inspect",
            "at no additional cost",
            "final acceptance",
            "warranty repairs",
            "lawful",
            "legal",
            "legislation",
            "regulation",
            "insurance",
            "liability",
            "indemnity",
            "arbitration",
            "cadre juridique",
            "décret",
            "decret",
            "marchés publics",
            "marches publics",
            "pénalité",
            "pénalités",
            "penalite",
            "penalites",
            "résiliation",
            "resiliation",
            "réception provisoire",
            "réception définitive",
            "reception provisoire",
            "reception definitive",
            "délai de garantie",
            "delai de garantie",
            "retenue de garantie",
            "confidentialité",
            "confidentialite",
            "force majeure",
        )
    ):
        # Technical submission "warranty statement" belongs to TECHNICAL, not LEGAL
        if "warranty statement" not in value:
            return "LEGAL"

    # 4. Financial requirements (check before SUBMISSION so "submit prices" -> FINANCIAL)
    is_financial_section = any(
        term in heading
        for term in (
            "financial",
            "pricing",
            "price schedule",
            "commercial offer",
            "offre financière",
            "offre financiere",
            "bordereau des prix",
            "cautionnement",
        )
    )
    if is_financial_section or any(
        term in value
        for term in (
            "bid bond",
            "bank guarantee",
            "turnover",
            "financial statement",
            "financial guarantee",
            "financial offer",
            "unit price",
            "line total",
            "grand total",
            "applicable taxes",
            "tunisian dinars",
            "currency",
            "prices must",
            "price must",
            "cautionnement",
            "offre financière",
            "offre financiere",
            "bordereau des prix",
            "bordereaux des prix",
            "prix offerts",
            "fermes et non révisables",
            "fermes et non revisables",
            "toutes taxes comprises",
            "hors taxes",
            "chiffre d'affaires",
            "bilan financier",
            "états financiers",
            "etats financiers",
            "dinars",
        )
    ):
        return "FINANCIAL"

    # 5. Submission / Procedural instructions
    is_submission_section = any(
        term in heading
        for term in (
            "submission instruction",
            "timetable",
            "clarification",
            "dépôt des offres",
            "depot des offres",
            "présentation des offres",
            "presentation des offres",
        )
    )
    if is_submission_section or any(
        term in value
        for term in (
            "submit",
            "submission",
            "envelope",
            "deadline",
            "bid validity",
            "tender validity",
            "searchable pdf",
            "subject line",
            "late submissions",
            "clarification question",
            "présenter leurs offres",
            "presenter leurs offres",
            "présentées comme suit",
            "presentees comme suit",
            "soumis en ligne",
            "offre électronique",
            "offre electronique",
            "voie postale",
            "rapide-poste",
            "dépôt des offres",
            "depot des offres",
            "date limite",
            "validité de l'offre",
            "validite de l'offre",
            "éclaircissements",
            "eclaircissements",
            "tuneps",
        )
    ):
        # "tax compliance certificate valid on the submission deadline" is ADMINISTRATIVE
        if (
            "tax" not in value
            and "business registration" not in value
            and "fiscale" not in value
            and "cnss" not in value
        ):
            return "SUBMISSION"

    # 6. Eligibility & Experience
    if any(
        term in value
        for term in (
            "eligible",
            "eligibility",
            "qualification",
            "licensed",
            "license",
            "completed",
            "client references",
            "completion certificates",
            "comparable contracts",
            "manufacturer authorization",
            "authorized reseller",
            "five years",
            "years of experience",
            "conditions de participation",
            "capacité technique",
            "capacite technique",
            "capacité financière",
            "capacite financiere",
            "références",
            "references",
            "marchés similaires",
            "marches similaires",
            "autorisation du fabricant",
            "revendeur agréé",
            "revendeur agree",
            "justifiants des garanties",
            "agrément",
            "agrement",
        )
    ):
        return "ELIGIBILITY"

    # 7. Administrative
    if any(
        term in value
        for term in (
            "tax",
            "social security",
            "registration certificate",
            "business registration",
            "legal registration",
            "declaration",
            "insolvent",
            "liquidation",
            "offer letter",
            "confirm acceptance",
            "administratif",
            "administrative",
            "attestation",
            "déclaration",
            "declaration",
        )
    ):
        return "ADMINISTRATIVE"

    return "TECHNICAL"


def _split_block_segments(block: ExtractionBlock) -> list[str]:
    text = block.text.strip()
    if not text:
        return []
    # Keep bullet items intact as a single requirement/clause when reasonably bounded
    if block.kind == "paragraph" and BULLET_ITEM_PATTERN.match(text) and len(text) <= 800:
        return [text]
    if block.kind == "table":
        return [text]
    return [seg.strip() for seg in SENTENCE_BOUNDARY_PATTERN.split(text) if seg.strip()]


def _dedup_key(text: str) -> str:
    # Normalize whitespace, punctuation, and table pipe separators to prevent overlap duplicates
    cleaned = re.sub(r"[\W_]+", " ", text.casefold())
    return " ".join(cleaned.split())


def _is_evaluation_row(block: ExtractionBlock, excerpt: str) -> bool:
    heading = (block.section_heading or "").casefold()
    if not any(term in heading for term in ("evaluation", "évaluation", "scoring", "notation")):
        return False
    if excerpt.casefold().startswith("total"):
        return False
    return bool(EVALUATION_CRITERION_PATTERN.search(excerpt))


def _is_contract_condition(block: ExtractionBlock, excerpt: str) -> bool:
    heading = (block.section_heading or "").casefold()
    if not any(
        term in heading
        for term in ("contract condition", "contractual", "terms and conditions", "general conditions")
    ):
        return False
    return bool(BULLET_ITEM_PATTERN.match(excerpt))


def detect_requirements(
    source_document_id: UUID,
    blocks: list[ExtractionBlock],
) -> list[RequirementCandidate]:
    candidates: list[RequirementCandidate] = []
    seen: set[str] = set()
    for block in blocks:
        if block.kind == "heading":
            continue
        for excerpt in _split_block_segments(block):
            if len(excerpt) < 20 or len(excerpt) > 2_000:
                continue
            is_eval_row = _is_evaluation_row(block, excerpt)
            is_contract_clause = _is_contract_condition(block, excerpt)
            if not is_eval_row and not is_contract_clause and not OBLIGATION_PATTERN.search(excerpt):
                continue

            key = _dedup_key(excerpt)
            if not key or key in seen:
                continue
            seen.add(key)

            category = classify_category(excerpt, block.section_heading)
            code = extract_requirement_code(excerpt)
            mandatory, obligation_type, condition_text = classify_obligation(
                excerpt,
                category,
                block.section_heading,
                is_eval_row=is_eval_row,
                is_contract_clause=is_contract_clause,
            )
            title = build_requirement_title(excerpt, code)
            confidence = 0.88 if mandatory else (0.78 if obligation_type == "conditional" else 0.72)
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
                )
            )
            if len(candidates) >= MAX_CANDIDATES:
                return candidates
    return candidates
