'use client';
import { RadarChart, Radar, PolarGrid, PolarAngleAxis, ResponsiveContainer, PolarRadiusAxis } from 'recharts';

const DIMENSIONS = [
  { subject: 'Communication', key: 'communication_clarity' },
  { subject: 'Grammar',       key: 'grammar_language' },
  { subject: 'Confidence',    key: 'confidence' },
  { subject: 'Logical Flow',  key: 'logical_flow' },
  { subject: 'Content Depth', key: 'content_depth' },
];

export default function ScoreRadar({ scores, color = '#1A56DB', height = 280 }) {
  const data = DIMENSIONS.map((d) => ({
    subject: d.subject,
    score: Number(scores?.[d.key] ?? 0),
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <RadarChart data={data} outerRadius="75%">
        <PolarGrid stroke="#334155" />
        <PolarAngleAxis dataKey="subject" tick={{ fill: '#94A3B8', fontSize: 12 }} />
        <PolarRadiusAxis domain={[0, 10]} tick={false} axisLine={false} stroke="#334155" />
        <Radar name="Score" dataKey="score" stroke={color} fill={color} fillOpacity={0.28} />
      </RadarChart>
    </ResponsiveContainer>
  );
}
