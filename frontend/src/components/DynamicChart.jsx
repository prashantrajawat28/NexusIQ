import React from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';

const SERIES_COLORS = ['#2563EB', '#10B981', '#0EA5E9', '#D97706'];

export default function DynamicChart({ spec }) {
  if (!spec || !Array.isArray(spec.data) || spec.data.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center text-[13px] text-[#64748B]">
        No chartable numeric series returned for this query.
      </div>
    );
  }

  const xKey = spec.xKey || Object.keys(spec.data[0])[0];
  const yKeys =
    Array.isArray(spec.yKeys) && spec.yKeys.length > 0
      ? spec.yKeys
      : Object.keys(spec.data[0]).filter((k) => k !== xKey);

  const isLine = spec.type === 'line' || spec.type === 'area';

  return (
    <div className="w-full">
      {spec.title && (
        <div className="mb-3 flex items-center justify-between">
          <h4 className="font-display text-[14px] font-semibold text-[#0F172A]">{spec.title}</h4>
          <span className="rounded-full border border-[#E2E8F0] bg-[#F1F5F9] px-2.5 py-0.5 font-mono text-[12px] text-[#475569]">
            {isLine ? 'Line Series' : 'Bar Comparison'}
          </span>
        </div>
      )}
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {isLine ? (
            <LineChart data={spec.data} margin={{ top: 8, right: 16, left: 4, bottom: 24 }}>
              <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey={xKey}
                interval={0}
                angle={spec.data.length > 4 ? -18 : 0}
                textAnchor={spec.data.length > 4 ? 'end' : 'middle'}
                height={spec.data.length > 4 ? 56 : 30}
                tick={{ fill: '#475569', fontSize: 11, fontFamily: 'Inter' }}
                axisLine={{ stroke: '#CBD5E1' }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: '#475569', fontSize: 12, fontFamily: 'JetBrains Mono' }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0F172A',
                  border: '1px solid #1E293B',
                  borderRadius: '6px',
                  color: '#F8FAFC',
                  fontSize: '12px',
                  fontFamily: 'JetBrains Mono',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px', color: '#475569' }} />
              {yKeys.map((key, idx) => (
                <Line
                  key={key}
                  type="monotone"
                  dataKey={key}
                  stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  activeDot={{ r: 5 }}
                />
              ))}
            </LineChart>
          ) : (
            <BarChart data={spec.data} margin={{ top: 8, right: 16, left: 4, bottom: 24 }}>
              <CartesianGrid stroke="#E2E8F0" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey={xKey}
                interval={0}
                angle={spec.data.length > 4 ? -18 : 0}
                textAnchor={spec.data.length > 4 ? 'end' : 'middle'}
                height={spec.data.length > 4 ? 56 : 30}
                tick={{ fill: '#475569', fontSize: 11, fontFamily: 'Inter' }}
                axisLine={{ stroke: '#CBD5E1' }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: '#475569', fontSize: 12, fontFamily: 'JetBrains Mono' }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0F172A',
                  border: '1px solid #1E293B',
                  borderRadius: '6px',
                  color: '#F8FAFC',
                  fontSize: '12px',
                  fontFamily: 'JetBrains Mono',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px', color: '#475569' }} />
              {yKeys.map((key, idx) => (
                <Bar
                  key={key}
                  dataKey={key}
                  fill={SERIES_COLORS[idx % SERIES_COLORS.length]}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={48}
                />
              ))}
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}
