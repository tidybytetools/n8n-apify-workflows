#!/usr/bin/env python3
"""Validate the n8n workflow templates in workflows/.

Checks for every workflow:
  1. The file parses as JSON and has the n8n workflow shape
     (name, nodes, connections, active: false, settings, meta, tags).
  2. Node ids and names are unique, every node has a type, typeVersion and a
     numeric [x, y] position, and there is at least one sticky note.
  3. Every connection references existing node names (no dangling references),
     and every non-trigger, non-sticky node is reachable from a trigger.
  4. The HTTP Request node calls
     https://api.apify.com/v2/acts/tidybytetools~<actor>/run-sync-get-dataset-items
     with Header Auth (no token in the URL or body), and the actor page and API
     answer HTTP 200.
  5. Every key in the JSON body sent to Apify exists in that actor's live
     public input schema (read from the public Apify API, no token needed).
  6. No leaked secrets or tokens anywhere in the repository text files.
  7. No n8n Creator Hub firewall strings (backticks, dot-exec, pip install) in
     the workflow JSON.

Usage: python3 tests/validate_workflows.py [--offline]
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF_DIR = os.path.join(ROOT, "workflows")

EXPECTED = {
    "01-pdf-invoice-table-extractor.json": "pdf-table-pull",
    "02-url-and-doc-to-rag-markdown.json": "doc-to-markdown",
    "03-b2b-lead-contact-enrichment.json": "website-contact-finder",
    "04-automated-seo-jsonld-site-audit.json": "seo-meta-jsonld-audit",
    "05-scheduled-broken-link-monitor.json": "broken-link-checker",
}

TRIGGER_TYPES = {
    "n8n-nodes-base.manualTrigger",
    "n8n-nodes-base.webhook",
    "n8n-nodes-base.scheduleTrigger",
}
STICKY = "n8n-nodes-base.stickyNote"
ACTOR_URL_RE = re.compile(
    r"^https://api\.apify\.com/v2/acts/tidybytetools~([a-z0-9-]+)/run-sync-get-dataset-items(\?.*)?$"
)

SECRET_PATTERNS = [
    (re.compile(r"apify_api_[A-Za-z0-9]{20,}"), "Apify API token"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9_\-\.]{20,}"), "Bearer token"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"), "GitHub token"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{30,}"), "GitHub token"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS access key"),
    (re.compile(r"sk-[A-Za-z0-9]{32,}"), "API secret key"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(r"[?&]token=[A-Za-z0-9_\-]{10,}"), "token in URL"),
    (re.compile("APIFY" + "_TOKEN"), "APIFY token variable reference"),
]
FIREWALL_STRINGS = ["\x60", ".exec(", "pip install"]
BANNED_WORDS = ["runescape", "snowrsps", "collinsworth"]

errors = []


def err(msg):
    errors.append(msg)


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "n8n-apify-workflows-validator"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def http_status(url):
    req = urllib.request.Request(url, headers={"User-Agent": "n8n-apify-workflows-validator"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # network failure
        return str(e)


def live_schema_keys(actor):
    status, data = fetch_json("https://api.apify.com/v2/acts/tidybytetools~" + actor)
    if status != 200:
        raise RuntimeError("actor API status %s" % status)
    build_id = data["data"]["taggedBuilds"]["latest"]["buildId"]
    status, build = fetch_json("https://api.apify.com/v2/actor-builds/" + build_id)
    schema = build["data"].get("inputSchema")
    if isinstance(schema, str):
        schema = json.loads(schema)
    if not schema:
        schema = (build["data"].get("actorDefinition") or {}).get("input") or {}
    return set((schema.get("properties") or {}).keys()), set(schema.get("required") or [])


def body_keys(json_body):
    """Return the top-level object keys of an n8n JSON body expression."""
    s = json_body.strip()
    if s.startswith("="):
        s = s[1:].strip()
    m = re.match(r"^\{\{\s*JSON\.stringify\(\s*(\{.*\})\s*\)\s*\}\}$", s, re.S)
    if m:
        inner = m.group(1)
        keys = re.findall(r"(?:^|[{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*(?=[:,}])", inner)
        return set(keys)
    try:
        obj = json.loads(s)
        return set(obj.keys())
    except Exception:
        return None


def check_workflow(fname, actor, online):
    path = os.path.join(WF_DIR, fname)
    raw = open(path, encoding="utf-8").read()
    try:
        wf = json.loads(raw)
    except Exception as e:
        err("%s: invalid JSON: %s" % (fname, e))
        return
    for key in ("name", "nodes", "connections", "active", "settings", "meta", "tags"):
        if key not in wf:
            err("%s: missing top-level key '%s'" % (fname, key))
    if wf.get("active") is not False:
        err("%s: 'active' must be false" % fname)
    if not isinstance(wf.get("nodes"), list) or not wf["nodes"]:
        err("%s: nodes must be a non-empty list" % fname)
        return

    ids, names = set(), set()
    for n in wf["nodes"]:
        label = n.get("name", "<unnamed>")
        for key in ("id", "name", "type", "typeVersion", "position"):
            if key not in n:
                err("%s: node %s missing '%s'" % (fname, label, key))
        if n.get("id") in ids:
            err("%s: duplicate node id %s" % (fname, n.get("id")))
        ids.add(n.get("id"))
        if n.get("name") in names:
            err("%s: duplicate node name %s" % (fname, n.get("name")))
        names.add(n.get("name"))
        pos = n.get("position")
        if not (isinstance(pos, list) and len(pos) == 2 and all(isinstance(v, (int, float)) for v in pos)):
            err("%s: node %s has invalid position %r" % (fname, label, pos))

    stickies = [n for n in wf["nodes"] if n.get("type") == STICKY]
    if not stickies:
        err("%s: no sticky note" % fname)
    note_text = "\n".join(n.get("parameters", {}).get("content", "") for n in stickies)
    if "https://apify.com/tidybytetools/%s" % actor not in note_text:
        err("%s: sticky note does not link https://apify.com/tidybytetools/%s" % (fname, actor))
    if "https://tidybytetools.com/tools/" not in note_text:
        err("%s: sticky note does not link https://tidybytetools.com/tools/" % fname)
    if "Header Auth" not in note_text:
        err("%s: sticky note does not explain the Apify Header Auth credential" % fname)

    triggers = [n["name"] for n in wf["nodes"] if n.get("type") in TRIGGER_TYPES]
    if not triggers:
        err("%s: no trigger node" % fname)

    # connections
    graph = {}
    conns = wf.get("connections", {})
    for src, outputs in conns.items():
        if src not in names:
            err("%s: connection from unknown node '%s'" % (fname, src))
        for out_list in outputs.get("main", []):
            for c in out_list or []:
                tgt = c.get("node")
                if tgt not in names:
                    err("%s: connection '%s' -> unknown node '%s'" % (fname, src, tgt))
                graph.setdefault(src, []).append(tgt)
    reachable, stack = set(), list(triggers)
    while stack:
        cur = stack.pop()
        if cur in reachable:
            continue
        reachable.add(cur)
        stack.extend(graph.get(cur, []))
    sticky_names = {n["name"] for n in stickies}
    for n in wf["nodes"]:
        if n["name"] not in reachable and n["name"] not in sticky_names:
            err("%s: node '%s' is not reachable from a trigger" % (fname, n["name"]))

    # HTTP Request node
    https = [n for n in wf["nodes"] if n.get("type") == "n8n-nodes-base.httpRequest"]
    if len(https) != 1:
        err("%s: expected exactly one HTTP Request node, found %d" % (fname, len(https)))
        return
    h = https[0]
    p = h.get("parameters", {})
    m = ACTOR_URL_RE.match(p.get("url", ""))
    if not m:
        err("%s: HTTP Request URL is not the Apify run-sync-get-dataset-items endpoint: %s" % (fname, p.get("url")))
        return
    if m.group(1) != actor:
        err("%s: HTTP Request calls actor '%s', expected '%s'" % (fname, m.group(1), actor))
    if "token=" in p.get("url", ""):
        err("%s: token must not be passed in the URL" % fname)
    if p.get("method") != "POST":
        err("%s: HTTP Request must use POST" % fname)
    if p.get("authentication") != "genericCredentialType" or p.get("genericAuthType") != "httpHeaderAuth":
        err("%s: HTTP Request must authenticate with the httpHeaderAuth credential" % fname)
    if "httpHeaderAuth" not in (h.get("credentials") or {}):
        err("%s: HTTP Request is missing the httpHeaderAuth credential placeholder" % fname)
    if not (p.get("sendBody") and p.get("specifyBody") == "json"):
        err("%s: HTTP Request must send a JSON body" % fname)

    keys = body_keys(p.get("jsonBody", ""))
    if not keys:
        err("%s: could not read the JSON body keys" % fname)
        keys = set()

    for s in FIREWALL_STRINGS:
        if s in raw:
            err("%s: contains n8n Creator Hub blocked string %r" % (fname, s))

    if online:
        page = "https://apify.com/tidybytetools/%s" % actor
        st = http_status(page)
        if st != 200:
            err("%s: actor page %s returned %s" % (fname, page, st))
        try:
            allowed, required = live_schema_keys(actor)
        except Exception as e:
            err("%s: could not read live input schema for %s: %s" % (fname, actor, e))
            return
        unknown = sorted(keys - allowed)
        if unknown:
            err("%s: body keys not in live input schema of %s: %s" % (fname, actor, unknown))
        missing = sorted(required - keys)
        if missing:
            err("%s: required input keys missing for %s: %s" % (fname, actor, missing))
        print("  %s -> %s: actor page HTTP %s; body keys %s; live schema keys %s" % (
            fname, actor, st, sorted(keys), sorted(allowed)))
    else:
        print("  %s -> %s: body keys %s (offline, live schema not checked)" % (fname, actor, sorted(keys)))


def check_secrets():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "node_modules")]
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            try:
                text = open(fp, encoding="utf-8").read()
            except Exception:
                continue
            rel = os.path.relpath(fp, ROOT)
            if rel == os.path.relpath(os.path.abspath(__file__), ROOT):
                continue  # this file defines the patterns
            for rx, label in SECRET_PATTERNS:
                if rx.search(text):
                    err("%s: possible %s found" % (rel, label))
            low = text.lower()
            for w in BANNED_WORDS:
                if w in low:
                    err("%s: contains unrelated term '%s'" % (rel, w))


def main():
    online = "--offline" not in sys.argv
    files = sorted(f for f in os.listdir(WF_DIR) if f.endswith(".json"))
    if files != sorted(EXPECTED):
        err("workflows/ must contain exactly %s, found %s" % (sorted(EXPECTED), files))
    print("Validating %d workflow files%s" % (len(files), "" if online else " (offline)"))
    for fname in files:
        if fname in EXPECTED:
            check_workflow(fname, EXPECTED[fname], online)
    if online:
        st = http_status("https://tidybytetools.com/tools/")
        if st != 200:
            err("https://tidybytetools.com/tools/ returned %s" % st)
    check_secrets()
    if errors:
        print("\nFAILED:")
        for e in errors:
            print("  - " + e)
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
