"""Select hosted macOS or wait for a verified result from the private controller."""

import json
import os
import subprocess
import time


def decision(statuses, context, reporter, claimed):
    """GitHub lists the most recent commit status first."""
    for item in statuses:
        if item["context"] != context or (item.get("creator") or {}).get("id") != reporter:
            continue
        if item["state"] == "success":
            return "tart"
        if item["state"] == "pending":
            return "claimed"
        raise RuntimeError("The private Darwin run failed")
    return "claimed" if claimed else "waiting"


def select(read, context, reporter, now=time.monotonic, sleep=time.sleep):
    start = now()
    claimed = False
    while now() - start < 150 * 60:
        state = decision(read(), context, reporter, claimed)
        if state == "tart":
            return state
        claimed = state == "claimed"
        if not claimed and now() - start >= 180:
            return "hosted"
        sleep(30 if claimed else 10)
    raise RuntimeError("The private controller did not finish the Darwin run")


def route(env):
    reporter = env.get("REPORTER", "")
    if not reporter or env["ELIGIBLE"] != "true":
        return "hosted"
    context = "fort/darwin/%s/%s" % (env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"])
    path = "repos/%s/commits/%s/statuses?per_page=100" % (env["GITHUB_REPOSITORY"], env["GITHUB_SHA"])

    def read():
        output = subprocess.check_output(["gh", "api", path], timeout=30, text=True)
        return json.loads(output)

    return select(read, context, int(reporter))


if __name__ == "__main__":
    result = route(os.environ)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("route=%s\n" % result)
    print("Darwin route", result)
