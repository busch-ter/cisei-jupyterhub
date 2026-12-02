"""
Integração VibePlanner AI com JupyterHub.

Credencial de serviço fornecida por variável de ambiente.
"""

import os

vibeplanner_token = os.environ.get("VIBEPLANNER_JUPYTERHUB_TOKEN")

if vibeplanner_token:
    c.JupyterHub.services = [
        {
            "name": "vibeplanner",
            "oauth_redirect_uri": "https://hub.ciseiplan.netiswork.pro.br/dev/vibeplanner/oauth_callback",
            "api_token": vibeplanner_token,
        },
    ]

c.JupyterHub.load_roles = [{'name': 'vibeplanner-spawner', 'scopes': ['list:users', 'read:users:name', 'servers'], 'services': ['vibeplanner']}, {'name': 'vibeplanner-access', 'scopes': ['access:services!service=vibeplanner'], 'users': ['andrel.luppi@outlook.com', 'aramis.hmoraes@pucpr.br', 'fernando.busch@ter.grupomarista.org.br', 'fernando.busch@ter.org.br', 'fernandobusch8@gmail.com', 'vinnius.kruger@pucpr.edu.br']}, {'name': 'user', 'scopes': ['self', 'access:services!service=vibeplanner']}]
