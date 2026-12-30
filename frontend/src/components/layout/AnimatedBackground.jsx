import { useId } from 'react'
// Fixed geometry keeps the decorative mesh stable across route and theme changes.
const strands = Array.from({ length: 42 }, (_, i) => {
  const t = i / 41
  const curve = Math.sin(t * Math.PI) * 65
  return `M-40 ${195 + t * 320}
    C190 ${225 + t * 385 - curve} 310 ${545 - t * 430} 720 ${405 + t * 20}
    C1100 ${280 + t * 290} 1200 ${185 + t * 390 + curve} 1480 ${525 - t * 330}`
})
export default function AnimatedBackground() {
  const id = useId()
  return (
    <div className="sky" aria-hidden="true">
      <svg className="waves" viewBox="0 0 1440 900" preserveAspectRatio="none" fill="none">
        <defs>
          <linearGradient id={id}>
            <stop stopColor="var(--cyan)" />
            <stop offset=".19" stopColor="#318bff" />
            <stop offset=".38" stopColor="#656fff" stopOpacity=".08" />
            <stop offset=".62" stopColor="#7664ff" stopOpacity=".08" />
            <stop offset=".83" stopColor="#9758ff" />
            <stop offset="1" stopColor="var(--violet)" />
          </linearGradient>
        </defs>
        <g stroke={'url(#' + id + ')'}>
          {strands.map((d, i) => (
            <path
              key={i}
              d={d}
              strokeWidth={i === 0 ? 1.6 : 0.85}
              opacity={0.75 - (0.58 * i) / 42}
            />
          ))}
          <g strokeDasharray=".1 12" strokeLinecap="round" strokeWidth="2" opacity=".58">
            {strands
              .filter((_, i) => i % 6 === 0)
              .map((d) => (
                <path key={d} d={d} />
              ))}
          </g>
        </g>
      </svg>
      <svg className="particles" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        {Array.from({ length: 175 }, (_, i) => (
          <circle
            key={i}
            cx={(i * 613) % 1440}
            cy={(i * i * 23 + i * 7) % 900}
            r={i % 9 === 0 ? 1.8 : 0.85}
            opacity={0.16 + (i % 7) * 0.085}
            fill={i % 2 ? 'var(--violet)' : 'var(--cyan)'}
          />
        ))}
      </svg>
    </div>
  )
}
