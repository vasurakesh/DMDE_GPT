"""Every permission and the seven standard roles. The migrate step writes these to the database."""

PERMISSIONS = {
    "chat.read": "Read their own conversations",
    "chat.use": "Send messages to AI models",
    "models.manage": "Register, change and activate AI models",
    "users.view": "See user accounts and login history",
    "users.manage": "Create and change user accounts",
    "users.manage_admins": "Create and change administrators",
    "audit.view": "Read the audit log",
    "system.view": "See the administration dashboard",
}

SUPER_ADMIN = "super_admin"
ADMIN_ROLES = {SUPER_ADMIN, "admin"}

_CHAT = ["chat.read", "chat.use"]
ROLES = {
    SUPER_ADMIN: ("Super Administrator", list(PERMISSIONS)),
    "admin": ("Administrator", [p for p in PERMISSIONS if p != "users.manage_admins"]),
    "manager": ("Manager", [*_CHAT, "users.view", "system.view"]),
    "researcher": ("Researcher", _CHAT),
    "developer": ("Developer", _CHAT),
    "standard": ("Standard User", _CHAT),
    "read_only": ("Read-only User", ["chat.read"]),
}
