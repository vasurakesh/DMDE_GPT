import { Check } from "lucide-react";

import { QueryState } from "@/ui/State";
import { Table } from "@/ui/Table";

import { useRoles } from "./users";

const LABELS: Record<string, string> = {
  "chat.read": "Read own chats",
  "chat.use": "Use AI models",
  "users.view": "See accounts",
  "users.manage": "Manage accounts",
  "users.manage_admins": "Manage administrators",
  "models.manage": "Manage models",
  "audit.view": "Read audit log",
  "system.view": "See overview",
};

export function RolesPage() {
  const roles = useRoles();
  return (
    <>
      <p className="text-muted mb-3">
        Nobody can open another person's chats, whatever their role. Roles are fixed in this version.
      </p>
      <QueryState query={roles}>
        {(rows) => (
          <Table label="Roles and what they allow" headings={["Role", ...Object.values(LABELS)]}>
            {rows.toSorted((a, b) => b.permissions.length - a.permissions.length).map((role) => (
              <tr key={role.code}>
                <td className="font-medium whitespace-nowrap">{role.name}</td>
                {Object.keys(LABELS).map((code) => (
                  <td key={code}>
                    {role.permissions.includes(code) ? (
                      <Check aria-label="Yes" className="text-accent size-4" />
                    ) : (
                      <span className="text-muted">No</span>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </Table>
        )}
      </QueryState>
    </>
  );
}
