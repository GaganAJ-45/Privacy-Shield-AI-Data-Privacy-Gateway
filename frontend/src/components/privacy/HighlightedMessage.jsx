// Python offsets are half-open Unicode code-point indices, not UTF-16 indices.
export function spanSegments(text, spans) {
  const points = Array.from(text)
  if (
    !Array.isArray(spans) ||
    !spans.every(
      (s) =>
        s &&
        Number.isSafeInteger(s.start) &&
        Number.isSafeInteger(s.end) &&
        s.start >= 0 &&
        s.end > s.start &&
        s.end <= points.length &&
        typeof s.entity_type === 'string' &&
        /^[A-Z][A-Z0-9_]{0,63}$/.test(s.entity_type),
    )
  )
    return null
  const bounds = [...new Set([0, points.length, ...spans.flatMap((s) => [s.start, s.end])])].sort(
    (a, b) => a - b,
  )
  return bounds.slice(0, -1).map((start, i) => ({
    text: points.slice(start, bounds[i + 1]).join(''),
    labels: [
      ...new Set(
        spans.filter((s) => s.start <= start && s.end >= bounds[i + 1]).map((s) => s.entity_type),
      ),
    ],
  }))
}
export default function HighlightedMessage({ text, spans }) {
  const segments = spanSegments(text, spans)
  return (
    <>
      <div className="privacy-text">
        {segments
          ? segments.map((s, i) =>
              s.labels.length ? (
                <mark
                  key={i}
                  title={s.labels.join(', ')}
                  aria-label={s.labels.join(', ') + ': ' + s.text}
                >
                  {s.text}
                </mark>
              ) : (
                <span key={i}>{s.text}</span>
              ),
            )
          : text}
      </div>
      {segments === null ? (
        <p>Highlighting unavailable: valid detection spans were not provided.</p>
      ) : (
        <p className="entity-labels">
          {[...new Set(spans.map((s) => s.entity_type))].join(' · ') || 'No entities detected.'}
        </p>
      )}
    </>
  )
}
