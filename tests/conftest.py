import copy
import datetime as dt
from pathlib import Path

import pytest

from agentreview import manifest as mf
from agentreview import policy as pol

ROOT = Path(__file__).resolve().parent.parent
AS_OF = dt.date(2026, 12, 8)


# The 20 agents in the published inventory. Demo pull requests add more; tests about the published
# inventory's numbers use this population so they hold on those branches too.
BASELINE = {f"AG-{i:02d}" for i in range(1, 21)}


@pytest.fixture
def policy():
    return pol.load()


@pytest.fixture
def agents():
    return {m.id: m for m in mf.load_dir(ROOT / "agents")}


@pytest.fixture
def variant(agents):
    """A copy of an agent with some fields changed: variant('AG-01', lambda raw: ...)."""
    def make(agent_id, change):
        raw = copy.deepcopy(agents[agent_id].raw)
        change(raw)
        problems = mf.validate(raw)
        assert not problems, problems
        return mf.Manifest(path=f"{agent_id}-variant", raw=raw, sha="variant")
    return make
