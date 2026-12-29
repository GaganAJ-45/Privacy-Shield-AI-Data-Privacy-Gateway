"""Conservative, local matching of detected PERSON name mentions."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from rapidfuzz import fuzz

_TITLES = {"mr", "mrs", "ms", "dr", "prof"}
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class MatchingThresholds:
    """Configurable confidence cutoffs; scores are normalized to 0..1."""

    high_confidence: float = 0.92
    review_confidence: float = 0.72

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.review_confidence)
            or not math.isfinite(self.high_confidence)
            or not 0 <= self.review_confidence < self.high_confidence <= 1
        ):
            raise ValueError("Thresholds must satisfy 0 <= review < high <= 1")


@dataclass
class _Cluster:
    """A temporary identity group built only for one matching operation."""

    canonical: str
    first_index: int
    variants: set[str] = field(default_factory=set)
    entity_id: str | None = None


@dataclass
class _Mention:
    detection: Mapping[str, Any]
    original: str
    normalized: str
    tokens: tuple[str, ...]


def normalize_name(name: str) -> str:
    """Normalize titles, case, whitespace, and punctuation for comparison."""
    normalized = unicodedata.normalize("NFKC", name).casefold()
    tokens = _TOKEN_RE.findall(normalized)
    while tokens and tokens[0] in _TITLES:
        tokens.pop(0)
    return " ".join(tokens)


def match_person_entities(
    detections: Sequence[Mapping[str, Any]],
    thresholds: MatchingThresholds | None = None,
) -> list[dict[str, Any]]:
    """Assign per-message IDs to detected PERSON mentions conservatively.

    ``detections`` is the list returned by ``detect_pii``. High-confidence
    matches share an ID. Medium-confidence relationships are returned in
    ``possible_matches`` while the mention retains a separate ID for review.
    Low-confidence mentions also receive their own IDs. No input is mutated,
    stored, logged, or sent outside the process.
    """
    if isinstance(detections, (str, bytes)) or not isinstance(detections, Sequence):
        raise TypeError("detections must be a sequence of detection mappings")
    thresholds = thresholds or MatchingThresholds()

    mentions: list[_Mention] = []
    for detection in detections:
        if not isinstance(detection, Mapping):
            raise TypeError("each detection must be a mapping")
        if detection.get("entity_type") != "PERSON":
            continue
        value = detection.get("value")
        if not isinstance(value, str):
            raise TypeError("PERSON detection values must be strings")
        normalized = normalize_name(value)
        if not normalized:
            continue
        mentions.append(_Mention(detection, value, normalized, tuple(normalized.split())))

    if not mentions:
        return []

    # Seed canonical full-name clusters from all mentions first. This lets a
    # first-name reference earlier in the text consider full names that appear
    # later, while the resulting IDs are still ordered by first mention.
    full_name_indices = [
        index for index, mention in enumerate(mentions)
        if _is_full_name(mention.tokens)
    ]
    full_clusters, full_cluster_for_index = _build_full_name_clusters(
        mentions, full_name_indices, thresholds
    )
    name_occurrence_counts = Counter(mention.normalized for mention in mentions)

    occurrence_cluster: dict[int, _Cluster] = dict(full_cluster_for_index)
    occurrence_decision: dict[int, tuple[str, float, str, list[tuple[_Cluster, float, str]]]] = {}
    short_name_clusters: dict[str, _Cluster] = {}
    abbreviation_clusters: dict[str, _Cluster] = {}

    for index, mention in enumerate(mentions):
        if index in full_cluster_for_index:
            cluster = full_cluster_for_index[index]
            alternative_matches = _full_name_candidates(
                mention.normalized,
                mention.tokens,
                [candidate for candidate in full_clusters if candidate is not cluster],
                thresholds,
            )
            if alternative_matches:
                occurrence_decision[index] = (
                    "medium",
                    min(max(item[1] for item in alternative_matches), thresholds.high_confidence - 1e-6),
                    "similar full name has a conflicting candidate; kept separate for review",
                    alternative_matches,
                )
            elif len(cluster.variants) > 1:
                reason = "high fuzzy similarity with matching name structure"
                confidence = _best_similarity(mention.normalized, cluster.variants)
                occurrence_decision[index] = ("high", confidence, reason, [])
            elif cluster.canonical == mention.normalized:
                if name_occurrence_counts[mention.normalized] > 1:
                    reason = "exact normalized name repeated in this message"
                    confidence = 1.0
                    occurrence_decision[index] = ("high", confidence, reason, [])
                else:
                    occurrence_decision[index] = (
                        "low", 0.0, "no sufficiently similar full-name candidate; assigned a separate ID", [],
                    )
            continue

        if len(mention.tokens) == 1:
            candidates = _first_name_candidates(mention.tokens[0], full_clusters)
            if len(candidates) == 1 and candidates[0].first_index < index:
                cluster = candidates[0]
                occurrence_cluster[index] = cluster
                occurrence_decision[index] = (
                    "high",
                    0.97,
                    "unique first-name reference in this message",
                    [],
                )
            elif candidates:
                cluster = _Cluster(mention.normalized, index, {mention.normalized})
                occurrence_cluster[index] = cluster
                reason = (
                    "ambiguous first-name reference; kept separate for review"
                    if len(candidates) > 1
                    else "first-name reference precedes its full-name candidate; review required"
                )
                possible = [
                    (candidate, _best_similarity(mention.normalized, candidate.variants),
                     "full name is a possible referent")
                    for candidate in candidates
                ]
                occurrence_decision[index] = (
                    "medium", thresholds.review_confidence, reason, possible,
                )
            else:
                cluster = short_name_clusters.get(mention.normalized)
                if cluster is None:
                    cluster = _Cluster(mention.normalized, index, {mention.normalized})
                    short_name_clusters[mention.normalized] = cluster
                else:
                    cluster.first_index = min(cluster.first_index, index)
                occurrence_cluster[index] = cluster
                exact_repeat = any(
                    prior < index and mentions[prior].normalized == mention.normalized
                    and occurrence_cluster.get(prior) is cluster
                    for prior in range(index)
                )
                occurrence_decision[index] = (
                    ("high", 1.0, "exact repeated name", []) if exact_repeat
                    else ("low", 0.0, "no full-name candidate found; assigned a separate ID", [])
                )
            continue

        # Initials and abbreviated multi-token forms are structurally useful,
        # but never auto-merged: initials alone are not unique identity proof.
        abbreviation_candidates = _abbreviation_candidates(mention.tokens, full_clusters)
        if abbreviation_candidates:
            cluster = abbreviation_clusters.get(mention.normalized)
            if cluster is None:
                cluster = _Cluster(mention.normalized, index, {mention.normalized})
                abbreviation_clusters[mention.normalized] = cluster
            occurrence_cluster[index] = cluster
            possible = [
                (candidate, similarity, reason)
                for candidate, similarity, reason in abbreviation_candidates
            ]
            occurrence_decision[index] = (
                "medium", thresholds.review_confidence,
                "initial or abbreviated name; review before merging", possible,
            )
            continue

        candidate_matches = _full_name_candidates(mention.normalized, mention.tokens, full_clusters, thresholds)
        cluster = _Cluster(mention.normalized, index, {mention.normalized})
        occurrence_cluster[index] = cluster
        review_candidates = [item for item in candidate_matches if item[1] >= thresholds.review_confidence]
        if review_candidates:
            confidence = min(
                max(item[1] for item in review_candidates),
                thresholds.high_confidence - 1e-6,
            )
            occurrence_decision[index] = (
                "medium", confidence,
                "similar full name requires structural review; kept separate", review_candidates,
            )
        else:
            occurrence_decision[index] = (
                "low", 0.0, "no sufficiently similar full-name candidate; assigned a separate ID", [],
            )

    # IDs are deterministic for each operation and ordered by first occurrence
    # within each confidently grouped identity.
    clusters = {id(cluster): cluster for cluster in occurrence_cluster.values()}
    ordered_clusters = sorted(clusters.values(), key=lambda item: item.first_index)
    for number, cluster in enumerate(ordered_clusters, start=1):
        cluster.entity_id = f"PERSON_{number}"

    output: list[dict[str, Any]] = []
    for index, mention in enumerate(mentions):
        cluster = occurrence_cluster[index]
        level, confidence, reason, possible = occurrence_decision[index]
        detection = mention.detection
        output.append({
            "entity_type": "PERSON",
            "original_name": mention.original,
            "normalized_name": mention.normalized,
            "entity_id": cluster.entity_id,
            "confidence": round(float(confidence), 4),
            "matching_level": level,
            "matching_reason": reason,
            "start": detection.get("start"),
            "end": detection.get("end"),
            "possible_matches": [
                {
                    "entity_id": candidate.entity_id,
                    "normalized_name": candidate.canonical,
                    "similarity": round(float(candidate_confidence), 4),
                    "reason": candidate_reason,
                }
                for candidate, candidate_confidence, candidate_reason in possible
            ],
        })
    return output


def _is_full_name(tokens: tuple[str, ...]) -> bool:
    return len(tokens) >= 2 and all(len(token) > 1 for token in tokens)


def _ratio(left: str, right: str) -> float:
    return fuzz.ratio(left, right) / 100.0


def _best_similarity(name: str, variants: set[str]) -> float:
    return max((_ratio(name, variant) for variant in variants), default=0.0)


def _build_full_name_clusters(
    mentions: list[_Mention],
    indices: list[int],
    thresholds: MatchingThresholds,
) -> tuple[list[_Cluster], dict[int, _Cluster]]:
    unique: dict[str, list[int]] = defaultdict(list)
    for index in indices:
        unique[mentions[index].normalized].append(index)
    names = list(unique)
    links: dict[str, set[str]] = {name: set() for name in names}

    for left_index, left_name in enumerate(names):
        left_tokens = tuple(left_name.split())
        for right_name in names[left_index + 1 :]:
            right_tokens = tuple(right_name.split())
            if left_tokens[-1] != right_tokens[-1]:
                continue
            if _ratio(left_name, right_name) < thresholds.high_confidence:
                continue
            if _ratio(left_tokens[0], right_tokens[0]) < thresholds.high_confidence:
                continue
            links[left_name].add(right_name)
            links[right_name].add(left_name)

    # Merge only reciprocal, unambiguous high-confidence pairs. Ambiguous fuzzy
    # neighborhoods remain separate and are surfaced later as review options.
    parent = {name: name for name in names}

    def root(name: str) -> str:
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for name in names:
        if len(links[name]) != 1:
            continue
        other = next(iter(links[name]))
        if len(links[other]) == 1:
            a, b = root(name), root(other)
            parent[b] = a

    groups: dict[str, list[str]] = defaultdict(list)
    for name in names:
        groups[root(name)].append(name)

    clusters: list[_Cluster] = []
    cluster_by_name: dict[str, _Cluster] = {}
    for variants in groups.values():
        first_index = min(unique[variant][0] for variant in variants)
        canonical = min(variants, key=lambda variant: min(unique[variant]))
        cluster = _Cluster(canonical, first_index, set(variants))
        clusters.append(cluster)
        for variant in variants:
            cluster_by_name[variant] = cluster
    index_map = {
        index: cluster_by_name[mentions[index].normalized]
        for index in indices
    }
    return clusters, index_map


def _first_name_candidates(first_name: str, clusters: list[_Cluster]) -> list[_Cluster]:
    return [cluster for cluster in clusters if any(variant.split()[0] == first_name for variant in cluster.variants)]


def _abbreviation_candidates(
    reference: tuple[str, ...],
    clusters: list[_Cluster],
) -> list[tuple[_Cluster, float, str]]:
    candidates = []
    for cluster in clusters:
        for variant in cluster.variants:
            tokens = tuple(variant.split())
            if len(tokens) != len(reference) or not any(len(token) == 1 for token in reference):
                continue
            if all(ref == full or (len(ref) == 1 and ref == full[0]) for ref, full in zip(reference, tokens)):
                candidates.append((cluster, _ratio(" ".join(reference), variant), "initials align with this full name"))
                break
    return candidates


def _full_name_candidates(
    name: str,
    tokens: tuple[str, ...],
    clusters: list[_Cluster],
    thresholds: MatchingThresholds,
) -> list[tuple[_Cluster, float, str]]:
    candidates = []
    for cluster in clusters:
        for variant in cluster.variants:
            candidate_tokens = tuple(variant.split())
            similarity = _ratio(name, variant)
            if similarity < thresholds.review_confidence:
                continue
            same_surname = tokens[-1] == candidate_tokens[-1]
            same_first = tokens[0] == candidate_tokens[0]
            if same_surname:
                reason = "similar full name with matching surname; review candidate"
            elif same_first:
                reason = "similarity is high but surname differs; review candidate only"
            else:
                continue
            candidates.append((cluster, similarity, reason))
            break
    return sorted(candidates, key=lambda item: (-item[1], item[0].first_index))
