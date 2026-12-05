#!/usr/bin/env python3
"""Sum token usage from local Claude Code logs (plus ~/.codex/sessions if that folder exists) into tokens.json.

  python scripts/scan_tokens.py          write data/tokens.json + data/usage-shape.json locally (git-ignored on main)
  python scripts/scan_tokens.py --push   commit them to the `card` branch through a worktree at .card/ and push (retry once);
                                         errors go to logs/token-sync.log
The data is committed to `card`, never to main: GitHub only counts commits on the default branch as contributions, so
these scheduled commits can no longer keep the profile streak alive on their own (they did from Oct 16 to Dec 2026).
Only aggregates are written; "since" is the earliest log timestamp found.
"""
import datetime, glob, json, os, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOME = os.path.expanduser("~")
TOKENS = ROOT / "data" / "tokens.json"
SHAPE = ROOT / "data" / "usage-shape.json"
LOG = ROOT / "logs" / "token-sync.log"
CARD = ROOT / ".card"   # git worktree of the `card` branch
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IDENTITY = ["-c", "user.name=Pneu", "-c", "user.email=238723547+pne-u@users.noreply.github.com"]  # GitHub noreply address, never a personal one


def log(msg):
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().astimezone():%Y-%m-%d %H:%M:%S%z} {msg}\n")


def jsonl(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                pass


def family(model):
    m = re.match(r"claude-([a-z]+)-", (model or "").lower())  # claude-opus-5-5 -> Opus; <synthetic> etc. -> Other
    return m.group(1).capitalize() if m else "Other"


def claude():
    seen, first = {}, "9999"  # streaming writes the same message repeatedly: one entry per message id + request id
    for p in glob.glob(os.path.join(HOME, ".claude", "projects", "**", "*.jsonl"), recursive=True):
        for d in jsonl(p):
            m = d.get("message")
            if not isinstance(m, dict) or not isinstance(m.get("usage"), dict):
                continue
            u, ts = m["usage"], (d.get("timestamp") or "")[:10]
            if ts:
                first = min(first, ts)
            seen[(m.get("id"), d.get("requestId"), d.get("uuid") if not m.get("id") else None)] = (family(m.get("model")), sum(
                u.get(k, 0) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")),
                d.get("timestamp") or "")
    fams = {}
    for fam, tok, _ in seen.values():
        fams[fam] = fams.get(fam, 0) + tok
    return fams, first, [(ts, tok) for _, tok, ts in seen.values()]


def codex():
    total, first = 0, "9999"
    for p in glob.glob(os.path.join(HOME, ".codex", "sessions", "**", "*.jsonl"), recursive=True):
        last = 0  # token_count events are cumulative per session: keep the last
        for d in jsonl(p):
            ts = (d.get("timestamp") or "")[:10]
            if ts:
                first = min(first, ts)
            pl = d.get("payload") or {}
            if pl.get("type") == "token_count":
                last = ((pl.get("info") or {}).get("total_token_usage") or {}).get("total_tokens", last) or last
        total += last
    return total, first


def top_models(fams):
    """Top 4 families by tokens, the rest summed into Other; the values add up to the total."""
    ranked = sorted(((k, v) for k, v in fams.items() if v and k != "Other"), key=lambda kv: -kv[1])
    top = dict(ranked[:4])
    other = sum(fams.values()) - sum(top.values())
    return {**top, **({"Other": other} if other else {})}


def et(dt):
    """UTC datetime -> US Eastern wall clock (own DST rule, no tz database)."""
    def nth_sunday(month, nth, hour):
        d = datetime.datetime(dt.year, month, 1, hour, tzinfo=datetime.timezone.utc)
        return d + datetime.timedelta(days=(6 - d.weekday()) % 7 + 7 * (nth - 1))
    dst = nth_sunday(3, 2, 7) <= dt < nth_sunday(11, 1, 6)
    return dt + datetime.timedelta(hours=-4 if dst else -5)


def usage_shape(msgs, now=None):
    """Tokens per ET day for the last 14 days; message counts per ET hour and per weekday (Mon..Sun) over 30 days.
    msgs: the deduped (timestamp, tokens) pairs of the Claude scan."""
    today = et(now or datetime.datetime.now(datetime.timezone.utc)).date()
    days = {today - datetime.timedelta(days=i): 0 for i in range(13, -1, -1)}
    hours, weekdays = [0] * 24, [0] * 7
    for ts, tok in msgs:
        try:
            local = et(datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")))
        except ValueError:
            continue
        if local.date() in days:
            days[local.date()] += tok
        if 0 <= (today - local.date()).days < 30:
            hours[local.hour] += 1
            weekdays[local.weekday()] += 1
    return {"today": str(today), "days": [{"date": str(k), "tokens": v} for k, v in days.items()], "hours": hours, "weekdays": weekdays}


def compute():
    fams, c_first, msgs = claude()
    x, x_first = codex() if os.path.isdir(os.path.join(HOME, ".codex", "sessions")) else (0, "9999")
    c = sum(fams.values())
    if x:
        fams["Codex"] = x
    return {"total": c + x, "claude": c, "codex": x, "since": min(c_first, x_first), "models": top_models(fams)}, usage_shape(msgs)


def git(*args, cwd=ROOT):
    done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8",
                          creationflags=NO_WINDOW, timeout=120)
    if done.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {(done.stderr or done.stdout).strip()[:300]}")
    return done.stdout.strip()


def write(out, path=TOKENS):
    new = json.dumps(out, indent=1) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == new:
        return False
    path.write_text(new, encoding="utf-8", newline="\n")
    return True


def card_worktree():
    """.card/ checked out on the `card` branch, up to date with origin."""
    git("fetch", "origin", "card")
    if not (CARD / ".git").exists():
        git("worktree", "prune")
        git("worktree", "add", "--force", "-B", "card", str(CARD), "origin/card")
    git("pull", "--rebase", "--autostash", "origin", "card", cwd=CARD)


def sync():
    git("pull", "--rebase", "--autostash", "origin", "main")   # keeps this script current: the scheduled task self-updates
    card_worktree()
    out, shape = compute()
    (CARD / "data").mkdir(exist_ok=True)
    changed = [write(out, CARD / "data" / "tokens.json"), write(shape, CARD / "data" / "usage-shape.json")]
    if not any(changed):
        log(f"unchanged total={out['total']}, no commit")
        return
    git("add", "data/tokens.json", "data/usage-shape.json", cwd=CARD)
    git(*IDENTITY, "commit", "-m", f"Update token totals ({out['total']:,})", cwd=CARD)
    git("push", "origin", "HEAD:card", cwd=CARD)
    log(f"pushed card@{git('rev-parse', '--short', 'HEAD', cwd=CARD)} total={out['total']}")


def main():
    if "--push" not in sys.argv:
        out, shape = compute()
        TOKENS.parent.mkdir(exist_ok=True)
        write(out)
        write(shape, SHAPE)
        print(out, shape["today"], shape["weekdays"])
        return
    for attempt in (1, 2):
        try:
            return sync()
        except Exception as e:
            log(f"attempt {attempt} failed: {e}")
    sys.exit(1)


if __name__ == "__main__":
    main()
