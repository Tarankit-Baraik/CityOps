import numpy as np
import pandas as pd

from cityops import sim


def tickets():
    # three tickets arrive together; one slot per hour
    return pd.DataFrame({
        "agency": ["X", "X", "X"], "created_h": [0.0, 0.0, 0.0], "sla_hours": [1.5, 1.5, 5.0],
        "tier": ["P3", "P1", "P3"], "rank": [3, 1, 3], "weight": [1, 3, 1],
    })


def test_policies_order_the_queue():
    df, cap = tickets(), {"X": 1.0}
    assert list(sim.simulate(df, cap, "fifo")) == [1, 2, 3]
    assert list(sim.simulate(df, cap, "tiered")) == [2, 1, 3]
    assert list(sim.simulate(df, cap, "deadline")) == [1, 2, 3]  # equal deadlines: arrival order


def test_scores_weight_p1_breaches():
    df, cap = tickets(), {"X": 1.0}
    fifo = sim.score(df, sim.simulate(df, cap, "fifo"))
    tiered = sim.score(df, sim.simulate(df, cap, "tiered"))
    assert fifo["weighted_breaches_per_1000"] == 1000.0  # P1 waited 2h > 1.5h: weight 3 / 3 tickets
    assert tiered["weighted_breaches_per_1000"] == round(1000 / 3, 1)  # P3 breached instead: weight 1
    assert tiered["breach_rate_by_tier"]["P1"] == 0.0


def test_idle_capacity_is_not_banked_and_no_capacity_means_unprocessed():
    df = pd.DataFrame({"agency": ["X", "X", "Y"], "created_h": [0.0, 10.0, 0.0], "sla_hours": [1.0, 1.0, 1.0],
                       "tier": ["P3"] * 3, "rank": [3] * 3, "weight": [1] * 3})
    finish = sim.simulate(df, {"X": 0.5}, "fifo")
    assert finish[0] == 2 and finish[1] == 12  # credit reset while idle; second ticket waits 2h again
    assert np.isnan(finish[2])
    assert sim.score(df, finish)["unprocessed"] == 1
