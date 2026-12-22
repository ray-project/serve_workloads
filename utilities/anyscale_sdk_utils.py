"""All calls into the Anyscale SDK go through this module.

Serve pickles deployment classes by value. If a deployment's methods reference
the `anyscale` package directly, Ray's cloudpickle tries to pickle submodules
like `anyscale.cloud`, which is a custom module object that can't be pickled.
Functions in this importable module are pickled by reference instead, so
deployments should call these helpers rather than `anyscale.service.*`.
"""

import os
from typing import Any, Dict, List, Optional

import anyscale
from anyscale.service.models import ServiceConfig, ServiceState, ServiceStatus

from chaos_test.constants import ACTIVE_SERVICE_STATES


CREDENTIAL_ENV_VARS = ("ANYSCALE_HOST", "ANYSCALE_CLI_TOKEN")

# The legacy SDK's RayGCSExternalStorageConfig used different key names than
# anyscale.service's. Translate them so existing Pinger configs keep working.
LEGACY_GCS_CONFIG_KEYS = {
    "enable": "enabled",
    "redis_certificate_path": "certificate_path",
}


def check_anyscale_credentials():
    """Checks that the env vars the Anyscale SDK authenticates with are set.

    The anyscale.service SDK reads ANYSCALE_HOST and ANYSCALE_CLI_TOKEN from
    the environment. Failing here gives a clearer error than the SDK's own
    authentication failure.
    """

    missing = [var for var in CREDENTIAL_ENV_VARS if not os.environ.get(var)]
    if missing:
        raise RuntimeError(
            f"These env vars must be set to call the Anyscale SDK: {missing}."
        )


def get_service_status(service_name: str, cloud: str, project: str) -> ServiceStatus:
    """Gets the status of a service, including its query URL and auth token."""

    return anyscale.service.status(name=service_name, cloud=cloud, project=project)


def list_active_services(service_name: str, cloud: str, project: str) -> List[ServiceStatus]:
    """Lists the active services that have exactly this name."""

    services = anyscale.service.list(
        name=service_name,
        cloud=cloud,
        project=project,
        state_filter=ACTIVE_SERVICE_STATES,
    )
    # Keep only exact name matches, so a similarly named service can't match.
    return [service for service in services if service.name == service_name]


def deploy_service(
    config: ServiceConfig,
    *,
    in_place: bool = False,
    max_surge_percent: Optional[int] = None,
) -> str:
    """Deploys a service, or upgrades it if it already exists."""

    return anyscale.service.deploy(
        config, in_place=in_place, max_surge_percent=max_surge_percent
    )


def terminate_service(service_name: str, cloud: str, project: str) -> str:
    """Terminates a service."""

    return anyscale.service.terminate(name=service_name, cloud=cloud, project=project)


def wait_for_service_state(
    service_name: str,
    cloud: str,
    project: str,
    state: ServiceState,
    timeout_s: float = 1200,
):
    """Waits for a service to reach a state. Raises TimeoutError if it doesn't."""

    anyscale.service.wait(
        name=service_name,
        cloud=cloud,
        project=project,
        state=state,
        timeout_s=timeout_s,
    )


def normalize_gcs_external_storage_config(
    config: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Converts a legacy-SDK GCS external storage config to the new key names."""

    if not config:
        return None
    return {LEGACY_GCS_CONFIG_KEYS.get(key, key): value for key, value in config.items()}


def build_service_config(
    *,
    name: str,
    serve_config: Dict[str, Any],
    image_uri: str,
    compute_config: str,
    gcs_external_storage_config: Optional[Dict[str, Any]],
    cloud: str,
    project: str,
) -> ServiceConfig:
    """Builds an anyscale.service config from a Ray Serve config file's contents.

    Args:
        name: The name of the service.
        serve_config: A Ray Serve config, with the "applications" list and
            optionally "proxy_location" and "http_options".
        image_uri: The container image to run, e.g.
            "anyscale/image/services-pinger:12".
        compute_config: The compute config's name, optionally with a version,
            e.g. "my-compute-config:1".
        gcs_external_storage_config: The GCS fault tolerance config.
        cloud: The name of the cloud to run the service in.
        project: The name of the project to run the service in.
    """

    return ServiceConfig(
        name=name,
        image_uri=image_uri,
        compute_config=compute_config,
        applications=serve_config["applications"],
        proxy_location=serve_config.get("proxy_location"),
        http_options=serve_config.get("http_options"),
        ray_gcs_external_storage_config=normalize_gcs_external_storage_config(
            gcs_external_storage_config
        ),
        cloud=cloud,
        project=project,
    )
