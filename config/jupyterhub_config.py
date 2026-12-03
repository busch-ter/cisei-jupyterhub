import sys
import os
import docker

sys.path.insert(0, "/srv/jupyterhub")

from dockerspawner import DockerSpawner
from devauthenticator import DevAndCognitoAuthenticator


MCP_IMAGE = "planapp-mcp:latest"
MCP_NETWORK = "features_default"

# ============================================================
# Rede interna do stack de planejamento
#
# Contém:
#   - network-service
#   - planning-service
#
# O MCP precisa estar conectado a esta rede para que possa
# resolver:
#
#   http://network-service:8080
#
# e acessar o Planning Service.
# ============================================================

MCP_PLANNING_NETWORK = "cisei-planning-stack_cisei-internal"

MCP_SOURCE = "/home/ciseiadmin/planapp-mcp"


# ============================================================
# PLANAPP — armazenamento privado por usuário
# ============================================================

PLANAPP_USERS_BASE = "/home/ciseiadmin/planapp-users"

PLANAPP_USER_MOUNT = "/home/jovyan/work/planapp-user"
PLANAPP_LOG_MOUNT = "/home/jovyan/work/planapp-user/logs"
PLANAPP_REPORT_MOUNT = "/home/jovyan/work/planapp-user/reports"

# Caminho equivalente dentro do MCP
PLANAPP_MCP_USER_MOUNT = "/workspace/planapp-user"


def ensure_user_mcp(spawner, user_host_dir):
    """
    Garante que exista um MCP dedicado para o usuário.

    O MCP:

      - usa a imagem PlanApp MCP;
      - recebe o volume persistente geral do usuário;
      - monta o código do MCP em /app;
      - monta o workspace geral do usuário em /workspace;
      - monta o diretório privado do PlanApp em
        /workspace/planapp-user;
      - conecta-se à rede features_default;
      - conecta-se à rede cisei-planning-stack_cisei-internal.

    Redes:

        features_default
            |
            +--> ferramentas/features existentes

        cisei-planning-stack_cisei-internal
            |
            +--> network-service
            +--> planning-service

    O diretório privado:

        /home/ciseiadmin/planapp-users/<escaped_username>/

    é compartilhado entre:

        Jupyter:
            /home/jovyan/work/planapp-user

        MCP:
            /workspace/planapp-user

    A função é idempotente:

        - se o MCP não existe, cria;
        - se já existe, não recria;
        - se estiver parado, inicia;
        - se faltar uma rede necessária, conecta;
        - se já estiver corretamente conectado, não faz nada.
    """

    client = docker.from_env()

    username = spawner.user.name
    escaped_username = spawner.escaped_name

    container_name = f"mcp-{escaped_username}"
    volume_name = f"jupyterhub-user-{escaped_username}"

    print(
        f"[MCP] garantindo MCP para {username}: "
        f"{container_name}",
        flush=True,
    )

    print(
        f"[MCP] workspace privado host: "
        f"{user_host_dir}",
        flush=True,
    )

    # ========================================================
    # Verifica se o container já existe
    # ========================================================

    try:
        container = client.containers.get(container_name)

        print(
            f"[MCP] container existente: "
            f"{container_name} ({container.status})",
            flush=True,
        )

        # ----------------------------------------------------
        # Garante que o MCP esteja rodando
        # ----------------------------------------------------

        if container.status != "running":
            print(
                f"[MCP] iniciando {container_name}",
                flush=True,
            )

            container.start()

        # ----------------------------------------------------
        # Atualiza informações de rede
        # ----------------------------------------------------

        container.reload()

        networks = (
            container.attrs
            .get("NetworkSettings", {})
            .get("Networks", {})
        )

        # ----------------------------------------------------
        # Garante features_default
        # ----------------------------------------------------

        if MCP_NETWORK not in networks:

            print(
                f"[MCP] conectando {container_name} à rede "
                f"{MCP_NETWORK}",
                flush=True,
            )

            try:
                container.connect(MCP_NETWORK)

                print(
                    f"[MCP] {container_name} conectado à "
                    f"{MCP_NETWORK}",
                    flush=True,
                )

            except docker.errors.APIError as exc:

                print(
                    f"[MCP] ERRO ao conectar "
                    f"{container_name} à rede "
                    f"{MCP_NETWORK}: {exc}",
                    flush=True,
                )

                raise

        else:

            print(
                f"[MCP] {container_name} já está conectado "
                f"à {MCP_NETWORK}",
                flush=True,
            )

        # ----------------------------------------------------
        # Garante rede do Planner
        # ----------------------------------------------------

        container.reload()

        networks = (
            container.attrs
            .get("NetworkSettings", {})
            .get("Networks", {})
        )

        if MCP_PLANNING_NETWORK not in networks:

            print(
                f"[MCP] conectando {container_name} à rede "
                f"{MCP_PLANNING_NETWORK}",
                flush=True,
            )

            try:
                container.connect(MCP_PLANNING_NETWORK)

                print(
                    f"[MCP] {container_name} conectado à "
                    f"{MCP_PLANNING_NETWORK}",
                    flush=True,
                )

            except docker.errors.APIError as exc:

                print(
                    f"[MCP] ERRO ao conectar "
                    f"{container_name} à rede "
                    f"{MCP_PLANNING_NETWORK}: {exc}",
                    flush=True,
                )

                raise

        else:

            print(
                f"[MCP] {container_name} já está conectado "
                f"à {MCP_PLANNING_NETWORK}",
                flush=True,
            )

        # ----------------------------------------------------
        # Exibe as redes finais
        # ----------------------------------------------------

        container.reload()

        final_networks = (
            container.attrs
            .get("NetworkSettings", {})
            .get("Networks", {})
        )

        print(
            f"[MCP] redes finais de {container_name}: "
            f"{list(final_networks.keys())}",
            flush=True,
        )

        return

    except docker.errors.NotFound:
        pass

    # ========================================================
    # Criação do MCP
    # ========================================================

    print(
        f"[MCP] criando {container_name}",
        flush=True,
    )

    container = client.containers.run(
        image=MCP_IMAGE,
        name=container_name,
        detach=True,

        # ----------------------------------------------------
        # Rede inicial do MCP
        #
        # A rede do Planner será adicionada imediatamente
        # depois da criação.
        # ----------------------------------------------------
        network=MCP_NETWORK,

        volumes={

            # ------------------------------------------------
            # Código compartilhado do MCP
            # ------------------------------------------------

            MCP_SOURCE: {
                "bind": "/app",
                "mode": "rw",
            },

            # ------------------------------------------------
            # Workspace geral do usuário
            #
            # É o mesmo named volume usado pelo Jupyter:
            #
            # Jupyter -> /home/jovyan/work
            # MCP     -> /workspace
            # ------------------------------------------------

            volume_name: {
                "bind": "/workspace",
                "mode": "rw",
            },

            # ------------------------------------------------
            # Workspace privado do PlanApp
            #
            # MESMO diretório host utilizado pelo Jupyter:
            #
            # Host:
            # /home/ciseiadmin/planapp-users/<usuario>
            #
            # Jupyter:
            # /home/jovyan/work/planapp-user
            #
            # MCP:
            # /workspace/planapp-user
            # ------------------------------------------------

            user_host_dir: {
                "bind": PLANAPP_MCP_USER_MOUNT,
                "mode": "rw",
            },
        },

        environment={

            "PLANAPP_USER_ID": username,

            # Diretório privado dentro do MCP
            "PLANAPP_USER_DIR": PLANAPP_MCP_USER_MOUNT,

            # Logs privados dentro do MCP
            "PLANAPP_LOG_DIR": (
                f"{PLANAPP_MCP_USER_MOUNT}/logs"
            ),

            # Relatórios privados dentro do MCP
            "PLANAPP_REPORT_DIR": (
                f"{PLANAPP_MCP_USER_MOUNT}/reports"
            ),
        },

        restart_policy={
            "Name": "unless-stopped",
        },
    )

    print(
        f"[MCP] criado: {container.name} "
        f"(id={container.short_id})",
        flush=True,
    )

    # ========================================================
    # Conecta o novo MCP à rede do Planner
    # ========================================================

    try:

        print(
            f"[MCP] conectando novo MCP "
            f"{container_name} à rede "
            f"{MCP_PLANNING_NETWORK}",
            flush=True,
        )

        container.connect(MCP_PLANNING_NETWORK)

        print(
            f"[MCP] novo MCP conectado à "
            f"{MCP_PLANNING_NETWORK}",
            flush=True,
        )

    except docker.errors.APIError as exc:

        print(
            f"[MCP] ERRO ao conectar novo MCP "
            f"{container_name} à rede "
            f"{MCP_PLANNING_NETWORK}: {exc}",
            flush=True,
        )

        # ----------------------------------------------------
        # Não deixa um MCP parcialmente configurado.
        # ----------------------------------------------------

        try:
            container.remove(force=True)

            print(
                f"[MCP] container parcialmente configurado "
                f"removido: {container_name}",
                flush=True,
            )

        except Exception as remove_exc:

            print(
                f"[MCP] ERRO ao remover "
                f"{container_name}: {remove_exc}",
                flush=True,
            )

        raise

    # --------------------------------------------------------
    # Exibe redes finais
    # --------------------------------------------------------

    container.reload()

    final_networks = (
        container.attrs
        .get("NetworkSettings", {})
        .get("Networks", {})
    )

    print(
        f"[MCP] redes finais de {container_name}: "
        f"{list(final_networks.keys())}",
        flush=True,
    )


# ============================================================
# Jupyter / PlanApp
# ============================================================

c = get_config()

CISEI_START_NOTEBOOK = "cisei_workspace/notebooks/CISEI_Scenario_Builder.ipynb"


def ensure_user_planapp_dir(spawner):
    """
    Cria o diretório privado do usuário no host.

    Cada usuário recebe:

        /home/ciseiadmin/planapp-users/<escaped_username>/

    que será montado no container Jupyter como:

        /home/jovyan/work/planapp-user/
    """

    username = spawner.user.name
    escaped_username = spawner.escaped_name

    user_host_dir = os.path.join(
        PLANAPP_USERS_BASE,
        escaped_username,
    )

    logs_host_dir = os.path.join(
        user_host_dir,
        "logs",
    )

    reports_host_dir = os.path.join(
        user_host_dir,
        "reports",
    )

    os.makedirs(
        logs_host_dir,
        mode=0o777,
        exist_ok=True,
    )

    os.makedirs(
        reports_host_dir,
        mode=0o777,
        exist_ok=True,
    )

    # O container SingleUser usa jovyan = UID 1000 / GID 100.
    # O processo do JupyterHub roda como root, portanto podemos
    # garantir a posse correta do diretório privado.

    try:

        os.chown(
            user_host_dir,
            1000,
            100,
        )

        os.chown(
            logs_host_dir,
            1000,
            100,
        )

        os.chown(
            reports_host_dir,
            1000,
            100,
        )

    except PermissionError as exc:

        print(
            f"[PLANAPP] aviso: não foi possível ajustar "
            f"ownership de {user_host_dir}: {exc}",
            flush=True,
        )

    print(
        f"[PLANAPP] usuário: {username}",
        flush=True,
    )

    print(
        f"[PLANAPP] diretório privado: "
        f"{user_host_dir}",
        flush=True,
    )

    print(
        f"[PLANAPP] logs: "
        f"{logs_host_dir}",
        flush=True,
    )

    print(
        f"[PLANAPP] reports: "
        f"{reports_host_dir}",
        flush=True,
    )

    return user_host_dir


def pre_spawn_setup(spawner):
    """
    Configura o ambiente do Jupyter antes de iniciar
    o container SingleUser.

    Cada usuário possui um MCP dedicado:

        Jupyter <-> MCP

    e um diretório privado compartilhado entre os dois:

        HOST
          |
          +--> /home/ciseiadmin/planapp-users/<usuario>/
                    |
                    +--> Jupyter
                    |    /home/jovyan/work/planapp-user/
                    |
                    +--> MCP
                         /workspace/planapp-user/

    Conteúdo:

        planapp-user/
          +--> agent_jupyter.ipynb
          +--> logs/
          +--> reports/
    """

    username = spawner.user.name
    escaped_username = spawner.escaped_name

    mcp_name = f"mcp-{escaped_username}"
    mcp_url = f"http://{mcp_name}:8010/mcp"

    print(
        f"[TESTE-HOOK] pre_spawn_setup executado para "
        f"{username}",
        flush=True,
    )

    print(
        f"[MCP] usuário: {username}",
        flush=True,
    )

    print(
        f"[MCP] MCP dedicado: {mcp_name}",
        flush=True,
    )

    print(
        f"[MCP] PLANAPP_MCP_URL={mcp_url}",
        flush=True,
    )

    # --------------------------------------------------------
    # Diretório privado do usuário
    # --------------------------------------------------------

    user_host_dir = ensure_user_planapp_dir(spawner)

    # --------------------------------------------------------
    # Volumes
    #
    # Mantém os volumes atuais e adiciona somente o diretório
    # privado do usuário.
    # --------------------------------------------------------

    spawner.volumes = dict(
        spawner.volumes or {}
    )

    spawner.volumes[user_host_dir] = {
        "bind": PLANAPP_USER_MOUNT,
        "mode": "rw",
    }

    # --------------------------------------------------------
    # Ambiente do Jupyter
    # --------------------------------------------------------

    spawner.environment["CISEI_USERNAME"] = username

    spawner.environment[
        "CISEI_START_NOTEBOOK"
    ] = CISEI_START_NOTEBOOK

    # Identidade do usuário disponível para os agentes
    spawner.environment["PLANAPP_USER_ID"] = username

    # URL dinâmica do MCP dedicado deste usuário
    spawner.environment["PLANAPP_MCP_URL"] = mcp_url

    # Diretório privado do PlanApp no Jupyter
    spawner.environment[
        "PLANAPP_USER_DIR"
    ] = PLANAPP_USER_MOUNT

    # Logs privados no Jupyter
    spawner.environment[
        "PLANAPP_LOG_DIR"
    ] = PLANAPP_LOG_MOUNT

    # Relatórios privados no Jupyter
    spawner.environment[
        "PLANAPP_REPORT_DIR"
    ] = PLANAPP_REPORT_MOUNT

    print(
        f"[PLANAPP] PLANAPP_USER_DIR="
        f"{PLANAPP_USER_MOUNT}",
        flush=True,
    )

    print(
        f"[PLANAPP] PLANAPP_LOG_DIR="
        f"{PLANAPP_LOG_MOUNT}",
        flush=True,
    )

    print(
        f"[PLANAPP] PLANAPP_REPORT_DIR="
        f"{PLANAPP_REPORT_MOUNT}",
        flush=True,
    )

    print(
        f"[PLANAPP] MCP private mount="
        f"{PLANAPP_MCP_USER_MOUNT}",
        flush=True,
    )

    print(
        f"[PLANAPP] MCP private host="
        f"{user_host_dir}",
        flush=True,
    )

    # --------------------------------------------------------
    # Garante o MCP dedicado deste usuário.
    #
    # IMPORTANTE:
    # O MCP recebe exatamente o mesmo diretório host
    # privado que foi montado no Jupyter.
    #
    # Também garante as duas redes necessárias:
    #
    #   features_default
    #   cisei-planning-stack_cisei-internal
    # --------------------------------------------------------

    # MCP desabilitado: singleuser independente do MCP.
    # ensure_user_mcp(spawner, user_host_dir)

    # --------------------------------------------------------
    # Teste isolado do SDK de cenários: somente este usuário
    # não recebe o bind mount do código-fonte planapp-mcp.
    # O volume persistente /home/jovyan/work é preservado.
    # --------------------------------------------------------
    if username == "fernandobusch8@gmail.com":
        spawner.volumes = dict(spawner.volumes or {})
        removed = spawner.volumes.pop(
            "/home/ciseiadmin/planapp-mcp", None
        )
        print(
            f"[SDK-TEST] planapp-mcp bind removido: {removed is not None}",
            flush=True,
        )

    # --------------------------------------------------------
    # Notebook inicial privado
    # --------------------------------------------------------

    spawner.default_url = (
        f"/lab/tree/{CISEI_START_NOTEBOOK}"
    )


c.Spawner.pre_spawn_hook = pre_spawn_setup


# ============================================================
# Inicialização de arquivos do usuário
# ============================================================

c.DockerSpawner.post_start_cmd = (
    "python /opt/cisei/init_user_files.py"
)


# ============================================================
# JupyterHub
# ============================================================

c.JupyterHub.hub_bind_url = "http://0.0.0.0:8081"
c.JupyterHub.hub_connect_url = "http://172.17.0.1:8081"


# ============================================================
# Autenticação
# ============================================================

c.Authenticator.allow_all = True
c.Authenticator.auto_login = True
c.Authenticator.enable_auth_state = True


c.JupyterHub.base_url = "/dev/"
c.JupyterHub.authenticator_class = DevAndCognitoAuthenticator


c.DevAndCognitoAuthenticator.client_id = os.environ["COGNITO_CLIENT_ID"]

c.DevAndCognitoAuthenticator.client_secret = os.environ["COGNITO_CLIENT_SECRET"]

c.DevAndCognitoAuthenticator.oauth_callback_url = (
    "https://hub.ciseiplan.netiswork.pro.br/dev/hub/oauth_callback"
)

c.DevAndCognitoAuthenticator.authorize_url = (
    "https://ciseiplan.netiswork.pro.br/dev/oauth/authorize"
)

c.DevAndCognitoAuthenticator.token_url = (
    "https://ciseiplan.netiswork.pro.br/dev/oauth/token"
)

c.DevAndCognitoAuthenticator.userdata_url = (
    "https://ciseiplan.netiswork.pro.br/dev/oauth/userinfo"
)

c.DevAndCognitoAuthenticator.username_claim = "email"

c.DevAndCognitoAuthenticator.scope = [
    "openid",
    "email",
    "profile",
]


# ============================================================
# DockerSpawner
# ============================================================


# Nova imagem contendo o novo init_user_files.py
c.DockerSpawner.image = "cisei/singleuser:20261202-workspace"

c.DockerSpawner.environment = {
    "OPENAI_API_KEY": os.environ["OPENAI_API_KEY"],
    "OPENROUTER_API_KEY": os.environ["OPENROUTER_API_KEY"],
}

# Rede do container Jupyter.
#
# ATENÇÃO:
# Esta configuração é do Jupyter SingleUser.
# Não é a rede do MCP.
#
# O MCP possui sua própria configuração de redes
# em ensure_user_mcp().
c.DockerSpawner.network_name = "bridge"

# ============================================================
# Rede adicional para todos os Jupyter SingleUsers
# ============================================================


import sys

if "/srv/jupyterhub" not in sys.path:
    sys.path.insert(0, "/srv/jupyterhub")

from sdk_image_manager import ensure_managed_image
from sdk_volume_guard import validate_persistent_mounts


class CISEIDockerSpawner(DockerSpawner):

    async def start(self):

        from sdk_container_manager import (
            prepare_replacement,
            rollback_replacement,
        )

        if self.remove:
            raise RuntimeError(
                "Atualização exige remove=False."
            )

        if self.user_options.get("image"):
            raise RuntimeError(
                "Seleção manual de imagem desabilitada."
            )

        tag, image_id = await ensure_managed_image(self)

        container = await self.get_object()

        if container is None:
            self.image = tag

            self.log.info(
                "[SDK-ACTIVE] Novo single-user: %s", tag
            )

            return await super().start()

        if container["Image"] == image_id:
            self.image = tag

            self.log.info(
                "[SDK-ACTIVE] Single-user atualizado."
            )

            return await super().start()

        transaction = await prepare_replacement(
            self,
            container,
            tag,
            image_id,
        )

        try:
            await self.start_object()

            if self.post_start_cmd:
                await self.post_start_exec()

            ip, port = await self.get_ip_and_port()

        except BaseException:
            await rollback_replacement(
                self, transaction
            )
            raise

        self.log.info(
            "[SDK-ACTIVE] Novo container iniciado. "
            "Backup mantido: %s; volume: %s",
            transaction["backup_name"],
            transaction["volume"],
        )

        return ip, port

    async def start_object(self):
        await super().start_object()

        network = "cisei-planning-stack_cisei-internal"

        container = await self.docker(
            "inspect_container",
            self.container_id,
        )

        connected = container["NetworkSettings"]["Networks"]

        if network not in connected:
            await self.docker(
                "connect_container_to_network",
                self.container_id,
                network,
            )

        self.log.info(
            "[CISEI-NET] %s conectado a %s",
            self.object_name,
            network,
        )

    async def post_start_exec(self):

        execution = await self.docker(
            "exec_create",
            container=self.container_id,
            cmd=self.post_start_cmd,
        )

        exec_id = execution["Id"]

        output = await self.docker(
            "exec_start",
            exec_id,
        )

        if output:
            self.log.info(
                "[CISEI-INIT] %s",
                output.decode("utf-8", errors="replace"),
            )

        result = await self.docker(
            "exec_inspect",
            exec_id,
        )

        if result["ExitCode"] != 0:
            raise RuntimeError(
                "Falha no provisionamento do single-user: "
                f"exit_code={result['ExitCode']}"
            )

        self.log.info(
            "[CISEI-INIT] Provisionamento concluído: %s",
            self.object_name,
        )


c.JupyterHub.spawner_class = CISEIDockerSpawner



c.DockerSpawner.notebook_dir = "/home/jovyan/work"


# ============================================================
# Volumes compartilhados existentes
# ============================================================

c.DockerSpawner.volumes = {
    "jupyterhub-user-{username}": "/home/jovyan/work",
    "/home/ciseiadmin/geodatasets": (
        "/home/jovyan/work/geodatasets"
    ),
    "/home/ciseiadmin/planapp-mcp": (
        "/home/jovyan/work/planapp-mcp"
    ),
    "/home/ciseiadmin/minio/data": "/mnt/minio-data",
    "/mnt/cache": "/mnt/cache",
}


c.DockerSpawner.remove = False


# ============================================================
# Recursos
# ============================================================

c.DockerSpawner.cpu_guarantee = 0.25
c.DockerSpawner.cpu_limit = 1

c.DockerSpawner.mem_guarantee = "2G"
c.DockerSpawner.mem_limit = "8G"


c.DockerSpawner.debug = True


# ============================================================
# URL inicial
#
# Default global.
# pre_spawn_setup define novamente o caminho privado
# para cada usuário.
# ============================================================

c.Spawner.default_url = (
    f"/lab/tree/{CISEI_START_NOTEBOOK}"
)


c.Spawner.cmd = [
    "jupyterhub-singleuser"
]

c.Spawner.start_timeout = 120
c.Spawner.http_timeout = 120

# ============================================================
# Integração VibePlanner AI
# ============================================================
exec(
    compile(
        open(
            "/srv/jupyterhub/jupyterhub_vibeplanner.py",
            encoding="utf-8",
        ).read(),
        "/srv/jupyterhub/jupyterhub_vibeplanner.py",
        "exec",
    )
)


# Persistência do JupyterHub em Docker
c.JupyterHub.db_url = "sqlite:////home/ciseiadmin/jupyterhub.sqlite"
c.JupyterHub.cookie_secret_file = "/home/ciseiadmin/jupyterhub_cookie_secret"

c.DevAndCognitoAuthenticator.logout_redirect_url = "https://ciseiplan.netiswork.pro.br/dev/logout"

# Administrador do JupyterHub DEV
c.Authenticator.admin_users = {
    "fernando.busch@ter.grupomarista.org.br",
}


# Preservar os servidores dos usuarios durante atualizacoes do Hub.
c.JupyterHub.cleanup_servers = False
