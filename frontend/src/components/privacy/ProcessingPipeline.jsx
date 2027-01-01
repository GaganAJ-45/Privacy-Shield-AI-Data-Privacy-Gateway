import { motion } from 'framer-motion'
import { useEntrance } from '../../utils/motion'
import { pipelineStages } from '../../utils/pipeline'
import PipelineStage from './PipelineStage'
export default function ProcessingPipeline({ attempt, hasPreviousResult, preserveFocus = false }) {
  const entrance = useEntrance()
  const rows = attempt?.stages
  const pending = attempt?.status === 'pending'
  const ordered = rows || pipelineStages.map(([stage]) => ({ stage, outcome: 'unknown' }))
  return (
    <section className="processing-pipeline" aria-label="Privacy processing pipeline">
      <header>
        <h3>Privacy processing pipeline</h3>
        {attempt?.requestId && <p className="pipeline-request">Request {attempt.requestId}</p>}
      </header>
      {pending ? (
        <p>Awaiting confirmed stage outcomes.</p>
      ) : !rows ? (
        <p>Processing outcome unavailable</p>
      ) : null}
      {attempt?.status === 'cancelled' && (
        <p>The browser stopped waiting. Backend processing may still continue.</p>
      )}
      {hasPreviousResult && attempt?.status !== 'completed' && (
        <p>
          This timeline describes this attempt. The chat retains the previous successful result.
        </p>
      )}
      <motion.ol
        key={preserveFocus ? 'panel-stages' : `${attempt?.id}-${rows ? 'confirmed' : 'unknown'}`}
        className="pipeline-list"
        {...(rows ? entrance : { initial: false })}
      >
        {ordered.map((row) => {
          const definition = pipelineStages.find(([id]) => id === row.stage)
          return (
            <PipelineStage
              key={row.stage}
              label={definition[1]}
              explanation={definition[2]}
              outcome={row.outcome}
              duration={row.duration_ms}
            />
          )
        })}
      </motion.ol>
      <p className="pipeline-note">
        Redaction includes entity matching. Durations overlap and must not be added together.
      </p>
    </section>
  )
}
