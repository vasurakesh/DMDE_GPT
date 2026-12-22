export function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="bg-raised rounded-xl border p-4">
      <p className="text-muted text-[13px]">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {note && <p className="text-muted mt-0.5 text-[13px]">{note}</p>}
    </div>
  );
}
