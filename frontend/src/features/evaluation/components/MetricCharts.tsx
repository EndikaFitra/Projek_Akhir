import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { methodLabel } from '@/features/documents/format'
import { METRICS, type MethodScoreRow } from '@/features/evaluation/types'

interface MetricChartsProps {
  rows: MethodScoreRow[]
}

const COLORS = ['#2563eb', '#16a34a', '#f59e0b', '#dc2626']

export function MetricCharts({ rows }: MetricChartsProps) {
  if (rows.length === 0) return null

  const barData = METRICS.map((metric) => {
    const point: Record<string, string | number> = { label: metric.label }
    for (const row of rows) {
      point[row.method] = row.scores[metric.key] ?? 0
    }
    return point
  })

  const radarData = METRICS.map((metric) => {
    const point: Record<string, string | number> = { label: metric.label }
    for (const row of rows) {
      point[row.method] = row.scores[metric.key] ?? 0
    }
    return point
  })

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Perbandingan metrik</CardTitle>
          <CardDescription>Skor rata-rata per metode (0–1)</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="h-72 w-full" data-testid="evaluation-bar-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} margin={{ top: 8, right: 12, bottom: 0, left: -16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={10} />
                <YAxis domain={[0, 1]} tickLine={false} axisLine={false} fontSize={12} />
                <Tooltip formatter={(value) => Number(value).toFixed(3)} />
                <Legend />
                {rows.map((row, index) => (
                  <Bar
                    key={row.method}
                    dataKey={row.method}
                    name={methodLabel(row.method)}
                    fill={COLORS[index % COLORS.length]}
                    radius={[3, 3, 0, 0]}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Profil metode</CardTitle>
          <CardDescription>Radar enam metrik</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="h-72 w-full" data-testid="evaluation-radar-chart">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={radarData}>
                <PolarGrid stroke="var(--border)" />
                <PolarAngleAxis dataKey="label" fontSize={10} />
                <PolarRadiusAxis domain={[0, 1]} fontSize={10} />
                <Tooltip formatter={(value) => Number(value).toFixed(3)} />
                <Legend />
                {rows.map((row, index) => (
                  <Radar
                    key={row.method}
                    dataKey={row.method}
                    name={methodLabel(row.method)}
                    stroke={COLORS[index % COLORS.length]}
                    fill={COLORS[index % COLORS.length]}
                    fillOpacity={0.15}
                  />
                ))}
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      <ul className="sr-only" data-testid="evaluation-chart-data">
        {rows.map((row) => (
          <li key={row.method}>
            {methodLabel(row.method)}:
            {METRICS.map((metric) => (
              <span key={metric.key}>
                {' '}
                {metric.label} {(row.scores[metric.key] ?? 0).toFixed(3)};
              </span>
            ))}
          </li>
        ))}
      </ul>
    </div>
  )
}
