import { AlertTriangle, AlertCircle, Info, Minus } from 'lucide-react';

const PRIORITY_MAP = {
  low: { label: 'Low', cls: 'bg-blue-500/10 text-blue-400 border-blue-500/20', Icon: Minus },
  medium: { label: 'Medium', cls: 'bg-amber-500/10 text-amber-400 border-amber-500/20', Icon: Info },
  high: { label: 'High', cls: 'bg-red-500/10 text-red-400 border-red-500/20', Icon: AlertCircle },
  critical: { label: 'Critical', cls: 'bg-red-700/20 text-red-300 border-red-700/30', Icon: AlertTriangle },
};

export default function PriorityBadge({ priority }) {
  const p = PRIORITY_MAP[priority] || { label: priority, cls: 'bg-zinc-500/10 text-zinc-400 border-zinc-500/20', Icon: Minus };
  const { Icon } = p;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${p.cls} w-fit`}>
      <Icon size={10} strokeWidth={2} />
      {p.label}
    </span>
  );
}
