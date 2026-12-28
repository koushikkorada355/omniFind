"""
FCFS (First-Come-First-Served) scheduler demo for OmniFind AI task orchestration.

This mirrors the staged GitHub Agent implementation — tasks are executed in arrival order,
no preemption. Used here to schedule GitHub operations (indexing, issue creation, etc.)
deterministically for the verification stage.

Usage:
  python workspace/github_agent_docs/fcfs_scheduler.py
"""

from dataclasses import dataclass


@dataclass
class Task:
    name: str
    arrival: int   # arrival time
    burst: int     # duration


def fcfs(tasks: list[Task]) -> list[dict]:
    """Return schedule with waiting/turnaround times, FCFS by arrival then input order."""
    ordered = sorted(tasks, key=lambda t: t.arrival)
    time = 0
    out = []
    for t in ordered:
        start = max(time, t.arrival)
        wait = start - t.arrival
        finish = start + t.burst
        turnaround = finish - t.arrival
        out.append({"name": t.name, "arrival": t.arrival, "burst": t.burst,
                    "start": start, "finish": finish, "wait": wait, "turnaround": turnaround})
        time = finish
    return out


if __name__ == "__main__":
    demo = [
        Task("Stage1 Auth/MCP", arrival=0, burst=2),
        Task("Stage2 Specialists", arrival=1, burst=4),
        Task("Stage3 Orchestration", arrival=2, burst=2),
        Task("Stage4 Safety", arrival=3, burst=1),
        Task("Stage5 Verification", arrival=4, burst=3),
    ]
    schedule = fcfs(demo)
    print(f"{'Task':<22} {'Arr':>3} {'Burst':>5} {'Start':>5} {'Finish':>6} {'Wait':>4} {'TAT':>3}")
    for r in schedule:
        print(f"{r['name']:<22} {r['arrival']:>3} {r['burst']:>5} {r['start']:>5} {r['finish']:>6} {r['wait']:>4} {r['turnaround']:>3}")
    avg_wait = sum(r["wait"] for r in schedule) / len(schedule)
    avg_tat = sum(r["turnaround"] for r in schedule) / len(schedule)
    print(f"\nAvg waiting time: {avg_wait:.2f}, Avg turnaround: {avg_tat:.2f}")
