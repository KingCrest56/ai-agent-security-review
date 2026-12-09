"""Each check, on the smallest change that should trigger it."""

import pytest

from agentreview import checks, manifest as mf
from conftest import AS_OF


def ids(m, policy, severity=None):
    return {f.id for f in checks.run(m, policy, AS_OF) if severity in (None, f.severity)}


def test_a_clean_agent_has_no_findings(agents, policy):
    assert ids(agents["AG-01"], policy) == set()


@pytest.mark.parametrize("change, check, severity", [
    (lambda r: r["identity"].update(scopes=["crm:*"]), "IAM-01", "block"),
    (lambda r: r["identity"].update(scopes=["tenant.admin"]), "IAM-01", "block"),
    (lambda r: r["identity"].update(credential="static_secret", secret_rotation_days=30), "IAM-02", "condition"),
    (lambda r: r["identity"].update(credential="static_secret", secret_rotation_days=180), "IAM-02", "block"),
    (lambda r: r["identity"].pop("expires"), "IAM-03", "condition"),
    (lambda r: r["identity"].update(expires="2026-01-31"), "IAM-03", "block"),
    (lambda r: r["identity"].update(last_access_review="2026-06-01"), "IAM-04", "condition"),
    (lambda r: r["owner"].update(sponsor_active=False), "OWN-01", "block"),
    (lambda r: r["controls"].update(kill_switch=False), "OWN-02", "condition"),
    (lambda r: r.update(customer_facing=True, discloses_ai=False), "HUM-02", "condition"),
    (lambda r: r.update(code_execution={"enabled": True, "sandboxed": True, "network_egress": True}), "EXEC-01",
     "condition"),
    (lambda r: r.update(mcp_servers=[{"name": "x", "publisher": "internal", "verified": True,
                                      "version_pinned": False}]), "SUP-01", "condition"),
    (lambda r: r.update(untrusted_inputs=["web"], memory={"persistent": True, "writes_from_untrusted": True,
                                                         "validated": False}), "MEM-01", "condition"),
    (lambda r: r["logging"].update(retention_days=30), "LOG-02", "condition"),
])
def test_each_check_fires_on_its_trigger(variant, policy, change, check, severity):
    assert check in ids(variant("AG-01", change), policy, severity)


def test_external_send_without_approval_is_a_condition_and_payment_is_a_block(variant, policy):
    def send(r):
        r["autonomy"] = "act_with_approval"
        r["tools"].append({"name": "send", "action": "external_send", "allowlist": ["x"]})
    found = {f.id: f.severity for f in checks.run(variant("AG-01", send), policy, AS_OF)}
    assert found["TOOL-01"] == "condition"

    def pay(r):
        r["autonomy"] = "act_with_approval"
        r["tools"].append({"name": "pay", "action": "payment"})
    found = {f.id: f.severity for f in checks.run(variant("AG-01", pay), policy, AS_OF)}
    assert found["TOOL-01"] == "block"


def test_goal_hijack_needs_both_untrusted_input_and_an_unapproved_high_impact_tool(variant, policy):
    def both(r):
        r["autonomy"] = "act_with_approval"
        r["untrusted_inputs"] = ["web"]
        r["tools"].append({"name": "delete", "action": "delete", "writes_to": "internal"})
    assert "TOOL-02" in ids(variant("AG-01", both), policy, "block")
    assert "TOOL-02" not in ids(variant("AG-01", lambda r: r.update(untrusted_inputs=["web"])), policy)


@pytest.mark.parametrize("change, check, severity", [
    (lambda r: (r.update(autonomy="act_with_approval"),
                r["tools"].append({"name": "set_bank", "action": "write", "writes_to": "restricted"})), "TOOL-03", "block"),
    (lambda r: r["model"].update(version_pinned=False), "MOD-01", "condition"),
    (lambda r: r["model"].update(last_evaluated="2025-06-01"), "MOD-01", "condition"),
    (lambda r: r["owner"].update(business="Team Lead, Payments"), "OWN-01", "block"),
])
def test_new_checks_from_the_independent_review(variant, policy, change, check, severity):
    assert check in ids(variant("AG-01", change), policy, severity)


def test_untrusted_content_includes_third_party_mcp_replies_and_other_agents(variant, policy):
    def mcp_and_send(r):
        r["autonomy"] = "act_with_approval"
        r["mcp_servers"] = [{"name": "feed", "publisher": "third_party", "verified": True, "version_pinned": True}]
        r["tools"].append({"name": "send", "action": "external_send", "allowlist": ["x"]})
    m = variant("AG-01", mcp_and_send)
    assert m.raw["untrusted_inputs"] == ["none"]
    assert "TOOL-02" in ids(m, policy, "block")
    calls = variant("AG-01", lambda r: r.update(agents_called=[{"agent": "AG-99", "name": "x", "authenticated": True}]))
    assert "other_agents" in calls.untrusted_inputs


@pytest.mark.parametrize("field", ["affects_individuals", "customer_facing", "untrusted_inputs", "model"])
def test_leaving_out_a_risk_fact_is_an_error_not_a_pass(agents, field):
    raw = dict(agents["AG-01"].raw)
    raw.pop(field)
    assert mf.validate(raw)


def test_a_change_tool_must_say_what_it_changes(agents):
    raw = dict(agents["AG-01"].raw)
    raw["autonomy"] = "act_with_approval"
    raw["tools"] = [{"name": "x", "action": "write"}]
    assert any("writes_to" in p for p in mf.validate(raw))


def test_routine_attestations_do_not_change_the_design_version(agents):
    import copy
    raw = copy.deepcopy(agents["AG-01"].raw)
    raw["identity"]["last_access_review"] = "2027-01-15"
    raw["model"]["last_evaluated"] = "2027-01-15"
    assert mf.design_sha(raw) == agents["AG-01"].sha
    raw["identity"]["scopes"] = ["policies.read", "policies.write"]
    assert mf.design_sha(raw) != agents["AG-01"].sha


def test_missing_controls_count_as_absent(variant, policy):
    """Fail closed: leaving a control out of the manifest is not the same as having it."""
    def strip(r):
        r.pop("controls")
        r.pop("logging")
    found = ids(variant("AG-01", strip), policy)
    assert {"OWN-02", "LOG-01"} <= found


def test_every_finding_cites_manifest_fields(agents, policy):
    for m in agents.values():
        for f in checks.run(m, policy, AS_OF):
            assert f.evidence and all(" = " in e for e in f.evidence), (m.id, f.id)


def test_a_misspelt_field_is_an_error_not_a_silent_pass(agents):
    raw = dict(agents["AG-01"].raw)
    raw["controls"] = {"kill_swich": True, "rate_limits": True, "input_isolation": True}
    assert any("controls.kill_swich" in p for p in mf.validate(raw))


def test_a_manifest_that_contradicts_itself_is_refused(agents):
    raw = dict(agents["AG-01"].raw)
    raw["tools"] = [{"name": "pay", "action": "payment"}]
    assert any("contradicts itself" in p for p in mf.validate(raw))


def test_all_ten_owasp_agentic_risks_are_covered():
    assert {o for c in checks.CHECKS for o in c.owasp} == {f"ASI{n:02d}" for n in range(1, 11)}


def test_an_agent_reaches_what_the_agents_it_calls_can_do(tmp_path, policy):
    """A caller that reads email and instructs a payment agent can pay, even with no payment tool of its own."""
    import shutil
    import yaml
    from conftest import ROOT
    folder = tmp_path / "agents"
    shutil.copytree(ROOT / "agents", folder)
    caller = folder / "AG-15-marketing-content.yaml"  # reads the web
    raw = yaml.safe_load(caller.read_text())
    raw["agents_called"] = [{"agent": "AG-04", "name": "payment-release", "authenticated": True}]
    caller.write_text(yaml.safe_dump(raw, sort_keys=False))
    m = {x.id: x for x in mf.load_dir(folder)}["AG-15"]
    hits = [f for f in checks.run(m, policy, AS_OF) if f.id == "TOOL-02"]
    assert hits and hits[0].severity == "block" and "AG-04.release_payment" in hits[0].detail


def test_calling_an_agent_outside_the_inventory_is_a_block(agents, policy):
    m = agents["AG-13"]
    assert m.callees == {"AG-31": None, "AG-32": None}
    details = [f.detail for f in checks.run(m, policy, AS_OF) if f.id == "A2A-01"]
    assert any("not in the reviewed inventory" in d for d in details)


def test_a_missing_retention_period_is_named_plainly(variant, policy):
    m = variant("AG-01", lambda r: r["logging"].pop("retention_days"))
    detail = next(f.detail for f in checks.run(m, policy, AS_OF) if f.id == "LOG-02")
    assert "not stated" in detail and "None" not in detail
