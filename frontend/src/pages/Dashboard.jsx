import { useEffect, useState } from 'react'
import { getAnalytics } from '../services/analyticsService'
import { safeMessage } from '../services/api'
import useAuth from '../hooks/useAuth'
import '../styles/analytics.css'

import {
  Activity,
  CircleCheck,
  ShieldAlert,
  CircleX,
  Fingerprint,
  Timer,
  RefreshCw,
  Info,
  ChartNoAxesCombined,
  TriangleAlert,
} from 'lucide-react'
import AnalyticsCharts from './AnalyticsCharts'

const metrics = [
  ['Total Requests', 'total_requests', Activity, 'violet'],
  ['Successful', 'successful', CircleCheck, 'emerald'],
  ['Privacy Blocked', 'privacy_blocked', ShieldAlert, 'amber'],
  ['Failed', 'failed', CircleX, 'rose'],
  ['PII Detected', 'total_detected', Fingerprint, 'aqua'],
  ['Avg. Processing', 'average_duration_ms', Timer, 'blue'],
]
function metricValue(key, value) {
  if (value == null) return '—'
  if (key === 'average_duration_ms')
    return value >= 1000 ? (value / 1000).toFixed(2) + 's' : value.toLocaleString() + ' ms'
  return value.toLocaleString()
}

export default function Dashboard() {
  const [period, setPeriod] = useState('7d')
  const [revision, setRevision] = useState(0)
  const [state, setState] = useState({ loading: true, data: null, error: null })
  const { expireSession } = useAuth()
  useEffect(() => {
    const controller = new AbortController()
    queueMicrotask(async () => {
      if (controller.signal.aborted) return
      setState({ loading: true, data: null, error: null })
      try {
        const data = await getAnalytics(period, controller.signal)
        if (!controller.signal.aborted) setState({ loading: false, data, error: null })
      } catch (error) {
        if (controller.signal.aborted) return
        if (error.status === 401) expireSession()
        else setState({ loading: false, data: null, error: safeMessage(error) })
      }
    })
    return () => controller.abort()
  }, [period, revision, expireSession])
  const { data, loading, error } = state
  const refresh = () => setRevision((n) => n + 1)
  return (
    <section className="analytics-page">
      <header className="analytics-heading">
        <div>
          <h1>Privacy Analytics</h1>
          <p>Monitor your AI activity and privacy protection.</p>
        </div>
        <div className="analytics-controls">
          <div role="group" aria-label="Time range" className="analytics-period">
            {[
              ['today', 'Today'],
              ['7d', '7 Days'],
              ['30d', '30 Days'],
            ].map(([key, label]) => (
              <button key={key} aria-pressed={period === key} onClick={() => setPeriod(key)}>
                {label}
              </button>
            ))}
          </div>
          <button
            className="analytics-tool"
            disabled={loading}
            aria-label="Refresh analytics"
            title="Refresh analytics"
            onClick={refresh}
          >
            <RefreshCw size={16} />
          </button>
          <button
            className="analytics-tool"
            popoverTarget="analytics-info"
            aria-label="Analytics details"
            title="Analytics details"
          >
            <Info size={17} />
          </button>
          <aside id="analytics-info" popover="auto" aria-label="Analytics details">
            <h2>About these metrics</h2>
            <p>
              Analytics records counts, outcomes and timing independently of chat saving. Messages
              and replies are excluded. Earlier unmeasured requests are excluded too.
            </p>
            <p>
              Ranges include today and start at midnight in{' '}
              {data?.timezone || 'the configured server timezone'}. Only finished processing
              attempts count.
            </p>
            <p>
              Successful requests produced a final reply. Privacy checks stopped blocked requests
              before AI submission. Other failures include provider and restoration errors.
            </p>
            <p>
              Average duration includes local processing and the AI wait across all outcomes.
              History and analytics writes are excluded.
            </p>
            <p>
              PII counts are detector findings. Repeated or overlapping findings can count
              separately. Detection may miss sensitive information.
            </p>
            <button popoverTarget="analytics-info" popoverTargetAction="hide">
              Close
            </button>
          </aside>
        </div>
      </header>
      {error ? (
        <div className="analytics-state" role="alert">
          <TriangleAlert />
          <h2>Analytics could not load</h2>
          <p>{error}</p>
          <button onClick={refresh}>Try again</button>
        </div>
      ) : (
        <>
          {loading && (
            <span role="status" className="sr-only">
              Loading analytics
            </span>
          )}
          <dl className="analytics-cards" aria-busy={loading}>
            {metrics.map(([label, key, Icon, tone]) => (
              <div className="metric" data-tone={tone} key={key}>
                <dt>
                  <span className="metric-icon">
                    <Icon size={17} />
                  </span>
                  {label}
                </dt>
                <dd>
                  {loading ? (
                    <span className="analytics-skeleton" />
                  ) : (
                    metricValue(key, data?.[key])
                  )}
                </dd>
              </div>
            ))}
          </dl>
          {loading ? (
            <div aria-hidden="true" className="analytics-skeleton chart-skeleton" />
          ) : (
            data && (
              <>
                {data.detection_unavailable > 0 && (
                  <p className="analytics-warning">
                    <TriangleAlert size={16} /> Detection counts unavailable for{' '}
                    {data.detection_unavailable} of {data.total_requests} requests.
                  </p>
                )}
                {data.total_requests === 0 ? (
                  <div className="analytics-state" role="status">
                    <ChartNoAxesCombined />
                    <h2>No activity in this period</h2>
                    <p>Choose a different range or process a message in AI Chat.</p>
                  </div>
                ) : (
                  <AnalyticsCharts data={data} />
                )}
              </>
            )
          )}
        </>
      )}
    </section>
  )
}
