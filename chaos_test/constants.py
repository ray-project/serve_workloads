from enum import Enum

NODE_KILLER_KEY = "kill_node"
DISK_LEAKER_KEY = "disk_leaker"


class KillOptions(str, Enum):
    RAY_STOP = "ray_stop"
    NODE_HALT = "node_halt"
    SPARE = "spare"

    @classmethod
    def kill_types(cls):
        """Returns a list of enum options that kill a node."""
        return [cls.RAY_STOP, cls.NODE_HALT]


class ServiceStatus(str, Enum):
    ROLLOUT_INITIATED = "Rollout initiated"
    ROLLBACK_INITIATED = "Rollback initiated"
    ROLLOUT_UPDATED = "Rollout updated"
    CREATE_INITIATED = "Create initiated"
    RESTART_INITIATED = "Restart initiated"
    TERMINATE_INITIATED = "Terminate initiated"
    UPDATE_INITIATED = "Update initiated"
    RUNNING = "Running"
    UNHEALTHY = "Unhealthy"
    SYSTEM_FAILURE = "System failure"
    STARTING = "Starting"
    TERMINATED = "Terminated"
    TERMINATING = "Terminating"
    UPDATING = "Updating"
    ROLLING_OUT = "Rolling out"
    ROLLINGBACK = "Rolling back"


# anyscale.service.ServiceState values for a service that hasn't been
# terminated. The legacy SDK's USER_ERROR_FAILURE has no equivalent there.
ACTIVE_SERVICE_STATES = [
    "RUNNING",
    "UNHEALTHY",
    "SYSTEM_FAILURE",
    "STARTING",
    "UPDATING",
    "ROLLING_OUT",
    "ROLLING_BACK",
]


PINGER_CONFIG_FILENAME = "pinger_config.yaml"
RECEIVER_CONFIG_FILENAME = "receiver_config.yaml"
