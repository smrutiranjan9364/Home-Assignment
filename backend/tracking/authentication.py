from datetime import timedelta
from http.cookies import SimpleCookie

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied

SESSION_COOKIE = "trackpoint_session"
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "TrackPoint"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def token_expired(token):
    """Tokens are created at login; they stop working after TOKEN_TTL_HOURS."""
    return timezone.now() - token.created > timedelta(hours=settings.TOKEN_TTL_HOURS)


def set_session_cookie(response, request, key):
    """The browser app keeps its session in an HttpOnly cookie, so page scripts can never read the token."""
    response.set_cookie(
        SESSION_COOKIE,
        key,
        max_age=int(settings.TOKEN_TTL_HOURS * 3600),
        httponly=True,
        secure=request.is_secure(),
        samesite="Strict",
        path="/",
    )


def clear_session_cookie(response):
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="Strict")


def cookie_from_headers(headers):
    """Read the session cookie from raw ASGI headers (WebSocket handshake)."""
    for name, value in headers or []:
        if name == b"cookie":
            morsel = SimpleCookie(value.decode("latin-1")).get(SESSION_COOKIE)
            return morsel.value if morsel else None
    return None


class ExpiringTokenAuthentication(TokenAuthentication):
    """`Authorization: Token ...` for API clients, or the HttpOnly session cookie for the browser app.

    Cookie requests that change data must carry the custom header (a cross-site form or image cannot
    set it) on top of the SameSite=Strict cookie, which blocks cross-site request forgery.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            return result
        key = request.COOKIES.get(SESSION_COOKIE)
        if not key:
            return None
        if request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != CSRF_VALUE:
            raise PermissionDenied("Cross-site request blocked.")
        return self.authenticate_credentials(key)

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if token_expired(token):
            token.delete()
            raise AuthenticationFailed("Session expired. Sign in again.")
        return user, token
