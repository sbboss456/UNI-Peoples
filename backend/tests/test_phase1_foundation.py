"""Phase 1 tests: foundation, SQLite persistence, catalog CRUD, config saving, and privacy guardrails."""

from __future__ import annotations

from app.db.database import db_session, next_lead_code
from app.privacy.sanitizer import canonicalize_url, contains_private_pii, normalize_person_name, sanitize_text


def test_health_and_seeded_catalog(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    unis = client.get("/api/universities").json()
    assert len(unis) >= 5
    names = [u["name"] for u in unis]
    assert "Technical University of Munich (TUM)" in names
    assert "RWTH Aachen University" in names

    progs = client.get("/api/programs").json()
    assert len(progs) >= 4
    p_names = [p["name"] for p in progs]
    assert "M.Sc. Computer Science" in p_names
    assert "M.Sc. Media Informatics" in p_names


def test_add_edit_delete_university_and_program(client):
    created = client.post(
        "/api/universities",
        json={
            "name": "Karlsruhe Institute of Technology (KIT)",
            "country": "Germany",
            "aliases": ["KIT", "Karlsruhe Institute of Technology"],
            "official_domain": "https://kit.edu/",
            "ambassador_urls": [],
            "subreddits": ["r/kitkarlsruhe"],
        },
    )
    assert created.status_code == 201
    uni = created.json()
    assert uni["official_domain"] == "kit.edu"
    assert "kitkarlsruhe" in uni["subreddits"]

    updated = client.patch(
        f"/api/universities/{uni['id']}",
        json={"aliases": ["KIT", "KIT Karlsruhe"]},
    )
    assert updated.status_code == 200
    assert "KIT Karlsruhe" in updated.json()["aliases"]

    deleted = client.delete(f"/api/universities/{uni['id']}")
    assert deleted.status_code == 204


def test_save_and_reload_research_config(client):
    unis = client.get("/api/universities").json()[:2]
    progs = client.get("/api/programs").json()[:2]
    res = client.post(
        "/api/configs",
        json={
            "name": "Germany CS Master Sprint",
            "target_country": "Germany",
            "university_ids": [u["id"] for u in unis],
            "program_ids": [p["id"] for p in progs],
            "degree_level": "Master's",
            "undergrad_field": "Computer Engineering",
            "home_country": "India",
            "research_interests": "Computer Vision, Distributed Systems",
            "application_year": "2026",
            "max_results_per_university": 15,
            "min_match_score": 6,
        },
    )
    assert res.status_code == 201
    cfg = res.json()
    assert cfg["name"] == "Germany CS Master Sprint"
    assert len(cfg["university_ids"]) == 2

    fetched = client.get(f"/api/configs/{cfg['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["min_match_score"] == 6


def test_privacy_sanitizer_and_stable_lead_codes(isolated_env):
    raw = "Reach me at alice.student@tum.de or +49 176 12345678 at Arcisstraße 21, 80333 München (2024-2026)"
    assert contains_private_pii(raw) is True
    cleaned = sanitize_text(raw)
    assert "alice.student@tum.de" not in cleaned
    assert "12345678" not in cleaned
    assert "Arcisstraße 21" not in cleaned
    assert "2024-2026" in cleaned  # academic year range preserved!
    assert contains_private_pii(cleaned) is False

    assert (
        canonicalize_url("https://de.linkedin.com/in/max-mustermann/?trk=public_profile&utm_source=google")
        == "https://linkedin.com/in/max-mustermann"
    )
    assert normalize_person_name("Dr. Max Mustermann, M.Sc.") == "max mustermann"

    _, db_file = isolated_env
    with db_session(db_file) as conn:
        c1 = next_lead_code(conn)
        c2 = next_lead_code(conn)
    assert c1 == "LD-0001"
    assert c2 == "LD-0002"
