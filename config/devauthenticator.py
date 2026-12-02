import hmac
import os
from oauthenticator.generic import GenericOAuthenticator


class DevAndCognitoAuthenticator(GenericOAuthenticator):
    def _dev_users(self):
        raw = os.environ.get("JH_DEV_USERS", "").strip()
        users = {}
        if not raw:
            return users
        for item in raw.split(","):
            item = item.strip()
            if not item or ":" not in item:
                continue
            username, password = item.split(":", 1)
            username = username.strip()
            password = password.strip()
            if username and password:
                users[username] = password
        return users

    def normalize_username(self, username):
        return (username or "").strip()

    async def authenticate(self, handler, data=None):
        data = data or {}
        username = (data.get("username") or "").strip()
        password = data.get("password") or ""

        dev_users = self._dev_users()
        if username in dev_users and hmac.compare_digest(dev_users[username], password):
            # dict com auth_state (mesmo mínimo) p/ não quebrar o spawn
            return {"name": username, "auth_state": {"dev_user": True}}

        # OAuth (Cognito via PlanApp): devolve o resultado COMPLETO,
        # preservando o auth_state que o GenericOAuthenticator montou.
        return await super().authenticate(handler, data)    

