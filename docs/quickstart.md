# Run Mirage in five minutes

You need Docker with Compose and a copy of this repository. Run the commands
from the repository root. The example puts Mirage in front of nginx and
publishes the proxy and dashboard on your machine's loopback interface.

## Start the example

Set a dashboard password in your shell. Compose passes it to the dashboard,
which listens on all interfaces inside its container so Docker can publish it
on host loopback.

```sh
export MIRAGE_DASHBOARD_PASSWORD='replace-with-a-strong-password'
docker compose -f examples/docker-compose.yml up -d
curl -fsS http://127.0.0.1:8080/
```

The request should return the nginx welcome page through Mirage.

## Trigger a decoy hit

Read a hidden canary path from the returned HTML and request it through the
same proxy.

```sh
proxy=http://127.0.0.1:8080
canary=$(curl -fsS "$proxy/" | grep -oE '/api/v1/debug/[0-9a-f]+/config' | head -n 1)
if [ -n "$canary" ]; then
    curl -fsS "$proxy$canary"
else
    printf '%s\n' 'No hidden endpoint was found in the response.' >&2
fi
```

Mirage answers the canary request and records an alert. Open the dashboard and
sign in with any username and the password you set. The request should appear
under **Decoy hits**. Click the source's address to see everything it requested, in order. [Open the local dashboard](http://127.0.0.1:8090/)

## Put your app behind Mirage

Replace the example `app` service with your own, or set `MIRAGE_UPSTREAM` in the
`mirage` service to an origin URL the container can reach. Use the app's
container port when it runs on the Compose network. Keep the origin private and
route client traffic through Mirage. For HTTPS, terminate TLS at your existing
load balancer or reverse proxy in front of Mirage.

For an initial rollout, copy `mirage.example.toml` to `mirage.toml`, set
`mode = "observe"`, then recreate the proxy with the custom config mounted.

```sh
export MIRAGE_CONFIG_FILE="$PWD/mirage.toml"
docker compose -f examples/docker-compose.yml up -d --force-recreate mirage
```

After reviewing traffic, set `mode = "deceive"` and narrow `include_paths` to the
routes you want to test. Recreate the proxy again to load those settings.

To stop the example, run `docker compose -f examples/docker-compose.yml down`.
The named volume retains the logs and canaries.

[Configuration reference](configuration.md) · [Limitations](limitations.md)
