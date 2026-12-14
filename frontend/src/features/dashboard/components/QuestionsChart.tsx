import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import type { DailyQuestions } from '@/features/dashboard/api'

function shortDate(value: string): string {
  // `value` is an ISO date (YYYY-MM-DD) in UTC.
  return `${value.slice(8, 10)}/${value.slice(5, 7)}`
}

function longDate(value: string): string {
  const parsed = new Date(`${value}T00:00:00Z`)
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleDateString('id-ID', { day: 'numeric', month: 'long', timeZone: 'UTC' })
}

export function QuestionsChart({ data }: { data: DailyQuestions[] }) {
  const chartData = data.map((point) => ({ ...point, label: shortDate(point.date) }))

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pertanyaan per hari</CardTitle>
        <CardDescription>Tujuh hari terakhir (UTC)</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="h-64 w-full" data-testid="questions-chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: -16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} />
              <Tooltip
                labelFormatter={(label) => {
                  const key = typeof label === 'string' ? label : ''
                  const point = data.find((entry) => shortDate(entry.date) === key)
                  return point ? longDate(point.date) : key
                }}
                formatter={(value) => [`${String(value)} pertanyaan`, 'Jumlah']}
              />
              <Line
                type="monotone"
                dataKey="count"
                stroke="var(--primary)"
                strokeWidth={2}
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <ul className="sr-only" data-testid="questions-data">
          {data.map((point) => (
            <li key={point.date}>
              {longDate(point.date)}: {point.count} pertanyaan
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}
