from scripts.demo_scenario import EXPECTED_RULES, rules_to_expect


def test_default_expects_every_family_including_the_heartbeat_gap() -> None:
    assert rules_to_expect(False) == EXPECTED_RULES
    assert "SYS-001" in EXPECTED_RULES


def test_container_demo_skips_only_the_heartbeat_gap_family() -> None:
    skipped = rules_to_expect(True)
    assert "SYS-001" not in skipped
    assert set(EXPECTED_RULES) - set(skipped) == {"SYS-001"}
