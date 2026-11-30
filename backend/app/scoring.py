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
    """Rank an observed result for a person's context; this is not probability."""
    prefs = profile.get("preferences", {})
    text = " ".join([observation.get("title", ""), observation.get("snippet", ""), observation.get("domain", "")]).casefold()
    terms = _tokens(text)
    anchor = (watch.get("anchor") or "").strip().casefold()
    anchor_terms = _tokens(anchor)
    topic_terms = _tokens(watch.get("topic", ""))
    interest_terms = set()
    for item in prefs.get("interests", []):
        interest_terms |= _tokens(item)
    entity_terms = set()
    for item in prefs.get("entities", []):
        entity_terms |= _tokens(item)

    exact_entity = bool(anchor and anchor in text)
    anchor_coverage = len(anchor_terms & terms) / max(len(anchor_terms), 1)
    topic_coverage = len(topic_terms & terms) / max(len(topic_terms), 1)
    interest_coverage = len(interest_terms & terms) / max(len(interest_terms), 1) if interest_terms else 0.0
    explicit_entity_coverage = len(entity_terms & terms) / max(len(entity_terms), 1) if entity_terms else 0.0
    entity_fit = 1.0 if exact_entity else max(.65 if anchor_coverage >= .5 else 0, anchor_coverage)
    objective_terms = {
        "business": _tokens("competitor company market launch pricing product hiring expansion"),
        "trend": _tokens("trend growth emerging demand momentum audience"),
        "news": _tokens("news policy update announcement event"),
        "product": _tokens("price availability stock product review offer"),
    }.get(profile.get("objective", "business"), set())
    objective_coverage = len(objective_terms & terms) / max(len(objective_terms), 1)
    # A watch owner is not automatically a match: the observed result must connect to their entity/context.
    rel = min(1.0, .42 * entity_fit + .26 * topic_coverage + .20 * max(interest_coverage, explicit_entity_coverage) + .12 * objective_coverage)
    user_fit = min(1.0, .48 * entity_fit + .32 * topic_coverage + .20 * max(interest_coverage, explicit_entity_coverage))
    if not anchor_terms and not topic_terms and not interest_terms and not entity_terms:
        rel = user_fit = 0.0

    now = datetime.now(timezone.utc)
    published = observation.get("published_at")
    fresh = .5
    if published:
        try:
            dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            age = max(0.0, (now - dt).total_seconds() / 3600)
            fresh = math.exp(-math.log(2) * age / 48)
        except (ValueError, TypeError):
            fresh = .35
    features = {
        "rel": rel,
        "change": min(1.0, max(.35, observation.get("change_magnitude", .7 if observation.get("event_kind") == "changed" else .45))),
        "vel": None, "reach": None, "spread": min(1.0, max(0, source_count) / 2), "fresh": fresh,
        "source_quality": 1.0 if observation.get("source_type") in ("official", "retailer") else .7,
        "user_fit": user_fit,
    }
    # Evidence score describes support for the recorded observation, not truth of every page claim.
    directness = 1.0
    independence = min(1.0, max(0, source_count) / 2)
    temporal = 1.0 if observation.get("event_kind") in ("changed", "condition_triggered") else .5
    claim_support = 1.0 if observation.get("title") and observation.get("source_url") else 0.0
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
    why = []
    if exact_entity or anchor_coverage >= .5: why.append("matches the watched entity")
    if topic_coverage: why.append("matches the watch topic")
    if interest_coverage or explicit_entity_coverage: why.append("overlaps your saved interests")
    if fresh >= .5: why.append("recent or undated source")
    if not why: why.append("limited context match")
    return {
        "priority": round(score, 1), "evidence_score": round(evidence_score, 1),
        "evidence_label": "heuristic", "coverage": round(coverage, 2),
        "tier": tier, "version": "priority_v0.2",
        "features": {k: round(v, 3) if isinstance(v, (int, float)) else None for k, v in features.items()},
        "weights": weights,
        "context_match": {"entity": round(entity_fit, 3), "topic": round(topic_coverage, 3),
                          "interests": round(max(interest_coverage, explicit_entity_coverage), 3),
                          "objective": round(objective_coverage, 3)},
        "why_ranked": why,
        "missing": {k: "baseline_building" for k, v in features.items() if v is None},
    }
