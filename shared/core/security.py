"""Authentication & authorization primitives.
 
* `JwtManager` — RS256 (private/public key pair, RSA 4096) encode/decode.
* `Permission` — platform RBAC permission strings.
* `require_permission` — FastAPI dependency factory enforcing permissions.
* `VaultClient` — small hvac wrapper that lazily reads secrets on demand.
"""
 
from __future__ import annotations
 
import os
from enum import StrEnum
 
import jwt
import structlog
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
 
from shared.core.config import Settings, get_settings
 
logger = structlog.get_logger(__name__)
 
_bearer = HTTPBearer(auto_error=False)
 
 
class Permission(StrEnum):
    """RBAC permission strings used across the platform."""
 
    ORDER_READ = "order:read"
    ORDER_WRITE = "order:write"
    ORDER_CANCEL = "order:cancel"
    PAYMENT_READ = "payment:read"
    PAYMENT_WRITE = "payment:write"
    PAYMENT_REFUND = "payment:refund"
    FRAUD_READ = "fraud:read"
    ANALYTICS_READ = "analytics:read"
    ADMIN = "admin"
 
 
class Principal(BaseModel):
    """Authenticated actor — carried on request.state.principal."""
 
    subject: str                       # `sub` claim: stable user/service id
    tenant_id: str | None = None
    permissions: set[str]
 
 
class VaultClient:
    """Thin wrapper around hvac that caches secrets for the process.
 
    Falls back transparently to environment variables when Vault is
    unreachable — keeps local development Vault-optional while production
    enforces Vault via VAULT_TOKEN/VAULT_NAMESPACE.
    """
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = None
        self._cache: dict[str, str] = {}
 
    def _client_or_none(self):
        if self._client is not None:
            return self._client
        if not self._settings.vault_token:
            return None
        try:
            import hvac
 
            self._client = hvac.Client(
                url=self._settings.vault_addr,
                token=self._settings.vault_token,
            )
            if not self._client.is_authenticated():
                logger.warning("vault_auth_failed")
                self._client = None
        except Exception as exc:  # noqa: BLE001
            logger.warning("vault_unavailable", error=str(exc))
            self._client = None
        return self._client

    def get(self, path: str, key: str) -> str | None:
        """Read secret/<path>/<key>, falling back to os.environ."""

        cache_key = f"{path}/{key}"
        if cache_key in self._cache:
            return self._cache[cache_key]
        value: str | None = None
        client = self._client_or_none()
        if client is not None:
            try:
                response = client.secrets.kv.v2.read_secret_version(
                    path=path, mount_point=self._settings.vault_mount
                )
                value = response["data"]["data"].get(key)
            except Exception as exc:  # noqa: BLE001
                logger.warning("vault_read_failed", path=path, key=key, error=str(exc))
        if value is None:
            value = os.environ.get(key)
        if value is not None:
            self._cache[cache_key] = value
        return value


class JwtManager:
    """RS256 JWT encode/decode for service-issued and IdP-issued tokens."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._leasing_vault = VaultClient(settings)

    def _private_key(self) -> str | None:
        key = self._settings.jwt_private_key or self._leasing_vault.get(
            "jwt", "JWT_PRIVATE_KEY"
        )
        return key.replace("\\n", "\n") if key else None

    def _public_key(self) -> str | None:
        key = self._settings.jwt_public_key or self._leasing_vault.get(
            "jwt", "JWT_PUBLIC_KEY"
        )
        return key.replace("\\n", "\n") if key else None

    def decode_and_verify(self, token: str) -> dict:
        """Validate a JWT and return its claims.

        Raises:
            jwt.PyJWTError / KeyError — caller converts to HTTP 401.
        """

        public_key = self._public_key()
        if not public_key:
            raise RuntimeError("JWT public key is not configured")
        return jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=self._settings.jwt_audience,
            issuer=self._settings.jwt_issuer,
        )

    def encode_service_token(self, subject: str, permissions: list[str]) -> str:
        """Issue a short-lived internal service token."""

        import datetime as dt

        private_key = self._private_key()
        if not private_key:
            raise RuntimeError("JWT private key is not configured")
        now = dt.datetime.now(dt.UTC)
        claims = {
            "iss": self._settings.jwt_issuer,
            "aud": self._settings.jwt_audience,
            "sub": subject,
            "iat": int(now.timestamp()),
            "exp": int((now + dt.timedelta(
                seconds=self._settings.jwt_access_token_ttl_seconds
            )).timestamp()),
            "permissions": permissions,
        }
        return jwt.encode(claims, private_key, algorithm="RS256")


async def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> Principal:
    """Extract & verify a JWT Principal.

    In `local` environment WITHOUT configured keys this dependency runs in
    permissive dev-bypass mode: it logs a warning once and returns the dev
    principal. Any other misconfiguration fails closed with 401.
    """

    dev_bypass = settings.is_local and not settings.jwt_public_key
    if credentials is None:
        if dev_bypass:
            logger.warning("auth_dev_bypass", reason="no Authorization header")
            return Principal(
                subject="dev-user",
                permissions={p.value for p in Permission},
            )
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="missing credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = JwtManager(settings).decode_and_verify(credentials.credentials)
        return Principal(
            subject=claims["sub"],
            tenant_id=claims.get("tenant"),
            permissions=set(claims.get("permissions", [])),
        )
    except Exception as exc:  # noqa: BLE001
        logger.info("auth_token_rejected", error=str(exc))
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_permission(permission: Permission):
    """FastAPI dependency factory enforcing one RBAC permission."""

    async def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if permission.value not in principal.permissions:
            logger.warning(
                "auth_permission_denied",
                subject=principal.subject,
                required=permission.value,
            )
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail=f"missing permission: {permission.value}",
            )
        return principal

    return dependency





