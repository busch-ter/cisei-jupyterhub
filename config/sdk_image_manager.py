"""Gerenciamento centralizado das imagens dos single-users."""

import asyncio
import hashlib
import io
import tarfile

from pathlib import Path

from docker.errors import ImageNotFound


ROOT = Path("/opt/cisei/wheels")

BASE_IMAGE = (
    "cisei/singleuser:20261202-workspace"
)

IMAGE_REPOSITORY = "cisei/singleuser"

BUILD_LOCK = asyncio.Lock()

CONTROL_FILES = (
    "versions.json",
    "requirements-sdk.txt",
    "constraints.txt",
    "update_user_sdks.py",
)


def build_context(base_id):

    files = [
        ROOT / name
        for name in CONTROL_FILES
    ]

    files.extend(sorted(ROOT.glob("*.whl")))

    digest = hashlib.sha256()
    digest.update(base_id.encode())

    dockerfile = f"""
FROM {BASE_IMAGE}

USER root

COPY wheels/ /tmp/cisei-sdk-update/

RUN /opt/conda/bin/python \
    /tmp/cisei-sdk-update/update_user_sdks.py \
    && rm -rf /tmp/cisei-sdk-update

USER jovyan
""".strip().encode()

    digest.update(dockerfile)

    buffer = io.BytesIO()

    with tarfile.open(fileobj=buffer, mode="w") as archive:

        info = tarfile.TarInfo("Dockerfile")
        info.size = len(dockerfile)

        archive.addfile(info, io.BytesIO(dockerfile))

        for path in files:

            data = path.read_bytes()

            digest.update(path.name.encode())
            digest.update(data)

            info = tarfile.TarInfo(
                f"wheels/{path.name}"
            )
            info.size = len(data)
            info.mode = 0o644

            archive.addfile(info, io.BytesIO(data))

    tag = (
        f"{IMAGE_REPOSITORY}:"
        f"sdk-managed-{digest.hexdigest()[:24]}"
    )

    return tag, buffer.getvalue()


def ensure_image_sync(client, log):

    base = client.inspect_image(BASE_IMAGE)

    tag, context = build_context(base["Id"])

    try:
        image = client.inspect_image(tag)

        log.info(
            "[SDK-IMAGE] Reutilizando imagem %s",
            tag,
        )

        return tag, image["Id"]

    except ImageNotFound:
        pass

    log.info(
        "[SDK-IMAGE] Construindo imagem %s",
        tag,
    )

    for event in client.build(
        fileobj=io.BytesIO(context),
        custom_context=True,
        tag=tag,
        rm=True,
        forcerm=True,
        pull=False,
        network_mode="none",
        decode=True,
    ):

        if event.get("error"):
            raise RuntimeError(event["error"])

        if event.get("stream"):
            log.info(
                "[SDK-IMAGE] %s",
                event["stream"].strip(),
            )

    image = client.inspect_image(tag)

    log.info(
        "[SDK-IMAGE] Imagem preparada: %s",
        tag,
    )

    return tag, image["Id"]


async def ensure_managed_image(spawner):

    async with BUILD_LOCK:

        return await asyncio.to_thread(
            ensure_image_sync,
            spawner.client,
            spawner.log,
        )
