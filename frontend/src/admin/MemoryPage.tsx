import { MemoryList } from "@/memory/MemoryList";

export function MemoryPage() {
  return (
    <>
      <h2 className="font-semibold">Facts about the organization</h2>
      <p className="text-muted mb-4">
        Every answer to every person knows what is switched on here, so add only what has been checked and what everyone
        may know. Longer or cited knowledge belongs in a library that is shared with everyone.
      </p>
      <MemoryList place={{ scope: "organization" }} canEdit />
    </>
  );
}
