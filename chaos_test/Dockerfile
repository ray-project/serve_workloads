# Dockerfile for Pinger service
FROM anyscale/ray:2.60.1-py311

# Don't pin aiohttp: Ray's dashboard needs the aiohttp version the base image
# ships, and an older pin breaks `ray start`.
RUN pip install aiohttp-retry==2.8.3

# Fail the build, not the service rollout, if a Ray dependency got overridden.
RUN python -c "import ray.dashboard.optional_deps"
