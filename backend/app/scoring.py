import math
import re
from datetime import datetime, timezone


WEIGHTS = {
    "business": {"rel": .22, "change": .18, "vel": .08, "reach": 0, "spread": .10, "fresh": .08, "source_quality": .12, "user_fit": .22},
    "trend": {"rel": .15, "change": .12, "vel": .24, "reach": .12, "spread": .13, "fresh": .10, "source_quality": .06, "user_fit": .08},
    "news": {"rel": .25, "change": .08, "vel": .12, "reach": .07, "spread": .12, "fresh": .15, "source_quality": .10, "user_fit": .11},
    "product": {"rel": .18, "change": .32, "vel": 0, "reach": 0, "spread": 0, "fresh": .10, "source_quality": .15, "user_fit": .25},
}


def _tokens(text):
    return {w.lower() for w in re.findall(r"[\w]+", text or "") if len(w) > 2}


def rank_story(profile, watch, observation, prior_count=0, source_count=1):
    prefs = profile.get("preferences", {})
    text = " ".join([observation.get("title", ""), observation.get("snippet", "")])
    terms = _tokens(text)
    anchor_terms = _tokens(watch.get("anchor", ""))
    topic_terms = _tokens(watch.get("topic", ""))
    interest_terms = set()
    for item in prefs.get("interests", []):
        interest_terms |= _tokens(item)
    entities = {str(entity).strip().casefold() for entity in prefs.get("entities", [])}
    anchor = str(watch.get("anchor", "")).strip()
    identity_match = bool(anchor) and (profile.get("id") == watch.get("profile_id") or anchor.casefold() in entities)
    overlap = len(terms & (interest_terms | topic_terms | anchor_terms))
    rel = 1.0 if identity_match else min(.8, .25 + .15 * overlap)
    if not prefs.get("interests") and not entities:
        rel = .15
    user_fit = 1.0 if identity_match or overlap >= 2 else min(1.0, overlap * .3)
    if not prefs.get("interests") and not entities:
        user_fit = 0.0
    now = datetime.now(timezone.utc)
    published = observation.get("published_at")
    fresh = .5
    if published:
        try:
            dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
            age = max(0.0, (now - dt).total_seconds() / 3600)
            fresh = math.exp(-math.log(2) * age / 48)
        except ValueError:
            fresh = .35
    features = {
        "rel": rel, "change": min(1.0, max(.35, observation.get("change_magnitude", .7 if observation.get("event_kind") == "changed" else .45))),
        "vel": None, "reach": None, "spread": min(1.0, source_count / 2), "fresh": fresh,
        "source_quality": 1.0 if observation.get("source_type") in ("official", "retailer") else .7,
        "user_fit": user_fit,
    }
    # Scores support for the recorded observation itself (e.g. a SERP row), not every claim on its destination page.
    directness = 1.0
    independence = .5  # one observed origin group; repeated/syndicated URLs are deduplicated upstream
    temporal = 1.0 if observation.get("event_kind") in ("changed", "condition_triggered") else .5 if observation.get("published_at") else .5
    claim_support = 1.0
    evidence_score = 100 * (.40 * directness + .25 * independence + .20 * temporal + .15 * claim_support)
    objective = profile.get("objective", "business")
    weights = WEIGHTS.get(objective, WEIGHTS["business"])
    applicable = sum(w for w in weights.values() if w > 0)
    available = sum(w for key, w in weights.items() if w > 0 and features.get(key) is not None)
    score = 100 * sum(weights[k] * features[k] for k in weights if weights[k] > 0 and features[k] is not None) / max(available, 1e-9)
    coverage = available / max(applicable, 1e-9)
    if rel < .25:
        tier = "quiet"
    elif evidence_score < 55 and observation.get("event_kind") != "condition_triggered":
        tier = "radar"
    elif coverage < .5:
        tier = "radar"
    elif score >= 75:
        tier = "high"
    elif score >= 55:
        tier = "worth_noting"
    else:
        tier = "radar"
    return {
        "priority": round(score, 1), "evidence_score": round(evidence_score, 1),
        "evidence_label": "heuristic", "coverage": round(coverage, 2),
        "tier": tier, "version": "priority_v0.1",
        "features": features, "weights": weights,
        "why_ranked": ["Matches this watch" if rel >= .25 else "No strong profile match", "Recent observation" if fresh >= .5 else "Older or undated source"],
        "missing": {k: "baseline_building" for k, v in features.items() if v is None},
    }
