"""Offline OMT maintenance proposal. No credentials, network or mutation."""
import json
import re
import sys
import time

PRIORITY = {"verify": 0, "repair": 1, "review": 2, "implement": 3}
SHA = re.compile("[0-9a-f]{40}")
ITEM = re.compile(r"OMT-Global/[A-Za-z0-9][A-Za-z0-9_.-]*#[1-9][0-9]*")


def require(ok):
    if not ok:
        raise ValueError("invalid or incomplete maintenance snapshot")


def fields(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names.split()))


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def pins(obj):
    for key in ("head", "base"):
        require(isinstance(obj[key], str) and SHA.fullmatch(obj[key]))


def validate(item):
    fields(item, "id head base state writer authors principals ci vote")
    require(isinstance(item["id"], str) and ITEM.fullmatch(item["id"]))
    pins(item)
    require(item["state"] in ("issue", "pr", "failed", "hold", "pending"))
    require(item["writer"] in ("qwen", "astra"))
    require(item["ci"] in ("green", "red", "waiting", "none"))
    for name in ("authors", "principals"):
        require(isinstance(item[name], list))
        for value in item[name]:
            require(isinstance(value, str) and value and value.strip() == value)
    vote = item["vote"]
    if item["state"] == "issue":
        require(vote is None and item["ci"] == "none" and item["head"] == item["base"])
    if vote is not None:
        fields(vote, "status head base login model")
        pins(vote)
        require(vote["status"] in ("approved", "changes"))
        require(all(isinstance(vote[k], str) for k in ("login", "model")))


def classify(item):
    state = item["state"]
    if state in ("hold", "pending"):
        return None, state
    if state == "issue":
        return "implement", item["writer"]
    vote = item["vote"]
    current = vote and all(vote[k] == item[k] for k in ("head", "base"))
    if state == "failed" or item["ci"] == "red" or (current and vote["status"] == "changes"):
        return "repair", item["writer"]
    authors = set(item["authors"])
    people = {p.casefold() for p in item["principals"]}
    if not authors or not people or not authors <= {"astra", "qwen", "human", "bot"}:
        return None, "unverified-or-conflicting-authorship"
    if "athena-omt" in people:
        return None, "reviewer-contributed"
    if item["ci"] != "green":
        return None, "wait-for-ci"
    if not current:
        return "review", "claude"
    if vote["login"].casefold() != "athena-omt" or vote["model"] != "claude":
        return None, "unverified-review"
    return "verify", "astra"


def plan(snapshot, now):
    fields(snapshot, "observed complete lanes items reservations")
    reservations = snapshot["reservations"]
    require(isinstance(reservations, list))
    require(all(isinstance(key, str) and ITEM.fullmatch(key) for key in reservations))
    require(snapshot["complete"] is True)
    require(type(snapshot["observed"]) is int and 0 <= now - snapshot["observed"] <= 300)
    lanes = snapshot["lanes"]
    fields(lanes, "astra qwen claude")
    blocked = {}
    for name, lane in lanes.items():
        fields(lane, "busy remaining reserve")
        require(type(lane["busy"]) is bool)
        require(type(lane["reserve"]) is int and lane["reserve"] >= 0)
        left = lane["remaining"]
        require(left is None or (type(left) is int and left >= 0))
        if lane["busy"]:
            blocked[name] = "busy"
        elif left is None or left <= lane["reserve"]:
            blocked[name] = "budget-unavailable"

    require(isinstance(snapshot["items"], list))
    seen = set()
    occupied = {key.lower().split("#")[0] for key in reservations}
    queue, defer, proposals = [], [], []
    for item in snapshot["items"]:
        validate(item)
        key = item["id"].lower()
        require(key not in seen)
        seen.add(key)
        repo = key.split("#")[0]
        action, target = classify(item)
        if item["state"] == "pending":
            occupied.add(repo)
        if action is None:
            defer.append({"id": item["id"], "reason": target})
        else:
            queue.append((PRIORITY[action], key, repo, action, target, item))

    require(all(key.lower() in seen for key in reservations))
    for _, key, repo, action, lane, item in sorted(queue):
        reason = "repository-in-flight" if repo in occupied else blocked.get(lane)
        if reason:
            defer.append({"id": item["id"], "reason": reason})
            continue
        proposals.append(dict(id=item["id"], head=item["head"], base=item["base"],
                              action=action, lane=lane,
                              receipt=f"{key}:{item['head']}:{item['base']}:{action}:{lane}"))
        blocked[lane] = "lane-assigned"
        occupied.add(repo)
    return {"proposals": proposals, "deferred": sorted(defer, key=lambda x: x["id"])}


if __name__ == "__main__":
    try:
        snapshot = json.load(sys.stdin, object_pairs_hook=unique)
        print(json.dumps(plan(snapshot, int(time.time())), indent=2))
    except (ValueError, RecursionError):
        sys.exit("No proposals: check snapshot schema, completeness and age.")
