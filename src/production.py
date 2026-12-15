"""Production model line-up, best first. The agent uses the first one that returns a valid forecast.

best() = guarded hedge:
  primary  simulator with each subnet's burn set to min(latest value, its lowest 1-day mean of the
           last 7 days)  -- a bet that owners keep cutting burn, as they have since the Nov 23 rule change
  hedge    simulator x per-group drift measured on the last 10 days (self-adjusting)
  guard    primary is dropped when, on 3-day outcomes over the last 6 days, it is more than 5% worse
           than the plain burn setting (it was, in the period before the rule change)
"""
import models as M

def drift_ensemble():
    return M.ensemble(M.make_drift(burn_k=20, h_days=3), M.make_drift(burn_k=1, h_days=3),
                      M.make_drift(burn_k=20, h_days=2), M.make_drift(burn_k=1, h_days=2))

def best():
    # While trusted: simulator with burn at its own 7-day low, shrunk 10% toward the roll baseline
    # (same mean edge as the pure model on 63 backtest rounds, clearly better worst case).
    # The guard compares it with the plain setting on resolved in-regime history and falls back
    # to the self-adjusting drift ensemble if the low-burn bet stops paying.
    low7 = M.make_sim(1, 1, "revert:7:1.0")
    return M.make_guarded(primary_setting=(1, "revert:7:1.0"), plain_setting=(1, "mean"), hedge=drift_ensemble(),
                          h_days=3, lookback_days=6, margin=0.05, kept=M.blend(low7, M.roll, 0.9))


def candidates(regime_changed=False):
    sims = [("sim", M.ensemble(M.make_sim(1, 20), M.make_sim(1, 1))), ("roll", M.roll), ("carry", M.carry)]
    if regime_changed:      # learned behaviour came from the old rule: do not apply it
        return sims
    return [("guarded_low7_drift", best()), ("drift", drift_ensemble()), ("low7", M.make_sim(1, 1, "revert:7:1.0"))] + sims
