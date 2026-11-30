import math
import re
from datetime import datetime, timezone
from statistics import median


FRESHNESS_HALF_LIFE_HOURS = 48

WEIGHTS = {
    "business": {"rel": .22, "change": .18, "vel": .08, "reach": 0, "spread": .10, "fresh": .08, "source_quality": .12, "user_fit": .22},
    "trend": {"rel": .15, "change": .12, "vel": .24, "reach": .12, "spread": .13, "fresh": .10, "source_quality": .06, "user_fit": .08},
    "news": {"rel": .25, "change": .08, "vel": .12, "reach": .07, "spread": .12, "fresh": .15, "source_quality": .10, "user_fit": .11},
    "product": {"rel": .18, "change": .32, "vel": 0, "reach": 0, "spread": 0, "fresh": .10, "source_quality": .15, "user_fit": .25},
}


def _tokens(text):
    return {w.lower() for w in re.findall(r"[\w]+", text or "") if len(w) > 2}


def freshness_score(timestamp, fallback=.5):
    if not timestamp:
        return fallback
    try:
        dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600)
        return math.exp(-math.log(2) * age / FRESHNESS_HALF_LIFE_HOURS)
    except (ValueError, TypeError):
        return .35


def _trend_velocity(observation):
    payload = observation.get("payload") or {}
    series = observation.get("trend_series") or payload.get("trend_series") or []
    values = []
    for point in series:
        try:
            value = float(point["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(value) and value >= 0:
            values.append(value)
    rates = [math.log((current + 1) / (previous + 1)) for previous, current in zip(values, values[1:])]
    if len(rates) < 4:
        return None
    baseline = rates[:-1]
    center = median(baseline)
    mad = median(abs(rate - center) for rate in baseline)
    z = (rates[-1] - center) / max(1.4826 * mad, .05)
    return 1 / (1 + math.exp(-max(-60, min(60, z))))


def rank_story(profile, watch, observation, prior_count=0, source_count=1):
    """Rank an observed result for a person's context; this is not probability."""
    prefs = profile.get("preferences", {})
    text = " ".join([observation.get("title", ""), observation.get("snippet", ""), observation.get("domain", "")]).casefold()
    terms = _tokens(text)
    anchor = (watch.get("anchor") or "").strip().casefold()
    anchor_terms = _tokens(anchor)
    topic = (watch.get("topic") or "").strip().casefold()
    topic_terms = _tokens(topic)
    interest_terms = set()
    for item in prefs.get("interests", []):
        interest_terms |= _tokens(item)
    entity_terms = set()
    for item in prefs.get("entities", []):
        entity_terms |= _tokens(item)
    independent_preference_terms = (interest_terms | entity_terms) - (anchor_terms | topic_terms)

    exact_entity = bool(anchor and anchor in text)
    anchor_coverage = len(anchor_terms & terms) / max(len(anchor_terms), 1)
    topic_coverage = len(topic_terms & terms) / max(len(topic_terms), 1)
    interest_coverage = len(interest_terms & terms) / max(len(interest_terms), 1) if interest_terms else 0.0
    explicit_entity_coverage = len(entity_terms & terms) / max(len(entity_terms), 1) if entity_terms else 0.0
    objective_terms = {
        "business": _tokens("competitor company market launch pricing product hiring expansion"),
        "trend": _tokens("trend growth emerging demand momentum audience"),
        "news": _tokens("news policy update announcement event"),
        "product": _tokens("price availability stock product review offer"),
    }.get(profile.get("objective", "business"), set())
    objective_coverage = len(objective_terms & terms) / max(len(objective_terms), 1)

    if observation.get("event_kind") == "condition_triggered":
        rel, relevance_rule = 1.0, "explicit_condition"
    elif exact_entity:
        rel, relevance_rule = 1.0, "exact_entity"
    elif topic and topic in text and objective_coverage > 0:
        rel, relevance_rule = .8, "exact_topic_and_objective"
    elif (anchor_coverage >= .5 or topic_coverage >= .5) and objective_coverage > 0:
        rel, relevance_rule = .5, "supported_related_sector"
    elif anchor_coverage > 0 or topic_coverage > 0:
        rel, relevance_rule = .2, "loose_keyword_only"
    else:
        rel, relevance_rule = 0.0, "no_context_match"

    user_fit = len(independent_preference_terms & terms) / len(independent_preference_terms) if independent_preference_terms else None
    published = observation.get("published_at") or observation.get("observed_at")
    fresh = freshness_score(published)
    vel = _trend_velocity(observation)
    source_type = observation.get("source_type")
    source_quality = {
        "official": 1.0,
        "retailer": 1.0,
        "trend_series": 1.0,
        "job_search": 1.0,
        "news": .7,
        "reporting": .7,
        "repost": .3,
        "user_generated": .3,
        "ugc": .3,
    }.get(source_type, .3)
    features = {
        "rel": rel,
        "change": min(1.0, max(.35, observation.get("change_magnitude", .7 if observation.get("event_kind") == "changed" else .45))),
        "vel": vel, "reach": None, "spread": min(1.0, max(0, source_count) / 2), "fresh": fresh,
        "source_quality": source_quality,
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
    missing = {}
    if weights.get("vel", 0) > 0 and vel is None:
        missing["vel"] = "no compatible velocity baseline; Google Trends requires at least five index points"
    if weights.get("reach", 0) > 0:
        missing["reach"] = "no comparable reach metric is available from the active sources"
    if weights.get("user_fit", 0) > 0 and user_fit is None:
        missing["user_fit"] = "no saved interests or entities to compare"
    return {
        "priority": round(score, 1), "evidence_score": round(evidence_score, 1),
        "evidence_label": "heuristic", "coverage": round(coverage, 2),
        "tier": tier, "version": "priority_v0.3",
        "features": {k: round(v, 3) if isinstance(v, (int, float)) else None for k, v in features.items()},
        "weights": weights,
        "context_match": {"entity": round(anchor_coverage, 3), "topic": round(topic_coverage, 3),
                          "interests": round(max(interest_coverage, explicit_entity_coverage), 3),
                          "objective": round(objective_coverage, 3), "relevance_rule": relevance_rule},
        "why_ranked": why,
        "missing": missing,
    }
