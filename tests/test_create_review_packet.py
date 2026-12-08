from pathlib import Path

from scripts import create_review_packet


def test_review_packet_uses_active_intent_design_paths(tmp_path: Path, monkeypatch):
    output = tmp_path / "REVIEW_PACKET.md"
    monkeypatch.setattr(create_review_packet, "OUTPUT", output)

    create_review_packet.main()

    content = output.read_text()
    for field in (
        "design.paired_end",
        "design.params.reference",
        "design.params.chemistry",
        "design.params.expected_cells",
        "design.params.biological_replicates",
        "design.params.assay",
        "design.params.intervals",
    ):
        assert f"`{field}`" in content
    for obsolete_field in (
        "design.read_layout",
        "design.reference",
        "design.chemistry",
        "design.expected_cells",
        "design.replicates",
        "design.assay",
        "design.intervals",
    ):
        assert f"`{obsolete_field}`" not in content
