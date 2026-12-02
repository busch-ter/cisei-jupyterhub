"""Substituição controlada de containers single-user."""

from uuid import uuid4

from sdk_volume_guard import (
    validate_persistent_mounts,
    compare_container_mounts,
)


async def prepare_replacement(spawner, original, image_tag, image_id):
    """Cria e valida o substituto sem iniciá-lo."""

    if spawner.remove:
        raise RuntimeError(
            "Substituição exige DockerSpawner.remove=False."
        )

    original_id = original["Id"]
    original_name = original["Name"].lstrip("/")
    previous_image = spawner.image

    original = await spawner.docker(
        "inspect_container", original_id
    )

    await validate_persistent_mounts(spawner, original)

    # Verifica também AutoRemove e montagens duplicadas.
    compare_container_mounts(original, original)

    backup_name = (
        original_name + "-sdk-backup-" + uuid4().hex[:12]
    )

    replacement_id = None
    renamed = False

    try:
        await spawner.docker(
            "rename", original_id, backup_name
        )

        renamed = True

        spawner.log.info(
            "[SDK-REPLACE] Original preservado: %s",
            backup_name,
        )

        spawner.image = image_tag

        created = await spawner.create_object()

        replacement_id = created[spawner.object_id_key]

        replacement = await spawner.docker(
            "inspect_container", replacement_id
        )

        if replacement["Image"] != image_id:
            raise RuntimeError(
                "Imagem do substituto diferente da imagem oficial."
            )

        original = await spawner.docker(
            "inspect_container", original_id
        )

        volume = compare_container_mounts(
            original, replacement
        )

        spawner.object_id = replacement_id

        spawner.log.info(
            "[SDK-REPLACE] Montagens verificadas. Volume: %s",
            volume,
        )

        return {
            "original_id": original_id,
            "original_name": original_name,
            "backup_name": backup_name,
            "replacement_id": replacement_id,
            "previous_image": previous_image,
            "volume": volume,
        }

    except BaseException:

        spawner.image = previous_image

        if replacement_id is not None:
            await spawner.docker(
                "remove_container",
                replacement_id,
                v=False,
                force=False,
            )

        if renamed:
            await spawner.docker(
                "rename", original_id, original_name
            )

        spawner.object_id = original_id

        spawner.log.warning(
            "[SDK-ROLLBACK] Container original restaurado."
        )

        raise


async def rollback_replacement(spawner, transaction):
    """Restaura o original sem remover volumes."""

    replacement_id = transaction["replacement_id"]
    original_id = transaction["original_id"]

    replacement = await spawner.docker(
        "inspect_container", replacement_id
    )

    if replacement["State"]["Running"]:
        await spawner.docker(
            "stop", replacement_id, timeout=30
        )

    await spawner.docker(
        "remove_container",
        replacement_id,
        v=False,
        force=False,
    )

    await spawner.docker(
        "rename",
        original_id,
        transaction["original_name"],
    )

    spawner.object_id = original_id
    spawner.image = transaction["previous_image"]

    spawner.log.warning(
        "[SDK-ROLLBACK] Original restaurado. Volume: %s",
        transaction["volume"],
    )


async def commit_replacement(spawner, transaction):
    """Remove exclusivamente o container antigo."""

    original = await spawner.docker(
        "inspect_container",
        transaction["original_id"],
    )

    replacement = await spawner.docker(
        "inspect_container",
        transaction["replacement_id"],
    )

    if original["State"]["Running"]:
        raise RuntimeError(
            "Container original está em execução."
        )

    if not replacement["State"]["Running"]:
        raise RuntimeError(
            "Container substituto não está em execução."
        )

    await spawner.docker(
        "remove_container",
        transaction["original_id"],
        v=False,
        force=False,
    )

    spawner.log.info(
        "[SDK-COMMIT] Substituição concluída. Volume preservado: %s",
        transaction["volume"],
    )
