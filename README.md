# Runit vs. Supervisord for Deliberate Multi-Process Docker Containers

Docker's usual advice is right: a container should have one concern. In
production, that often means one long-running service per container and an
orchestrator connecting the pieces.

But "one concern" is not always "one PID." Development images, CI fixtures, demo
appliances, migration containers, workshop environments, and legacy harnesses
often need several tightly coupled OS processes inside one container. Docker's
own documentation recognizes this exception: its best-practices guide calls one
process per container a rule of thumb rather than an absolute rule, and its
multi-process container guide documents wrapper scripts, job control, and
process managers such as Supervisor.

This repository compares the common Supervisor, usually run as `supervisord`,
answer with `runit`. The
argument is narrow: when a multi-process container is intentional and the goal is
simple local supervision, `runit` fits the container model better than
Supervisor. It is not a claim that every container should contain multiple
processes, or that runit replaces every init, supervisor, or orchestration tool.

## What Was Compared

Both images run the same three foreground services:

- `web`: a tiny HTTP health service
- `worker`: a heartbeat process
- `ticker`: a slower heartbeat process

The runit image keeps each service in its own service directory under
`/etc/service`. The Supervisor image keeps the same process list in one
`supervisord.conf`.

For a quick local check, the repository provides:

```sh
make build
make smoke
make benchmark
```

## Benchmark Result

Measured locally on 2026-07-01, using Docker Engine 28.5.1 on WSL2 Linux. Five
iterations were run against comparable Debian bookworm-slim images.

| manager | image MiB | start ms | cgroup MiB | proc RSS MiB | proc count | restart ms | stop ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| runit | 42.1 | 352.0 | 29.5 | 69.7 | 9.0 | 162.9 | 716.3 |
| supervisord | 43.5 | 1531.0 | 49.2 | 95.2 | 5.0 | 1201.0 | 1480.0 |

The exact numbers are host-dependent. The important part is the shape of the
result under the same workload: runit used less memory, reached readiness faster,
restarted the killed child faster, and stopped faster. Supervisor had fewer
processes because it is one Python control daemon; runit had more processes
because it uses one tiny `runsv` supervisor per service. In this workload,
runit's extra supervisors were still cheaper than Supervisor's heavier manager.

The resource difference is not surprising. Supervisor is a Python process-control
server. Even without enabling the web UI, the daemon still carries the Python
runtime, configuration machinery, process state machine, child log handling, a
control socket, and XML-RPC-oriented control model. That design is useful when
Supervisor itself is the operator interface.

runit's steady-state work is smaller. `runsvdir` watches a service directory,
and each `runsv` watches one child. The supervisors are small native processes
with little policy. They do not parse a central process graph, expose a rich
remote-control API, or maintain the same kind of process-control server around
the children. The benchmark reflects that difference in design, not just an
implementation accident.

## Design Philosophy

### Docker: one concern, not necessarily one PID

Docker's philosophy is compositional. A container should have a clear boundary,
a clear lifecycle, and a clear reason to exist. Splitting unrelated services is
still the right default because it keeps scaling, deployment, ownership,
credentials, logs, and resource limits clean.

The useful interpretation is "one concern per container," not "one process at
any cost." A test appliance or development fixture can be one concern even when
it needs several cooperating helper processes.

### runit: supervision as a small primitive

runit comes from the daemontools style of service supervision. Its core model is
small and explicit:

- a service is a directory
- the service command is an executable `run` file
- the service runs in the foreground
- `runsv` supervises that one service
- `runsvdir` watches a directory of services

That design makes supervision feel like filesystem structure plus process
state. The unit of change is not a central configuration document; it is a
service directory. The default policy is also simple: the service should be up,
and if it exits, it should come back.

This is why runit feels natural in a container. A container is already a small
process environment. runit adds the least amount of machinery needed to keep
several foreground children alive.

### Supervisor: process control as a service

Supervisor is designed as a client/server process-control system. Its strengths
come from that design: `supervisorctl`, process states, groups, priorities,
event listeners, XML-RPC integration, and an optional web interface.

That is a good fit when humans or external systems need to operate a group of
processes through Supervisor. It is less minimal when Docker is already the
outer control plane and the container only needs local child supervision.

Supervisor's philosophy is not wrong; it is broader. For many convenience
containers, the broader control plane is more than the problem requires.

## Why Runit Is a Better Default Here

runit keeps each process honest. Every child has a small executable service
definition, runs in the foreground, and is supervised directly. There is no
daemonization ritual, PID file convention, or central INI file that has to
describe the whole process world.

That matters in a container because the outer runtime already provides the main
operational interface: build the image, start the container, stream logs, stop
the container, replace the container. Inside that boundary, the process manager
should be boring.

Supervisor is attractive because it is familiar and Docker's docs show it. But
familiarity is not the same as fit. If the only requirement is "start these few
foreground helpers, restart them if they die, and stop them cleanly," runit's
service-directory model is simpler and lighter.

Logging follows the same pattern. Both examples write child output to
stdout/stderr so `docker logs` works. runit does not need much ceremony for
that. Supervisor can do it too, but the configuration has to opt into
Docker-style stdout logging for each program.

There is one practical container detail: `runsvdir` is a service-directory
monitor, not a complete Docker PID 1 policy. This repository uses a small shell
entrypoint to translate Docker stop signals into `sv down` and `sv exit`. That
keeps shutdown explicit while still leaving supervision to runit.

That custom Bash-style shell entrypoint is not a rejection of runit. It is the
boundary between Docker's container lifecycle and runit's service lifecycle.
Docker sends the stop signal to PID 1; the entrypoint turns that container event
into runit service commands.

## Other Reasonable Tools

The main comparison here is runit versus Supervisor because Supervisor is the
tool most often suggested in Docker articles and even appears in Docker's own
multi-process container documentation. It is not the only option.

Plain Bash can be enough for very small cases. Docker's documentation shows
wrapper scripts and Bash job control. That is fine when the lifecycle is simple:
start two things, wait for one, exit. It becomes fragile when each child needs
independent restart, status, shutdown, and readable failure behavior.

`dumb-init` and `tini` solve a different problem. They are tiny init processes
for signal forwarding and zombie reaping. They are excellent when one main
process spawns children, but they are not multi-service supervisors. They do not
give each service a restart policy or service-level control.

`systemd` is powerful, familiar, and good at managing a real machine. In a
container, it usually brings more assumptions than this case needs: cgroups,
unit management, journal integration, and a broader boot environment. Sometimes
that is exactly what an image wants. For a small convenience container with a few
foreground helpers, it is usually too much.

There are also serious supervision stacks such as s6 and s6-overlay. They are
worth considering, especially for images that need a more complete init and
supervision framework. This repository focuses on runit because its model is
easy to explain, easy to inspect, and directly comparable with the common
Supervisor recommendation.

## The GitLab Case

GitLab is a useful real-world counterexample to the idea that a serious
container-like distribution must be one process all the way down. GitLab's
Omnibus package follows a batteries-included model: it ships the application and
the supporting services needed for a working GitLab instance. The official
[GitLab Docker documentation](https://docs.gitlab.com/install/docker/) describes
the image as containing the necessary services in a single container.

Omnibus GitLab uses runit for service management and supervision. Its
[architecture documentation](https://docs.gitlab.com/omnibus/development/architecture/)
says GitLab services are software processes run using the runit init/supervisor,
with `gitlab-ctl` used to check status, start, stop, and restart them.

That does not mean every application should copy GitLab's packaging model.
GitLab is large, integrated software with a long history and many bundled
components. But it is a useful case of "it can be": multiple tightly related
processes can be intentionally distributed as one operational unit, and runit
can be a credible supervision choice for that shape.

## When Supervisor Is Still the Right Choice

Use Supervisor when you want a process-control application, not just a
supervisor. It is the better tool when you need `supervisorctl`, XML-RPC, a web
status page, event listeners, process groups, priorities, or delegated
start/stop/restart controls.

Those features are real. They are also the reason Supervisor can feel large for
a small Docker convenience image.

## When Not To Use This Pattern

Do not merge unrelated production services into one image just because a process
manager makes it possible. Split services when they have different deployment
lifecycles, scaling needs, data volumes, credentials, resource limits, network
exposure, or owners.

Use a multi-process container when the processes are intentionally coupled: CI
fixtures, local development stacks, demos, workshops, legacy applications, and
short migration phases are reasonable examples.

## Conclusion

For production architecture, keep Docker's one-concern philosophy. Split
unrelated services.

For deliberate multi-process containers, do not automatically reach for
Supervisor just because many articles do. Also do not assume plain Bash,
`dumb-init`, `tini`, `systemd`, s6, and runit are interchangeable. They solve
different parts of the lifecycle problem.

Supervisor is a capable process-control system, but that is more than many
convenience containers need.

runit is closer to the shape of the problem: small service supervisors,
foreground processes, service directories, direct restart behavior, and minimal
policy. In this repository's benchmark it was also lighter and faster across the
measured container lifecycle.

If the container intentionally contains several tightly coupled helper processes
and does not need Supervisor's control-plane features, use runit first.
