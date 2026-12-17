from __future__ import annotations

from uuid import uuid4

from app.intelligence.classification.requirements import detect_requirements
from app.intelligence.extraction.document import ExtractionBlock


def test_authority_permission_versus_bidder_obligation() -> None:
    blocks = [
        ExtractionBlock(
            kind="heading",
            text="ARTICLE 4 : ALLOTISSEMENT",
            page_number=3,
            section_heading="ARTICLE 4 : ALLOTISSEMENT",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Il peut être attribué à un seul soumissionnaire un ou plusieurs lots jusqu’à la totalité du marché.",
            page_number=3,
            section_heading="ARTICLE 4 : ALLOTISSEMENT",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Les soumissionnaires peuvent participer à un ou à plusieurs lots.",
            page_number=12,
            section_heading="ARTICLE 4 : ALLOTISSEMENT",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Les soumissionnaires doivent présenter leurs offres par lot séparé et individualisé.",
            page_number=3,
            section_heading="ARTICLE 4 : ALLOTISSEMENT",
        ),
    ]
    reqs = detect_requirements(uuid4(), blocks)

    # Authority allocation permission must NOT become a bidder requirement
    assert not any("Il peut être attribué" in r.evidence_excerpt for r in reqs)

    # Bidder participation permission is ELIGIBILITY + optional
    perm = next(r for r in reqs if "peuvent participer" in r.evidence_excerpt)
    assert perm.category == "ELIGIBILITY"
    assert perm.obligation_type == "optional"
    assert perm.mandatory is False

    # Explicit bidder obligation is mandatory
    mand = next(r for r in reqs if "doivent présenter" in r.evidence_excerpt)
    assert mand.obligation_type == "mandatory"
    assert mand.mandatory is True


def test_warranty_financial_guarantee_and_contractual_distinction() -> None:
    blocks = [
        ExtractionBlock(
            kind="paragraph",
            text="Ces garanties doivent être conformes aux modèles d'engagement des cautions personnelles.",
            page_number=6,
            section_heading="ARTICLE 8: LES GARANTIES",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Le fournisseur garantit le matériel à livrer contre tout vice de fabrication ou défaut de matière.",
            page_number=9,
            section_heading="ARTICLE 16: GARANTIE",
        ),
    ]
    reqs = detect_requirements(uuid4(), blocks)
    assert len(reqs) == 2

    fin_guarantee = next(r for r in reqs if "cautions personnelles" in r.evidence_excerpt)
    assert fin_guarantee.category == "FINANCIAL"
    assert fin_guarantee.mandatory is True

    warranty = next(r for r in reqs if "vice de fabrication" in r.evidence_excerpt)
    assert warranty.category == "LEGAL"
    assert warranty.obligation_type == "contractual"
    assert warranty.mandatory is True


def test_boilerplate_labels_filtered_while_preserving_genuine_lot_requirements() -> None:
    blocks = [
        ExtractionBlock(
            kind="paragraph",
            text="Eléments à fournir - Un câble d’alimentation ;",
            page_number=15,
            section_heading="SPECIFICATIONS",
        ),
        ExtractionBlock(
            kind="table",
            text="Eléments à fournir | - Un câble d’alimentation ; - Un câble USB",
            page_number=15,
            section_heading="SPECIFICATIONS",
        ),
        ExtractionBlock(
            kind="paragraph",
            text=(
                "Après avoir apprécié à mon point de vue et sous ma propre responsabilité, "
                "me soumets et m'engage à livrer les ordinateurs portables objet du lot N°01."
            ),
            page_number=29,
            section_heading="ANNEXE 05",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Lot 1 : Le soumissionnaire doit livrer 20 ordinateurs portables avec une garantie de 3 ans.",
            page_number=12,
            section_heading="SPECIFICATIONS LOT 1",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Lot 2 : Le soumissionnaire doit livrer 10 tablettes tactiles avec une garantie de 3 ans.",
            page_number=14,
            section_heading="SPECIFICATIONS LOT 2",
        ),
    ]
    reqs = detect_requirements(uuid4(), blocks)

    assert not any("Eléments à fournir" in r.evidence_excerpt for r in reqs)
    assert not any("Après avoir apprécié" in r.evidence_excerpt for r in reqs)

    # Genuine lot-specific requirements must both be preserved
    assert len(reqs) == 2
    assert any("Lot 1" in r.evidence_excerpt and r.page_number == 12 for r in reqs)
    assert any("Lot 2" in r.evidence_excerpt and r.page_number == 14 for r in reqs)


def test_french_negation_and_prohibition_distinction() -> None:
    blocks = [
        ExtractionBlock(
            kind="paragraph",
            text="Pendant cette période, il ne peut en aucun cas revenir sur les prix de son offre.",
            page_number=5,
            section_heading="ARTICLE 7 : DELAI DE VALIDITE DES OFFRES",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Le candidat n'est pas tenu de fournir une attestation préalable pour ce lot.",
            page_number=5,
            section_heading="ARTICLE 5",
        ),
        ExtractionBlock(
            kind="paragraph",
            text="Le soumissionnaire ne doit pas modifier les bordereaux de prix après le dépôt.",
            page_number=5,
            section_heading="ARTICLE 6 : PRIX",
        ),
    ]
    reqs = detect_requirements(uuid4(), blocks)
    assert len(reqs) == 3

    validity = next(r for r in reqs if "ne peut en aucun cas" in r.evidence_excerpt)
    assert validity.category == "SUBMISSION"
    assert validity.obligation_type == "mandatory"
    assert validity.mandatory is True

    negated = next(r for r in reqs if "n'est pas tenu de" in r.evidence_excerpt)
    assert negated.obligation_type == "optional"
    assert negated.mandatory is False

    prohib = next(r for r in reqs if "ne doit pas" in r.evidence_excerpt)
    assert prohib.obligation_type == "mandatory"
    assert prohib.mandatory is True
