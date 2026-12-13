from __future__ import annotations

try:
    from .models import Principal
except ImportError:
    from models import Principal

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"invoice:read", "feed:read"}),
    "billing": frozenset({"invoice:read", "invoice:write", "invoice:refund", "feed:read"}),
    "admin": frozenset({"invoice:read", "invoice:write", "invoice:refund", "feed:read", "audit:read"}),
}


class Authorizer:
    def __init__(self) -> None:
        self._revoked_users: set[str] = set()

    def revoke_user(self, user_id: str) -> None:
        self._revoked_users.add(user_id)

    def authorize(self, principal: Principal, tenant_id: str, action: str) -> None:
        if not principal.active or principal.user_id in self._revoked_users:
            raise PermissionError(f"Principal {principal.user_id} is inactive or revoked")
        if principal.tenant_id != tenant_id:
            raise PermissionError(
                f"Cross-tenant access denied for {principal.user_id} on tenant {tenant_id}"
            )
        allowed = ROLE_PERMISSIONS.get(principal.role, frozenset())
        if action not in allowed:
            raise PermissionError(
                f"Role {principal.role} is not permitted to perform {action}"
            )
