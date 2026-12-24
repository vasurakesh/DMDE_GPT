"""Every permission and the seven standard roles. The migrate step writes these to the database."""

PERMISSIONS = {
    "chat.read": "Read their own conversations, notes and memory",
    "chat.use": "Send messages to AI models, and keep notes and memories",
    "knowledge.read": "Search and read the documents shared with them",
    "knowledge.use": "Make libraries and upload documents",
    "knowledge.admin": "See indexing status, change search settings and library owners",
    "projects.read": "Open the projects they are a member of",
    "projects.use": "Make projects and work in them",
    "artifacts.read": "Open documents, presentations and other artifacts, and study with them",
    "artifacts.use": "Make and change artifacts, also with AI models",
    "agents.use": "Let agents work, start research and run workflows",
    "skills.use": "Use the skills that are shared with them",
    "skills.create": "Write and import skills. Imported ones wait for a review",
    "agents.manage": "Change the agents and see the state of the sandbox",
    "skills.review": "Approve or reject skills, and turn them on and off",
    "projects.admin": "See which projects exist and change their owners",
    "memory.admin": "Change the facts that every answer in the organization uses",
    "models.manage": "Register, change and activate AI models",
    "users.view": "See user accounts and login history",
    "users.manage": "Create and change user accounts",
    "groups.manage": "Create groups and choose their members",
    "users.manage_admins": "Create and change administrators",
    "audit.view": "Read the audit log",
    "system.view": "See the administration dashboard",
}

SUPER_ADMIN = "super_admin"
ADMIN_ROLES = {SUPER_ADMIN, "admin"}

_READ = ["chat.read", "knowledge.read", "projects.read", "artifacts.read"]
_CHAT = [*_READ, "chat.use", "knowledge.use", "projects.use", "artifacts.use"]
_CHAT += ["agents.use", "skills.use", "skills.create"]
ROLES = {
    SUPER_ADMIN: ("Super Administrator", list(PERMISSIONS)),
    "admin": ("Administrator", [p for p in PERMISSIONS if p != "users.manage_admins"]),
    "manager": ("Manager", [*_CHAT, "users.view", "system.view"]),
    "researcher": ("Researcher", _CHAT),
    "developer": ("Developer", _CHAT),
    "standard": ("Standard User", _CHAT),
    "read_only": ("Read-only User", _READ),
}
