from __future__ import annotations

from dataclasses import dataclass
import re

from app.intelligence.text_utils import fold_text


Actor = str
LifecycleStage = str
ClauseType = str

ACTOR_BIDDER: Actor = "bidder"
ACTOR_CANDIDATE: Actor = "candidate"
ACTOR_SELECTED_BIDDER: Actor = "selected_bidder"
ACTOR_CONTRACTOR: Actor = "contractor"
ACTOR_SUPPLIER: Actor = "supplier"
ACTOR_AUTHORITY: Actor = "contracting_authority"
ACTOR_COMMITTEE: Actor = "evaluation_committee"
ACTOR_UNKNOWN: Actor = "unknown"

LIFECYCLE_UNKNOWN = "unknown"
LIFECYCLE_PRE_SUBMISSION = "pre_submission"
LIFECYCLE_SUBMISSION = "submission"
LIFECYCLE_BID_VALIDITY = "bid_validity"
LIFECYCLE_EVALUATION = "evaluation"
LIFECYCLE_AWARD = "award"
LIFECYCLE_POST_AWARD = "post_award"
LIFECYCLE_DELIVERY = "delivery"
LIFECYCLE_INSPECTION = "inspection"
LIFECYCLE_ACCEPTANCE = "acceptance"
LIFECYCLE_WARRANTY = "warranty"

CLAUSE_OBLIGATION = "obligation"
CLAUSE_PROHIBITION = "prohibition"
CLAUSE_PERMISSION = "permission"
CLAUSE_CONDITIONAL = "conditional_obligation"
CLAUSE_AUTHORITY_DISCRETION = "authority_discretion"
CLAUSE_NON_OBLIGATION = "non_obligation"
CLAUSE_EVALUATION = "evaluation_rule"
CLAUSE_CONTRACTUAL = "contractual_clause"
CLAUSE_IMPERATIVE = "imperative_instruction"
CLAUSE_INFORMATIONAL = "informational"


@dataclass(frozen=True)
class ClauseAnalysis:
    actor: Actor
    actor_explicit: bool
    lifecycle_stage: LifecycleStage
    clause_type: ClauseType
    permission: bool
    prohibition: bool
    conditional: bool
    condition_text: str | None
    positive_obligation: bool
    non_obligation: bool
    authority_discretion: bool
    evaluation_rule: bool
    imperative: bool
    soft_optional: bool
    ambiguity_warnings: tuple[str, ...] = ()


_ACTOR_PATTERNS: tuple[tuple[Actor, re.Pattern[str]], ...] = (
    (
        ACTOR_COMMITTEE,
        re.compile(
            r"\b(?:commission\s+(?:d[' ])?evaluation|commission\s+technique|"
            r"jury\s+d[' ]evaluation|evaluation\s+committee|tender\s+committee)\b"
        ),
    ),
    (
        ACTOR_SELECTED_BIDDER,
        re.compile(
            r"\b(?:soumissionnaire\s+retenu|soumissionnaires\s+retenus|"
            r"attributaire|adjudicataire|selected\s+bidder|successful\s+bidder|"
            r"awarded\s+bidder|preferred\s+bidder|winning\s+bidder)\b"
        ),
    ),
    (
        ACTOR_CONTRACTOR,
        re.compile(
            r"\b(?:titulaire\s+du\s+marche|titulaire|contractor|contractant|"
            r"entrepreneur|concessionnaire)\b"
        ),
    ),
    (
        ACTOR_SUPPLIER,
        re.compile(r"\b(?:fournisseur|fournisseurs|supplier|suppliers|vendor|vendor\s+s)\b"),
    ),
    (
        ACTOR_CANDIDATE,
        re.compile(r"\b(?:candidat|candidats|candidate|candidates)\b"),
    ),
    (
        ACTOR_BIDDER,
        re.compile(
            r"\b(?:soumissionnaire|soumissionnaires|bidder|bidders|tenderer|"
            r"tenderers|offeror|offerors|postulant|postulants|"
            r"les\s+offrants|offrant)\b"
        ),
    ),
    (
        ACTOR_AUTHORITY,
        re.compile(
            r"\b(?:acheteur\s+public|autorite\s+contractante|administration|"
            r"pouvoir\s+adjudicateur|maitre\s+d[' ]ouvrage|"
            r"procuring\s+entity|contracting\s+authority|purchaser|"
            r"public\s+body|administration\s+contractante|commission)\b"
        ),
    ),
)

_IMPLICIT_COMMITTEE = re.compile(
    r"\b(?:bids?\s+will\s+be\s+evaluated|offers?\s+will\s+be\s+evaluated|"
    r"les\s+offres\s+seront\s+evaluees|offres\s+seront\s+evaluees)\b"
)

_IMPLICIT_AUTHORITY = re.compile(
    r"\b(?:il\s+peut\s+etre\s+attribue|peut\s+etre\s+attribue|"
    r"il\s+sera\s+attribue|sera\s+attribue|"
    r"l[' ]administration\s+peut|l[' ]acheteur\s+(?:public\s+)?peut|"
    r"la\s+commission\s+peut|le\s+pouvoir\s+adjudicateur\s+peut|"
    r"the\s+(?:procuring\s+entity|contracting\s+authority)\s+may)\b"
)

_LIFECYCLE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        LIFECYCLE_WARRANTY,
        re.compile(
            r"\b(?:garantie\s+(?:du\s+)?materiel|garantie\s+des\s+equipements?|"
            r"duree\s+de\s+garantie|delai\s+de\s+garantie|periode\s+de\s+garantie|"
            r"garantie\s+de\s+\d|vices?\s+de\s+fabrication|vice\s+cache|"
            r"defaut\s+de\s+matiere|defauts?\s+de\s+fabrication|"
            r"warranty|warranties|maintenance|pieces?\s+de\s+rechange|"
            r"spare\s+parts|repairs?)\b"
        ),
    ),
    (
        LIFECYCLE_ACCEPTANCE,
        re.compile(
            r"\b(?:reception\s+definitive|reception\s+provisoire|reception\s+technique|"
            r"acceptation\s+definitive|final\s+acceptance|provisional\s+acceptance|"
            r"acceptance\s+testing|handover|prise\s+de\s+possession)\b"
        ),
    ),
    (
        LIFECYCLE_INSPECTION,
        re.compile(
            r"\b(?:essais?|tests?|testing|inspection|controle\s+technique|"
            r"verification|verifications|conformite\s+technique|"
            r"inspecter|controle\s+qualite|quality\s+control)\b"
        ),
    ),
    (
        LIFECYCLE_POST_AWARD,
        re.compile(
            r"\b(?:apres\s+attribution|apres\s+l[' ]attribution|"
            r"apres\s+la\s+signature|post[- ]award|after\s+award|"
            r"after\s+contract\s+signature|soumissionnaire\s+retenu|"
            r"titulaire\s+du\s+marche|attributaire|adjudicataire|"
            r"execution\s+du\s+marche)\b"
        ),
    ),
    (
        LIFECYCLE_BID_VALIDITY,
        re.compile(
            r"\b(?:validite\s+de\s+l[' ]offre|validite\s+des\s+offres|"
            r"validite\s+de\s+la\s+soumission|offre\s+valable|"
            r"bid\s+validity|offer\s+validity|validity\s+period|"
            r"pendant\s+la\s+periode\s+de\s+validite)\b"
        ),
    ),
    (
        LIFECYCLE_EVALUATION,
        re.compile(
            r"\b(?:evaluation|evaluee?s?|seront\s+evaluees|evaluated|"
            r"notation|scoring|bareme|criteria|critere|"
            r"attribution\s+au\s+mieux[- ]disant|prix\s+le\s+plus\s+bas)\b"
        ),
    ),
    (
        LIFECYCLE_DELIVERY,
        re.compile(
            r"\b(?:livraison|livrer|livre|livres|livree|livrees|"
            r"delai\s+de\s+livraison|delivery|deliver|installed|"
            r"installation|mise\s+en\s+service)\b"
        ),
    ),
    (
        LIFECYCLE_SUBMISSION,
        re.compile(
            r"\b(?:soumission|soumettre|soumises?|depot\s+des\s+offres|"
            r"presentation\s+des\s+offres|date\s+limite|remise\s+des\s+offres|"
            r"submit|submission|submitted|deadline|enveloppe|"
            r"envelope|tuneps|deposer\s+les\s+offres)\b"
        ),
    ),
    (
        LIFECYCLE_AWARD,
        re.compile(
            r"\b(?:attribution|attribue|adjuge|adjudication|award|awarded|"
            r"notification\s+du\s+marche)\b"
        ),
    ),
    (
        LIFECYCLE_PRE_SUBMISSION,
        re.compile(
            r"\b(?:prealable|avant\s+le\s+depot|avant\s+la\s+soumission|"
            r"visite\s+des\s+lieux|clarification|pre[- ]bid|prequalification|"
            r"before\s+submission)\b"
        ),
    ),
)

_DISCRETION_PATTERNS = re.compile(
    r"\b(?:il\s+peut\s+etre\s+attribue|peut\s+etre\s+attribue|"
    r"se\s+reserve\s+le\s+droit|reserve\s+le\s+droit|"
    r"peut\s+(?:decider|demander|exiger|rejeter|annuler|modifier|"
    r"renoncer|attribuer|negocier|accepter)|"
    r"peuvent\s+(?:decider|demander|exiger|rejeter|annuler|modifier|"
    r"renoncer|attribuer|negocier|accepter)|"
    r"the\s+(?:procuring\s+entity|contracting\s+authority|purchaser|"
    r"employer)\s+may\b|"
    r"may\s+(?:reject|accept|cancel|request|waive|modify|award|disqualify)|"
    r"has\s+the\s+right\s+to|has\s+the\s+discretion\s+to|"
    r"n[' ]est\s+pas\s+tenu\s+d[' ]attribuer)\b"
)

_PROHIBITION_PATTERNS = re.compile(
    r"\b(?:ne\s+(?:doit|doivent|peut|peuvent|devra|devront|pourra|pourront)\s+"
    r"(?:pas|jamais|en\s+aucun\s+cas|aucunement|nullement)|"
    r"ne\s+doit\s+en\s+aucun\s+cas|ne\s+peut\s+en\s+aucun\s+cas|"
    r"(?:il\s+est|est|c[' ]est)\s+interdit\s+de|interdiction\s+de|"
    r"il\s+est\s+interdit|sont\s+interdits?|"
    r"must\s+not|shall\s+not|may\s+not|cannot|can\s+not|"
    r"(?:is|are)\s+(?:prohibited|forbidden|not\s+permitted)|"
    r"not\s+allowed\s+to)\b"
)

_NON_OBLIGATION_PATTERNS = re.compile(
    r"\b(?:n[' ]est\s+pas\s+tenu(?:e)?\s+de|ne\s+sont\s+pas\s+tenus?\s+de|"
    r"n[' ]est\s+pas\s+obligatoire|ne\s+sont\s+pas\s+obligatoires?|"
    r"sans\s+obligation\s+de|"
    r"(?:is|are)\s+not\s+required\s+to|not\s+mandatory|"
    r"is\s+not\s+obliged\s+to|no\s+obligation\s+to)\b"
)

_PERMISSION_PATTERNS = re.compile(
    r"\b(?:peut|peuvent|pourra|pourront|"
    r"(?:est|sont)\s+autorises?\s+a|a\s+la\s+faculte\s+de|"
    r"ont\s+la\s+faculte\s+de|est\s+loisible\s+de|"
    r"may|can|(?:is|are)\s+allowed\s+to|(?:is|are)\s+permitted\s+to|"
    r"has\s+the\s+option\s+to|have\s+the\s+option\s+to|"
    r"facultati(?:f|ve|fs|ves))\b"
)

_SOFT_OPTIONAL_PATTERNS = re.compile(
    r"\b(?:should|optional|preferred|recommended|devrait|devraient|"
    r"il\s+est\s+recommande|souhaite|souhaitee)\b"
)

_POSITIVE_OBLIGATION_PATTERNS = re.compile(
    r"\b(?:must|shall|required\s+to|is\s+required\s+to|are\s+required\s+to|"
    r"(?:has|have)\s+to|undertakes?\s+to|obligat(?:ory|ion)|"
    r"doit|doivent|devra|devront|est\s+tenu(?:e)?\s+de|"
    r"sont\s+tenus?\s+de|seront?\s+tenus?\s+de|"
    r"s[' ]engage(?:nt)?\s+(?:a|de)|(?:a|ont)\s+l[' ]obligation\s+de|"
    r"sous\s+l[' ]obligation\s+de|obligatoire|obligatoires|"
    r"garantit|garantissent|exige(?:e|s|es)?|requis(?:e|es)?|"
    r"(?:sera|seront)\s+(?:fourni|fournis|fournie|fournies|presente|"
    r"presentes|presentee|presentees|soumis|soumise|soumises|remis|"
    r"remise|remises|livre|livres|livree|livrees))\b"
)

_IMPERATIVE_VERB = re.compile(
    r"^(?:provide|submit|confirm|describe|attach|include|furnish|deliver|"
    r"certify|demonstrate|ensure|state|specify|supply|install|show|"
    r"identify|indicate|list|explain|fournir|fournissez|presenter|presentez|"
    r"soumettre|soumettez|joindre|joignez|remettre|remettez|livrer|livrez|"
    r"garantir|certifier|attester|justifier|indiquer|decrire|preciser|"
    r"assurer|installer|fournira|presentera|soumettra|remettra|livrera|"
    r"doit\s+etre)\b"
)

_EVALUATION_RULE_PATTERNS = re.compile(
    r"\b(?:seront?\s+evaluee?s?|sont\s+evaluee?s?|evaluee?s?\s+selon|"
    r"offres\s+seront\s+evaluees|bids?\s+will\s+be\s+evaluated|"
    r"evaluated\s+(?:according|based|on)|evaluation\s+criteria|"
    r"criteria\s+for\s+(?:evaluation|award)|award\s+criteria|"
    r"attribution\s+(?:sera\s+)?(?:au|selon)|prix\s+le\s+plus\s+bas|"
    r"lowest\s+(?:price|evaluated)|least\s+cost|most\s+economically|"
    r"mieux[- ]disant|bareme|notation\s+des\s+offres|scoring)\b"
)

_CONDITIONAL_ORIGINAL = re.compile(
    r"("
    r"le\s+cas\s+[ée]ch[ée]ant|"
    r"s['’]il\s+y\s+a\s+lieu|"
    r"selon\s+le\s+cas|"
    r"sous\s+r[ée]serve\s+de\s+[^.;]+|"
    r"where\s+applicable|if\s+applicable|as\s+applicable|when\s+applicable|"
    r"(?<!not\s)subject\s+to\s+[^.;]+|unless\s+[^.;]+|"
    r"si\s+applicable|en\s+cas\s+de\s+[^,.;]+"
    r")",
    re.IGNORECASE,
)

_LIST_LEAD = re.compile(r"^(?:[•\-–—*]\s*|[A-Z]?\d+[.)]\s+|\([a-z0-9]+\)\s+)")


def _extract_actor(folded: str) -> tuple[Actor, bool]:
    candidates: list[tuple[int, int, Actor]] = []
    for priority, (actor, pattern) in enumerate(_ACTOR_PATTERNS):
        for match in pattern.finditer(folded):
            candidates.append((match.start(), priority, actor))
            break
    if not candidates:
        return ACTOR_UNKNOWN, False
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2], True


def _extract_lifecycle(folded: str, heading_folded: str) -> str:
    for stage, pattern in _LIFECYCLE_PATTERNS:
        if pattern.search(folded):
            return stage
    if any(
        term in heading_folded
        for term in (
            "conditions du marche",
            "conditions generales",
            "contract conditions",
            "general conditions",
            "terms and conditions",
            "clauses contractuelles",
        )
    ):
        return LIFECYCLE_POST_AWARD
    return LIFECYCLE_UNKNOWN


def extract_condition(text: str) -> str | None:
    match = _CONDITIONAL_ORIGINAL.search(text)
    if not match:
        return None
    return f"Conditional requirement: {match.group(1).strip()}"


def is_imperative_instruction(text: str) -> bool:
    stripped = text.strip()
    without_marker = _LIST_LEAD.sub("", stripped)
    without_code = re.sub(r"^[A-Z]\d+[.)]?\s+", "", without_marker)
    folded = fold_text(without_code)
    if not _IMPERATIVE_VERB.match(folded):
        return False
    return bool(_LIST_LEAD.match(stripped) or re.match(r"^[A-Z]\d+[.)]?\s+", stripped))


def analyze_clause(text: str, section_heading: str | None = None) -> ClauseAnalysis:
    folded = fold_text(text)
    heading_folded = fold_text(section_heading or "")
    actor, actor_explicit = _extract_actor(folded)
    lifecycle = _extract_lifecycle(folded, heading_folded)

    authority_discretion = bool(_DISCRETION_PATTERNS.search(folded))
    if actor == ACTOR_UNKNOWN and _IMPLICIT_COMMITTEE.search(folded):
        actor = ACTOR_COMMITTEE
    elif actor == ACTOR_UNKNOWN and _IMPLICIT_AUTHORITY.search(folded):
        actor = ACTOR_AUTHORITY
    if authority_discretion and actor == ACTOR_UNKNOWN:
        actor = ACTOR_AUTHORITY
    if not actor_explicit and actor in {ACTOR_AUTHORITY, ACTOR_COMMITTEE}:
        actor_explicit = bool(
            _IMPLICIT_COMMITTEE.search(folded)
            or _IMPLICIT_AUTHORITY.search(folded)
            or _DISCRETION_PATTERNS.search(folded)
        )

    prohibition = bool(_PROHIBITION_PATTERNS.search(folded))
    non_obligation = bool(_NON_OBLIGATION_PATTERNS.search(folded))
    condition_text = extract_condition(text)
    conditional = condition_text is not None
    evaluation_rule = bool(_EVALUATION_RULE_PATTERNS.search(folded)) or (
        "evaluation" in heading_folded
        and bool(re.search(r"\b\d+\s*(?:points?|pts|%)\b", folded))
        and not folded.startswith("total")
    )
    permission = bool(_PERMISSION_PATTERNS.search(folded)) and not prohibition and not non_obligation
    soft_optional = bool(_SOFT_OPTIONAL_PATTERNS.search(folded))
    positive_obligation = bool(_POSITIVE_OBLIGATION_PATTERNS.search(folded))
    imperative = is_imperative_instruction(text)

    if actor == ACTOR_AUTHORITY and (
        authority_discretion
        or (permission and not positive_obligation)
        or (positive_obligation and actor_explicit)
    ):
        clause_type = (
            CLAUSE_AUTHORITY_DISCRETION
            if authority_discretion or permission
            else CLAUSE_OBLIGATION
        )
    elif evaluation_rule:
        clause_type = CLAUSE_EVALUATION
    elif non_obligation:
        clause_type = CLAUSE_NON_OBLIGATION
    elif prohibition:
        clause_type = CLAUSE_PROHIBITION
    elif permission:
        clause_type = CLAUSE_PERMISSION
    elif imperative:
        clause_type = CLAUSE_IMPERATIVE
    elif conditional:
        clause_type = CLAUSE_CONDITIONAL
    elif positive_obligation:
        clause_type = CLAUSE_OBLIGATION
    elif soft_optional:
        clause_type = CLAUSE_NON_OBLIGATION
    else:
        clause_type = CLAUSE_INFORMATIONAL

    warnings: list[str] = []
    if actor == ACTOR_UNKNOWN and clause_type in {
        CLAUSE_OBLIGATION,
        CLAUSE_PROHIBITION,
        CLAUSE_CONDITIONAL,
        CLAUSE_PERMISSION,
        CLAUSE_IMPERATIVE,
    }:
        warnings.append("Responsible actor could not be identified; review manually.")
    if lifecycle == LIFECYCLE_UNKNOWN and clause_type in {
        CLAUSE_OBLIGATION,
        CLAUSE_PROHIBITION,
        CLAUSE_CONDITIONAL,
        CLAUSE_IMPERATIVE,
    }:
        warnings.append("Procurement lifecycle stage could not be identified.")

    return ClauseAnalysis(
        actor=actor,
        actor_explicit=actor_explicit,
        lifecycle_stage=lifecycle,
        clause_type=clause_type,
        permission=permission,
        prohibition=prohibition,
        conditional=conditional,
        condition_text=condition_text,
        positive_obligation=positive_obligation,
        non_obligation=non_obligation,
        authority_discretion=authority_discretion,
        evaluation_rule=evaluation_rule,
        imperative=imperative,
        soft_optional=soft_optional,
        ambiguity_warnings=tuple(warnings),
    )
