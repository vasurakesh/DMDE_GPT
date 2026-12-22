import { Owners } from "./Owners";

export function ProjectsPage() {
  return (
    <>
      <p className="text-muted mb-4">
        You see which projects exist. Their contents are open to their members only, and an administrator is not one of
        them unless a manager of the project adds them.
      </p>
      <Owners path="projects" title="Projects and their owners" />
    </>
  );
}
