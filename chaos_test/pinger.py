import logging
from pathlib import Path
from pydantic import BaseModel
from typing import Dict, List

from anyscale.service.models import ServiceState
from ray.serve import Application

from chaos_test.constants import (
    NODE_KILLER_KEY,
    KillOptions,
)
from chaos_test.pinger_deployments import (
    Router,
    Pinger,
    Reaper,
    ReceiverHelmsman,
)

from utilities.anyscale_sdk_utils import (
    build_service_config,
    check_anyscale_credentials,
    deploy_service,
    get_service_status,
    list_active_services,
    terminate_service,
    wait_for_service_state,
)
from utilities.deployment_utils import get_receiver_serve_config


logger = logging.getLogger("ray.serve")


class PingerArgs(BaseModel):
    """The arguments needed to build a Pinger application.
    
    receiver_service_name: The name of the Receiver service.
    receiver_image_uri: The container image of the Receiver service, e.g.
        "anyscale/image/services-pinger:12".
    receiver_compute_config: The name of the Receiver service's compute
        config, optionally with a version, e.g. "receiver-compute:1".
    receiver_gcs_external_storage_config: The GCS FT config for the Receiver.
    pinger_service_name: The name of the Pinger service.
    cloud: The name of the cloud that Pinger and Receiver run in.
    project: The name of the project that Pinger and Receiver run in.
    receiver_qps: The QPS to send to the Receiver application.
    pinger_qps: The QPS to send to the Pinger application.
    kill_interval_s: The seconds between each request to kill a Receiver
        node.
    upgrade_interval_s: The seconds between each request to upgrade the
        Receiver service.
    upgrade_types: The types of upgrades to perform.
    """

    receiver_service_name: str
    receiver_image_uri: str
    receiver_compute_config: str
    receiver_gcs_external_storage_config: Dict
    pinger_service_name: str
    cloud: str
    project: str
    receiver_qps: int
    pinger_qps: int
    kill_interval_s: int
    upgrade_interval_s: int
    upgrade_types: List[str] = ["IN_PLACE", "ROLLOUT", "MAX_SURGE"]


def start_receiver_service(
    receiver_service_name: str,
    receiver_image_uri: str,
    receiver_compute_config: str,
    receiver_gcs_external_storage_config: Dict,
    cloud: str,
    project: str,
):
    """Starts the Receiver service.

    Terminates the existing Receiver service if it's currently running.

    Args:
        receiver_service_name: The name of the Receiver service.
        receiver_image_uri: The container image of the Receiver service.
        receiver_compute_config: The compute config name of the Receiver.
        receiver_gcs_external_storage_config: The GCS FT config for the Receiver.
        cloud: The cloud that the Receiver and Pinger services run in.
        project: The project that the Receiver and Pinger services run in.
    """

    active_receivers = list_active_services(receiver_service_name, cloud, project)

    if len(active_receivers) > 1:
        raise RuntimeError(
            f"Found {len(active_receivers)} services with name "
            f"{receiver_service_name} in project {project}. "
            "Expected only 0 or 1."
        )
    elif len(active_receivers) == 1:
        logger.info("A Receiver service already exists. Terminating it.")
        terminate_service(receiver_service_name, cloud, project)
        wait_for_service_state(
            receiver_service_name, cloud, project, ServiceState.TERMINATED
        )

    logger.info("Starting the Receiver service.")
    service_config = build_service_config(
        name=receiver_service_name,
        serve_config=get_receiver_serve_config(str(Path(__file__).parent)),
        image_uri=receiver_image_uri,
        compute_config=receiver_compute_config,
        gcs_external_storage_config=receiver_gcs_external_storage_config,
        cloud=cloud,
        project=project,
    )
    deploy_service(service_config)

    # Wait for the Receiver service to start running.
    wait_for_service_state(receiver_service_name, cloud, project, ServiceState.RUNNING)
    logger.info(f"The Receiver service {receiver_service_name} has started running.")


def app_builder(args: PingerArgs) -> Application:
    """Builds the Pinger application.

    Starts the Receiver application if it hasn't started already.
    """

    check_anyscale_credentials()

    start_receiver_service(
        receiver_service_name=args.receiver_service_name,
        receiver_image_uri=args.receiver_image_uri,
        receiver_compute_config=args.receiver_compute_config,
        receiver_gcs_external_storage_config=args.receiver_gcs_external_storage_config,
        cloud=args.cloud,
        project=args.project,
    )

    receiver_status = get_service_status(
        args.receiver_service_name, args.cloud, args.project
    )
    receiver_url = receiver_status.query_url
    receiver_bearer_token = receiver_status.query_auth_token

    pinger_status = get_service_status(
        args.pinger_service_name, args.cloud, args.project
    )
    pinger_url = pinger_status.query_url
    pinger_bearer_token = pinger_status.query_auth_token

    receiver_pinger_config = {
        "url": receiver_url,
        "bearer_token": receiver_bearer_token,
        "max_qps": args.receiver_qps,
    }

    self_pinger_config = {
        "url": pinger_url,
        "bearer_token": pinger_bearer_token,
        "max_qps": args.pinger_qps,
    }

    reaper_config = {
        "receiver_url": receiver_url,
        "receiver_bearer_token": receiver_bearer_token,
        "kill_interval_s": args.kill_interval_s,
    }

    helmsman_config = {
        "cloud": args.cloud,
        "project": args.project,
        "receiver_service_name": args.receiver_service_name,
        "receiver_image_uri": args.receiver_image_uri,
        "receiver_compute_config": args.receiver_compute_config,
        "receiver_gcs_external_storage_config": args.receiver_gcs_external_storage_config,
        "receiver_url": receiver_url,
        "receiver_bearer_token": receiver_bearer_token,
        "upgrade_interval_s": args.upgrade_interval_s,
        "upgrade_types": args.upgrade_types,
    }

    app = Router.bind(
        [
            Pinger.options(
                name="receiver_Pinger",
                user_config=receiver_pinger_config,
                ray_actor_options={"num_cpus": 0},
            ).bind(
                target_tag="Receiver", payload={NODE_KILLER_KEY: KillOptions.SPARE}
            ),
            Pinger.options(
                name="self_Pinger",
                user_config=self_pinger_config,
                ray_actor_options={"num_cpus": 0},
            ).bind(target_tag="Pinger", payload=None),
        ],
        Reaper.options(
            user_config=reaper_config, ray_actor_options={"num_cpus": 0}
        ).bind(),
        ReceiverHelmsman.options(
            user_config=helmsman_config, ray_actor_options={"num_cpus": 0}
        ).bind(),
    )

    return app
