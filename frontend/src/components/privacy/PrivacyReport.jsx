export default function PrivacyReport({ metadata }) {
  const m = metadata || {}
  const rows = [
    ['Detected entities', m.entitiesDetected],
    ['Masked replacements', m.entitiesMasked],
    ['Entity types', m.entityTypes?.join(', ') || (m.entitiesDetected === 0 ? 'None' : null)],
    ['Processing duration', m.processingTimeMs == null ? null : `${m.processingTimeMs} ms`],
    ['Request ID', m.requestId],
    ['Processing outcome', m.outcome],
  ]
  return (
    <details className="privacy-report">
      <summary>Privacy report</summary>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value ?? 'Unavailable'}</dd>
          </div>
        ))}
      </dl>
      <p>
        Detected spans and actual replacements can differ because duplicate spans are masked once.
        These counts do not guarantee that all sensitive information was detected.
      </p>
    </details>
  )
}
