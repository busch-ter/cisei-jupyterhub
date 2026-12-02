"""Proteção das montagens durante atualização de single-users."""

import os


WORKSPACE_TARGET = "/home/jovyan/work"


async def validate_persistent_mounts(spawner, container):

    if container.get("State", {}).get("Running"):
        raise RuntimeError(
            "Substituição bloqueada: container em execução."
        )

    expected = {}

    for source, spec in spawner.volume_binds.items():
        target = spec["bind"]
        mode = spec.get("mode", "rw")

        expected[target] = {
            "type": "bind" if os.path.isabs(source) else "volume",
            "source": source,
            "rw": "ro" not in mode.split(","),
        }

    for mount in spawner.mount_binds:
        target = mount["Target"]

        if target in expected:
            raise RuntimeError(
                f"Montagem duplicada: {target}"
            )

        expected[target] = {
            "type": mount["Type"],
            "source": mount["Source"],
            "rw": not mount.get("ReadOnly", False),
        }

    actual = {}

    for mount in container.get("Mounts", []):
        target = mount["Destination"]
        mount_type = mount["Type"]

        if mount_type not in ("volume", "bind"):
            raise RuntimeError(
                f"Montagem não suportada: {target}"
            )

        actual[target] = {
            "type": mount_type,
            "source": (
                mount["Name"]
                if mount_type == "volume"
                else mount["Source"]
            ),
            "rw": mount["RW"],
        }

    workspace = actual.get(WORKSPACE_TARGET)

    if not workspace or workspace["type"] != "volume":
        raise RuntimeError(
            "Volume persistente do usuário não identificado."
        )

    if workspace != expected.get(WORKSPACE_TARGET):
        raise RuntimeError(
            "Divergência no volume persistente do usuário."
        )

    additional = set(expected) - set(actual)

    if additional:
        raise RuntimeError(
            "Montagens adicionais não autorizadas: "
            + ", ".join(sorted(additional))
        )

    for target, original in actual.items():

        planned = expected.get(target)

        if planned != original:
            raise RuntimeError(
                f"Divergência de montagem em {target}: "
                f"original={original}, prevista={planned}"
            )

        if original["type"] == "volume":
            await spawner.docker(
                "inspect_volume", original["source"]
            )

    spawner.log.info(
        "[SDK-GUARD] Volume protegido: %s",
        workspace["source"],
    )

    return workspace["source"]


def persistent_mount_signature(container):
    """Identifica as montagens reais de um container."""

    mounts = {}

    for mount in container.get("Mounts", []):
        target = mount["Destination"]
        kind = mount["Type"]

        if target in mounts:
            raise RuntimeError(
                f"Montagem duplicada: {target}"
            )

        if kind not in ("volume", "bind"):
            raise RuntimeError(
                f"Tipo de montagem não suportado: {kind}"
            )

        mounts[target] = {
            "type": kind,
            "name": mount.get("Name"),
            "source": mount["Source"],
            "driver": mount.get("Driver"),
            "rw": mount["RW"],
            "mode": mount.get("Mode"),
            "propagation": mount.get("Propagation"),
        }

    workspace = mounts.get(WORKSPACE_TARGET)

    if not workspace or workspace["type"] != "volume":
        raise RuntimeError(
            "Volume persistente do usuário não identificado."
        )

    return mounts


def compare_container_mounts(original, replacement):
    """Bloqueia substituições com divergências nas montagens."""

    for container in (original, replacement):

        if container.get("State", {}).get("Running"):
            raise RuntimeError(
                "Comparação exige containers parados."
            )

        if container.get("HostConfig", {}).get("AutoRemove"):
            raise RuntimeError(
                "Container com AutoRemove habilitado."
            )

    old = persistent_mount_signature(original)
    new = persistent_mount_signature(replacement)

    if old != new:
        differences = []

        for target in sorted(set(old) | set(new)):
            if old.get(target) != new.get(target):
                differences.append(
                    f"{target}: "
                    f"original={old.get(target)}; "
                    f"novo={new.get(target)}"
                )

        raise RuntimeError(
            "Substituição bloqueada. "
            "Divergências nas montagens: "
            + "; ".join(differences)
        )

    return old[WORKSPACE_TARGET]["name"]
