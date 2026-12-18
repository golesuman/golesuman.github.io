---
title: "The first 60 seconds of a slow Linux server"
date: 2026-12-18
summary: "A queue-first triage sequence for \"the server is slow\": what to run first, how to read each signal, and the traps that fool people under pressure."
tags: [linux, sre, troubleshooting]
draft: false
---

"The server is slow" is not a diagnosis. Before typing a command, I ask two things: who is affected (everyone or one endpoint?), and what changed (a deploy, a traffic spike, a backup, a certificate expiring?). That 30-second conversation usually narrows the search more than the first command does.

Then I treat it as a queue problem. **Slow means something is queueing.** Latency is queue time plus service time, so the job is to find which queue is filling up.

## The 60-second triage

Run these in order and read them together:

```bash
uptime                 # load avg 1/5/15 vs nproc
nproc
free -h                # read "available", not "free"
df -h; df -i           # space and inodes
vmstat 1 5             # r b si so us sy id wa st
dmesg -T | tail -40    # OOM killer, IO errors, NIC errors
```

| What you see | Likely queue | Next command |
|---|---|---|
| `r` > cores, `us`+`sy` high | CPU run-queue | `ps aux --sort=-%cpu` · `mpstat -P ALL 1` |
| `b` > 0, `wa` high, `aqu-sz` high | Blocked on disk/IO | `iostat -xz 1 3` · `pidstat -d 1 3` |
| `si`/`so` > 0, available memory low | Memory pressure / swap | `ps aux --sort=-%mem` · `cat /proc/pressure/memory` |
| `st` > 0 | Hypervisor steal | provider CPU metrics |
| load high, `r` low, `b` > 0, IO quiet | D-state (NFS hang, stuck disk) | `ps -eo pid,stat,comm` and look for `D` |
| listener `Send-Q` full, retransmits | Network backlog | `ss -lnt` · `ss -ti` |
| everything idle | App or dependency layer | traces, `strace -c -p PID`, DNS, DB pool |

If all resources look idle, the queue is higher up the stack — a connection pool, a lock, GC, DNS, or a downstream dependency. That is where "slow server" usually lives.

## Inside a container, `top` lies

A container's `top` shows host CPU, not your limits. Read the cgroup files and pressure stall information instead:

```bash
cat /sys/fs/cgroup/cpu.stat        # nr_throttled, throttled_usec
cat /sys/fs/cgroup/memory.events   # oom, oom_kill
cat /proc/pressure/{cpu,io,memory} # PSI: avg10 = % time stalled
```

PSI is the clearest signal: it tells you whether tasks are actually stalled on a resource, rather than just how busy it is.

## Traps worth memorizing

- **Low `free` memory is normal** — it is page cache. Read *available*.
- **Load average counts D-state tasks**, not just runnable ones. High load with idle CPU means IO.
- **`%util` at 100% is not automatically saturation** — NVMe handles parallel IO. Trust `await` and `aqu-sz`.
- **High CPU is not the same as slow.** Slow means latency, not utilization.
- **`iostat`'s first sample is since boot.** Always take at least two intervals.
- **One slow endpoint is not a slow server.** Check the dependency and the request path first.

## In an incident, mitigate before you diagnose

Preserve evidence first (`top -b -n1`, `vmstat 5 3`, recent logs), then relieve pressure — roll back the deploy, drain or scale out, restart the leaky service — and only then root-cause with the snapshot in hand. Finally, add the symptom-based alert or dashboard panel that would have caught it earlier.

The whole sequence fits on one page. The point is not to run every command; it is to always know which queue you are looking at before you touch anything.
