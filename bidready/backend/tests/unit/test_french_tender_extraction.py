from __future__ import annotations

from io import BytesIO
import textwrap
from uuid import uuid4

import fitz
from sqlalchemy import select

from app.intelligence.analysis_pipeline import process_analysis_job
from app.intelligence.classification.requirements import detect_requirements
from app.intelligence.extraction.document import extract_document
from app.models.analysis import DocumentExtraction, ExtractionJob, TenderAnalysis
from app.models.documents import TenderDocument
from app.models.organization import Organization, OrganizationMember
from app.models.tender import Tender
from app.models.user import UserProfile


def _french_pdf(pages: list[str]) -> bytes:
    output = BytesIO()
    pdf = fitz.open()
    for page_text in pages:
        page = pdf.new_page()
        wrapped_lines: list[str] = []
        for line in page_text.split("\n"):
            if not line.strip():
                wrapped_lines.append("")
            else:
                wrapped_lines.extend(textwrap.wrap(line, width=75))
        page.insert_text((50, 60), "\n".join(wrapped_lines), fontsize=10)
    pdf.save(output)
    pdf.close()
    return output.getvalue()


class _FakeStorage:
    def __init__(self, files: dict[str, bytes]) -> None:
        self._files = files

    def download(self, key: str) -> bytes:
        return self._files[key]


def test_french_tender_extraction_categories_obligations_and_negation() -> None:
    pdf_bytes = _french_pdf(
        [
            (
                "PARTIE I - PIECES ADMINISTRATIVES ET PARTICIPATION\n\n"
                "Le soumissionnaire doit fournir une attestation fiscale valide et une attestation CNSS.\n\n"
                "Les soumissionnaires doivent justifier des garanties techniques et fournir au moins deux références de marchés similaires.\n\n"
                "Le soumissionnaire doit fournir l'autorisation du fabricant, le cas échéant.\n\n"
                "Les soumissionnaires peuvent soumettre une variante technique facultative.\n\n"
                "Pendant la période de validité, le soumissionnaire ne peut en aucun cas modifier son offre.\n\n"
                "Le soumissionnaire n'est pas tenu de fournir un échantillon préalable."
            ),
            (
                "PARTIE II - OFFRE FINANCIERE, SOUMISSION, EVALUATION ET CLAUSES CONTRACTUELLES\n\n"
                "Les prix offerts doivent être fermes et non révisables en dinars tunisiens (TTC).\n\n"
                "Les offres doivent être soumises en ligne sur TUNEPS avant la date limite.\n\n"
                "Le matériel livré doit être neuf et conforme aux spécifications techniques du processeur.\n\n"
                "CRITERES D'EVALUATION\n"
                "Note technique | 60 points | Conformité technique et qualité.\n\n"
                "CONDITIONS DU MARCHE\n"
                "• Pénalités de retard : Le fournisseur devra supporter une pénalité de 0,5% par jour de retard.\n\n"
                "• Réception définitive : La réception définitive sera prononcée après l'expiration du délai de garantie."
            ),
        ]
    )
    extracted = extract_document("ao_fr.pdf", pdf_bytes, ocr_enabled=False)
    reqs = detect_requirements(uuid4(), extracted.blocks)

    # Exact substring preservation
    assert all(r.evidence_excerpt in extracted.text for r in reqs)

    def find(sub: str):
        hits = [r for r in reqs if sub in r.evidence_excerpt]
        assert len(hits) == 1, f"Expected 1 hit for {sub!r}, got {len(hits)}"
        return hits[0]

    # Page 1 checks
    adm = find("attestation fiscale valide")
    assert adm.category == "ADMINISTRATIVE"
    assert adm.obligation_type == "mandatory"
    assert adm.mandatory is True
    assert adm.page_number == 1

    elig = find("références de marchés similaires")
    assert elig.category == "ELIGIBILITY"
    assert elig.obligation_type == "mandatory"
    assert elig.page_number == 1

    cond = find("autorisation du fabricant, le cas échéant")
    assert cond.category == "ELIGIBILITY"
    assert cond.obligation_type == "conditional"
    assert cond.condition_text is not None and "le cas échéant" in cond.condition_text.lower()
    assert cond.mandatory is False

    opt = find("variante technique facultative")
    assert opt.obligation_type == "optional"
    assert opt.mandatory is False

    # Negation: "ne peut en aucun cas" -> mandatory prohibition, NOT optional
    prohib = find("ne peut en aucun cas modifier son offre")
    assert prohib.obligation_type == "mandatory"
    assert prohib.mandatory is True

    # Negation: "n'est pas tenu de" -> optional (not mandatory)
    neg_obl = find("n'est pas tenu de fournir")
    assert neg_obl.obligation_type == "optional"
    assert neg_obl.mandatory is False

    # Page 2 checks across FINANCIAL, SUBMISSION, TECHNICAL, EVALUATION, LEGAL
    fin = find("fermes et non révisables")
    assert fin.category == "FINANCIAL"
    assert fin.obligation_type == "mandatory"
    assert fin.page_number == 2

    sub = find("soumises en ligne sur TUNEPS")
    assert sub.category == "SUBMISSION"
    assert sub.obligation_type == "mandatory"
    assert sub.page_number == 2

    tech = find("matériel livré doit être neuf")
    assert tech.category == "TECHNICAL"
    assert tech.obligation_type == "mandatory"
    assert tech.page_number == 2

    ev = find("Note technique | 60 points")
    assert ev.category == "EVALUATION"
    assert ev.obligation_type == "evaluation"
    assert ev.mandatory is False
    assert ev.page_number == 2

    pen = find("Pénalités de retard")
    assert pen.category == "LEGAL"
    assert pen.obligation_type == "contractual"
    assert pen.page_number == 2


def test_zero_result_extraction_records_explicit_warning(db_session_factory) -> None:
    pdf_bytes = _french_pdf(
        ["Ceci est une page de couverture informative sans aucune clause ni exigence particulière."]
    )
    storage_key = "org/tender/cover.pdf"
    with db_session_factory() as session:
        user_id = uuid4()
        org_id = uuid4()
        tender_id = uuid4()
        doc_id = uuid4()
        analysis_id = uuid4()
        job_id = uuid4()
        session.add(UserProfile(id=user_id, email="fr@example.test"))
        session.flush()
        session.add(Organization(id=org_id, name="FR Org", created_by_user_id=user_id))
        session.flush()
        session.add(OrganizationMember(organization_id=org_id, user_id=user_id, role="owner"))
        session.add(Tender(id=tender_id, organization_id=org_id, title="FR Tender"))
        session.flush()
        session.add(
            TenderDocument(
                id=doc_id,
                organization_id=org_id,
                tender_id=tender_id,
                filename="cover.pdf",
                storage_key=storage_key,
                media_type="application/pdf",
            )
        )
        session.add(
            TenderAnalysis(
                id=analysis_id,
                organization_id=org_id,
                tender_id=tender_id,
                status="PROCESSING",
                provider="rules",
            )
        )
        session.flush()
        session.add(
            ExtractionJob(
                id=job_id,
                organization_id=org_id,
                tender_id=tender_id,
                analysis_id=analysis_id,
                status="PROCESSING",
                attempts=1,
            )
        )
        session.commit()

    process_analysis_job(
        job_id,
        _FakeStorage({storage_key: pdf_bytes}),
        session_factory=db_session_factory,
    )

    with db_session_factory() as session:
        ext_row = session.scalar(
            select(DocumentExtraction).where(DocumentExtraction.analysis_id == analysis_id)
        )
        assert ext_row is not None
        assert any("No requirements were detected" in w for w in ext_row.warnings)
