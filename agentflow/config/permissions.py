"""Role-based permissions matrix and `require_role` / `require_permission` guards."""

from __future__ import annotations

from models.user import UserRole, normalize_user_role


class PermissionDeniedError(PermissionError):
    """Raised when an unauthenticated or under-privileged user attempts a protected action."""


ROLE_DISPLAY_NAMES: dict[UserRole, str] = {
    UserRole.SUPER_ADMIN: "Super Admin",
    UserRole.OWNER: "Owner",
    UserRole.ADMIN: "Admin",
    UserRole.ORG_ADMIN: "Organization Admin",
    UserRole.MANAGER: "Manager",
    UserRole.AGENT: "Agent",
    UserRole.SUPPORT_AGENT: "Support Agent",
    UserRole.VIEWER: "Viewer",
}

ASSIGNABLE_ORG_ROLES: tuple[UserRole, ...] = (
    UserRole.OWNER,
    UserRole.ADMIN,
    UserRole.ORG_ADMIN,
    UserRole.MANAGER,
    UserRole.AGENT,
    UserRole.SUPPORT_AGENT,
    UserRole.VIEWER,
)

# Canonical 5-role names for UI & Team management
CANONICAL_TEAM_ROLES: tuple[UserRole, ...] = (
    UserRole.OWNER,
    UserRole.ADMIN,
    UserRole.MANAGER,
    UserRole.AGENT,
    UserRole.VIEWER,
)

_VIEWER_PERMS: frozenset[str] = frozenset(
    {
        "overview:read",
        "profile:read",
        "profile:update",
        "conversations:read",
        "customers:read",
        "knowledge:read",
        "agents:read",
        "workflows:read",
        "analytics:read",
    }
)

_SUPPORT_AGENT_PERMS: frozenset[str] = frozenset(
    {
        "overview:read",
        "profile:read",
        "profile:update",
        "conversations:read",
        "conversations:reply",
        "customers:read",
        "knowledge:read",
        "agents:read",
        "workflows:read",
    }
)

_MANAGER_PERMS: frozenset[str] = _SUPPORT_AGENT_PERMS | frozenset(
    {
        "team:read",
        "team:invite",
        "agents:manage",
        "workflows:manage",
        "knowledge:manage",
        "customers:manage",
        "enquiries.manage",
        "analytics:read",
        "billing:read",
    }
)

_ORG_ADMIN_PERMS: frozenset[str] = _MANAGER_PERMS | frozenset(
    {
        "team:change_role",
        "team:deactivate",
        "organization:manage",
        "audit_logs:read",
        "settings:manage",
        "billing:manage",
    }
)

_OWNER_PERMS: frozenset[str] = _ORG_ADMIN_PERMS | frozenset(
    {
        "organization:delete",
        "ownership:transfer",
    }
)

_SUPER_ADMIN_PERMS: frozenset[str] = _OWNER_PERMS | frozenset(
    {
        "platform:super_admin",
        "organizations:view_all",
    }
)

PERMISSIONS_MATRIX: dict[UserRole, frozenset[str]] = {
    UserRole.VIEWER: _VIEWER_PERMS,
    UserRole.AGENT: _SUPPORT_AGENT_PERMS,
    UserRole.SUPPORT_AGENT: _SUPPORT_AGENT_PERMS,
    UserRole.MANAGER: _MANAGER_PERMS,
    UserRole.ADMIN: _ORG_ADMIN_PERMS,
    UserRole.ORG_ADMIN: _ORG_ADMIN_PERMS,
    UserRole.OWNER: _OWNER_PERMS,
    UserRole.SUPER_ADMIN: _SUPER_ADMIN_PERMS,
}


def permissions_for_role(actor_role: UserRole | str | None) -> frozenset[str]:
    """Return the full frozenset of permissions granted to `actor_role`."""
    if actor_role is None:
        return frozenset()
    try:
        role = normalize_user_role(actor_role)
    except ValueError:
        return frozenset()
    return PERMISSIONS_MATRIX.get(role, frozenset())


def has_permission(actor_role: UserRole | str | None, permission: str) -> bool:
    """Return True if `actor_role` grants `permission` in `PERMISSIONS_MATRIX`."""
    if actor_role is None:
        return False
    try:
        role = normalize_user_role(actor_role)
    except ValueError:
        return False
    return permission in PERMISSIONS_MATRIX.get(role, frozenset())


def require_role(
    actor_role: UserRole | str | None,
    *allowed_roles: UserRole | str,
) -> UserRole:
    """Verify `actor_role` is present and included in `allowed_roles`.

    Raises:
        PermissionDeniedError: If `actor_role` is missing, invalid, or not permitted.
    """
    if actor_role is None:
        raise PermissionDeniedError("Authentication is required for this action.")

    try:
        role = normalize_user_role(actor_role)
    except ValueError as exc:
        raise PermissionDeniedError(f"Unrecognized role: {actor_role!r}") from exc

    allowed = {normalize_user_role(r) for r in allowed_roles}
    if role not in allowed:
        allowed_labels = ", ".join(ROLE_DISPLAY_NAMES.get(r, r.value) for r in sorted(allowed, key=lambda x: x.value))
        raise PermissionDeniedError(
            f"Access denied for role '{ROLE_DISPLAY_NAMES.get(role, role.value)}'. "
            f"Required role: {allowed_labels}."
        )
    return role


def require_permission(actor_role: UserRole | str | None, permission: str) -> UserRole:
    """Verify `actor_role` holds `permission` in `PERMISSIONS_MATRIX`."""
    if actor_role is None:
        raise PermissionDeniedError("Authentication is required for this action.")
    try:
        role = normalize_user_role(actor_role)
    except ValueError as exc:
        raise PermissionDeniedError(f"Unrecognized role: {actor_role!r}") from exc

    if not has_permission(role, permission):
        raise PermissionDeniedError(
            f"Role '{ROLE_DISPLAY_NAMES.get(role, role.value)}' lacks permission '{permission}'."
        )
    return role
