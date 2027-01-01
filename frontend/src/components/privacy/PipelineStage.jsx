import { CircleCheck, CircleX, CircleHelp, MinusCircle } from 'lucide-react'
import { stageOutcomes } from '../../utils/pipeline'
const icons = {
  completed: CircleCheck,
  failed: CircleX,
  not_reached: MinusCircle,
  unknown: CircleHelp,
}
export default function PipelineStage({ label, explanation, outcome, duration }) {
  const Icon = icons[outcome] || CircleHelp
  return (
    <li className="pipeline-stage" data-outcome={outcome}>
      <details>
        <summary>
          <Icon size={17} aria-hidden="true" />
          <span>
            <strong>{label}</strong>
            <span className="pipeline-state">
              {stageOutcomes[outcome] || 'Unknown'}
              {duration == null ? '' : ` · ${duration} ms`}
            </span>
          </span>
        </summary>
        <p>{explanation}</p>
        {outcome === 'unknown' && (
          <p>Completion is unconfirmed. A nested stage may have interrupted this work.</p>
        )}
      </details>
    </li>
  )
}
