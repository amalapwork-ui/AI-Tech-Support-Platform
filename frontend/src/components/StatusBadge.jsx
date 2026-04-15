const STATUS_MAP = {
  open: { label: 'Open', cls: 'bg-blue-500/10 text-blue-400 border-blue-500/20' },
  in_progress: { label: 'In Progress', cls: 'bg-amber-500/10 text-amber-400 border-amber-500/20' },
  waiting: { label: 'Waiting', cls: 'bg-purple-500/10 text-purple-400 border-purple-500/20' },
  resolved: { label: 'Resolved', cls: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' },
  closed: { label: 'Closed', cls: 'bg-zinc-500/10 text-zinc-400 border-zinc-500/20' },
};

export default function StatusBadge({ status }) {
  const s = STATUS_MAP[status] || { label: status, cls: 'bg-zinc-500/10 text-zinc-400 border-zinc-500/20' };
  return (
    <span className={`px-2 py-0.5 rounded-full text-xs font-medium border ${s.cls} w-fit`}>
      {s.label}
    </span>
  );
}
