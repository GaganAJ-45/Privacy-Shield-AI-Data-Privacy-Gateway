import {
  Area,
  AreaChart,
  CartesianGrid,
  XAxis,
  YAxis,
  ResponsiveContainer,
  Pie,
  PieChart,
  Tooltip,
} from 'recharts'
import { Activity, ChartPie, ScanLine } from 'lucide-react'
import { useMotionAllowed } from '../utils/motion'

const dateFormat = new Intl.DateTimeFormat(undefined, {
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
})
const displayDate = (day) => dateFormat.format(new Date(day + 'T00:00:00Z'))
const labels = {
  PERSON: 'Names',
  EMAIL_ADDRESS: 'Email addresses',
  PHONE_NUMBER: 'Phone numbers',
  IN_PHONE_NUMBER: 'Indian phone numbers',
  CREDIT_CARD: 'Credit cards',
  IP_ADDRESS: 'IP addresses',
  IN_PAN: 'PAN numbers',
  IN_AADHAAR: 'Aadhaar numbers',
  IN_BANK_ACCOUNT: 'Bank accounts',
  IN_GSTIN: 'GST identification numbers',
}
const tipStyle = {
  background: 'var(--raised)',
  border: '1px solid var(--edge)',
  borderRadius: 10,
  color: 'var(--text)',
  fontSize: 12,
}

export default function AnalyticsCharts({ data }) {
  const animate = useMotionAllowed()
  const outcomes = [
    { name: 'Successful', value: data.successful, fill: 'var(--emerald)' },
    { name: 'Failed', value: data.failed, fill: 'var(--rose)' },
    { name: 'Privacy blocked', value: data.privacy_blocked, fill: 'var(--amber)' },
  ]
  const ranked = Object.entries(data.entity_counts).sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  )
  const rate = ((100 * data.successful) / data.total_requests).toLocaleString(undefined, {
    maximumFractionDigits: 1,
  })
  return (
    <div className="analytics-charts">
      <section className="chart-card">
        <h2>
          <Activity />
          Request Activity
        </h2>
        <div className="activity-plot">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              accessibilityLayer
              title="Daily requests"
              data={data.requests_over_time}
              margin={{ left: 0, right: 14, top: 12, bottom: 0 }}
            >
              <defs>
                <linearGradient id="activity-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--chart-violet)" stopOpacity={0.48} />
                  <stop offset="100%" stopColor="var(--chart-violet)" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="var(--edge)" vertical={false} strokeDasharray="3 5" />
              <XAxis
                dataKey="date"
                tickFormatter={displayDate}
                tick={{ fill: 'var(--muted)', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                minTickGap={20}
                tickMargin={9}
              />
              <YAxis
                allowDecimals={false}
                width={35}
                tick={{ fill: 'var(--muted)', fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                labelFormatter={displayDate}
                contentStyle={tipStyle}
                itemStyle={{ color: 'var(--text)' }}
              />
              <Area
                type="monotone"
                name="Requests"
                dataKey="requests"
                stroke="var(--chart-violet)"
                strokeWidth={2.5}
                fill="url(#activity-fill)"
                dot={
                  data.requests_over_time.length === 1
                    ? { r: 5, fill: 'var(--chart-violet)' }
                    : false
                }
                activeDot={{ r: 5 }}
                isAnimationActive={animate}
                animationDuration={400}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
        <ul className="sr-only" aria-label="Daily request counts">
          {data.requests_over_time.map((d) => (
            <li key={d.date}>
              {d.date}: {d.requests}
            </li>
          ))}
        </ul>
      </section>
      <section className="chart-card">
        <h2>
          <ChartPie />
          Request Outcomes
        </h2>
        <div className="outcome-plot">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart accessibilityLayer title="Request outcomes">
              <Pie
                data={outcomes.filter((o) => o.value > 0)}
                dataKey="value"
                nameKey="name"
                innerRadius="73%"
                outerRadius="94%"
                startAngle={90}
                endAngle={-270}
                stroke="var(--panel)"
                strokeWidth={2}
                isAnimationActive={animate}
                animationDuration={400}
              />
              <Tooltip contentStyle={tipStyle} itemStyle={{ color: 'var(--text)' }} />
            </PieChart>
          </ResponsiveContainer>
          <div className="rate">
            <strong>{rate}%</strong>
            <small>Success rate</small>
          </div>
        </div>
        <ul className="outcome-key">
          {outcomes.map((o) => (
            <li key={o.name}>
              <i style={{ background: o.fill }} />
              {o.name}
              <b>{o.value.toLocaleString()}</b>
            </li>
          ))}
        </ul>
      </section>
      <section className="chart-card entities">
        <h2>
          <ScanLine />
          Sensitive Data Detected
        </h2>
        {ranked.length ? (
          <ol>
            {ranked.map(([key, n]) => (
              <li key={key}>
                <span>{labels[key] || key.toLowerCase().replaceAll('_', ' ')}</span>
                <div className="count-track" aria-hidden="true">
                  <i style={{ width: (100 * n) / ranked[0][1] + '%' }} />
                </div>
                <b>{n.toLocaleString()}</b>
              </li>
            ))}
          </ol>
        ) : (
          <p>No detected occurrences recorded.</p>
        )}
      </section>
    </div>
  )
}

