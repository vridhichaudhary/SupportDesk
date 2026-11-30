import os
from typing import Optional
from urllib.parse import urlencode

import httpx
import structlog

from src.core.config import settings
from src.core.exceptions import ServiceUnavailableException, ValidationException

logger = structlog.get_logger()


class OAuthUserInfo:
    def __init__(
        self,
        provider: str,
        provider_id: str,
        email: str,
        first_name: str,
        last_name: str,
        avatar_url: Optional[str] = None,
    ):
        self.provider = provider
        self.provider_id = provider_id
        self.email = email
        self.first_name = first_name
        self.last_name = last_name
        self.avatar_url = avatar_url


def require_oauth_configuration(client_id: str, client_secret: str) -> None:
    if (
        not client_id
        or not client_secret
        or client_id.startswith("mock-")
        or client_secret.startswith("mock-")
    ):
        raise ServiceUnavailableException("This sign-in provider is not configured.")


class GoogleOAuthProvider:
    def __init__(self) -> None:
        self.client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()

    @property
    def redirect_uri(self) -> str:
        uri = os.getenv("GOOGLE_REDIRECT_URI", f"{settings.FRONTEND_URL}/auth/callback/google")
        if settings.ENVIRONMENT == "production" and "localhost" in uri:
            logger.warning(
                "Google OAuth redirect_uri points at localhost in production — "
                "set GOOGLE_REDIRECT_URI (or FRONTEND_URL) and register the exact "
                "URL in the Google Cloud Console's Authorized redirect URIs.",
                redirect_uri=uri,
            )
        return uri

    def get_authorization_url(self, state: str) -> str:
        require_oauth_configuration(self.client_id, self.client_secret)
        base_url = "https://accounts.google.com/o/oauth2/v2/auth"
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "openid email profile",
            "state": state,
        }
        return f"{base_url}?{urlencode(params)}"

    async def get_user_info(self, code: str) -> OAuthUserInfo:
        require_oauth_configuration(self.client_id, self.client_secret)

        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if token_resp.status_code != 200:
                raise ValidationException("Failed to exchange Google OAuth code")
            token_data = token_resp.json()
            access_token = token_data.get("access_token")

            user_resp = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if user_resp.status_code != 200:
                raise ValidationException("Failed to fetch Google user profile")
            user_data = user_resp.json()
            if (
                not user_data.get("id")
                or not user_data.get("email")
                or not user_data.get("verified_email")
            ):
                raise ValidationException("Google did not return a verified email address")

            return OAuthUserInfo(
                provider="google",
                provider_id=user_data.get("id", ""),
                email=user_data.get("email", ""),
                first_name=user_data.get("given_name", "Google"),
                last_name=user_data.get("family_name", "User"),
                avatar_url=user_data.get("picture"),
            )


class GitHubOAuthProvider:
    def __init__(self) -> None:
        self.client_id = os.getenv("GITHUB_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("GITHUB_CLIENT_SECRET", "").strip()

    @property
    def redirect_uri(self) -> str:
        uri = os.getenv("GITHUB_REDIRECT_URI", f"{settings.FRONTEND_URL}/auth/callback/github")
        if settings.ENVIRONMENT == "production" and "localhost" in uri:
            logger.warning(
                "GitHub OAuth redirect_uri points at localhost in production — "
                "set GITHUB_REDIRECT_URI (or FRONTEND_URL) and register the exact "
                "URL as the Authorization callback URL in the GitHub OAuth App settings.",
                redirect_uri=uri,
            )
        return uri

    def get_authorization_url(self, state: str) -> str:
        require_oauth_configuration(self.client_id, self.client_secret)
        base_url = "https://github.com/login/oauth/authorize"
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "user:email",
            "state": state,
        }
        return f"{base_url}?{urlencode(params)}"

    async def get_user_info(self, code: str) -> OAuthUserInfo:
        require_oauth_configuration(self.client_id, self.client_secret)

        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
            )
            if token_resp.status_code != 200:
                raise ValidationException("Failed to exchange GitHub OAuth code")
            token_data = token_resp.json()
            access_token = token_data.get("access_token")

            user_resp = await client.get(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"token {access_token}",
                    "User-Agent": "SupportDesk-AI",
                },
            )
            if user_resp.status_code != 200:
                raise ValidationException("Failed to fetch GitHub user profile")
            user_data = user_resp.json()

            # Handle primary email fetch
            emails_resp = await client.get(
                "https://api.github.com/user/emails",
                headers={
                    "Authorization": f"token {access_token}",
                    "User-Agent": "SupportDesk-AI",
                },
            )
            email = None
            if emails_resp.status_code == 200:
                emails = emails_resp.json()
                for e in emails:
                    if e.get("primary") and e.get("verified"):
                        email = e.get("email")
                        break

            if not email or not user_data.get("id"):
                raise ValidationException("GitHub did not return a verified primary email address")

            name_parts = (user_data.get("name") or "GitHub User").split(" ", 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ""

            return OAuthUserInfo(
                provider="github",
                provider_id=str(user_data.get("id")),
                email=email,
                first_name=first_name,
                last_name=last_name,
                avatar_url=user_data.get("avatar_url"),
            )


google_oauth_provider = GoogleOAuthProvider()
github_oauth_provider = GitHubOAuthProvider()
