"""Model calls through OpenRouter, with a spend cap, a trace of every request and reply, and a replay client.

The key is read inside the process from a file given at run time and kept only in memory. It is never
printed, logged or written; traces hold the request body (no headers) and the reply.
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.request

ENDPOINT = "https://openrouter.ai/api/v1"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
INR_PER_USD = 95.0


class StopBatch(Exception):
    """Stop the whole batch: cap reached, credits gone (402) or rate limited (429)."""


class CallFailed(Exception):
    pass


def today_ist():
    return datetime.datetime.now(IST).strftime("%Y-%m-%d")


def read_key(path, name="OPENROUTER_API_KEY"):
    """Only the one named line is kept; every other line is dropped unread."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith(name + "=") or s.startswith("export " + name + "="):
                v = s.split("=", 1)[1].strip().strip('"').strip("'")
                if v:
                    return v
    raise StopBatch("no %s line in the key file" % name)


class Budget:
    """Running spend kept in a JSON file. Refuses a call that could pass the day cap or the whole-experiment cap."""

    def __init__(self, path, day_cap, total_cap, batch_cap):
        self.path, self.day_cap, self.total_cap, self.batch_cap = path, day_cap, total_cap, batch_cap
        self.batch_usd = 0.0
        self.state = {"total_usd": 0.0, "by_date": {}}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.state = json.load(f)

    def day(self):
        return self.state["by_date"].get(today_ist(), 0.0)

    def allow(self, worst_usd):
        if self.batch_usd + worst_usd > self.batch_cap:
            raise StopBatch("batch cap USD %.3f would be passed (spent %.4f, next call up to %.4f)" % (self.batch_cap, self.batch_usd, worst_usd))
        if self.day() + worst_usd > self.day_cap:
            raise StopBatch("day cap USD %.3f would be passed (spent today %.4f)" % (self.day_cap, self.day()))
        if self.state["total_usd"] + worst_usd > self.total_cap:
            raise StopBatch("experiment cap USD %.2f would be passed (spent %.4f)" % (self.total_cap, self.state["total_usd"]))

    def add(self, usd):
        d = today_ist()
        self.batch_usd += usd
        self.state["total_usd"] = round(self.state["total_usd"] + usd, 6)
        self.state["by_date"][d] = round(self.state["by_date"].get(d, 0.0) + usd, 6)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.path)


# the only models the experiment and the product call; the cached price list keeps these rows and no others
MODELS = ("google/gemini-3.5-flash-lite", "google/gemini-3.8-flash")


def prices(cache_path, refresh=False):
    """{model_id: (usd_per_input_token, usd_per_output_token)} for MODELS only, from the public model list, cached."""
    if os.path.exists(cache_path) and not refresh:
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)
    with urllib.request.urlopen(ENDPOINT + "/models", timeout=60) as r:
        data = json.loads(r.read())["data"]
    out = {}
    for m in data:
        if m.get("id") not in MODELS:
            continue
        p = m.get("pricing") or {}
        try:
            out[m["id"]] = [float(p.get("prompt") or 0), float(p.get("completion") or 0)]
        except (TypeError, ValueError):
            continue
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({"fetched": datetime.datetime.now(IST).isoformat(), "prices": out}, f)
    return {"fetched": "now", "prices": out}


def _scrub(text, key):
    """Belt and braces: remove the key, or any 10-character piece of it, if it ever shows up in a reply."""
    if not key:
        return text
    if key in text:
        text = text.replace(key, "[removed]")
    for i in range(0, max(0, len(key) - 10)):
        piece = key[i:i + 10]
        if piece in text:
            text = text.replace(piece, "[removed]")
    return text


class OpenRouterClient:
    def __init__(self, model, key_path, budget, price, max_tokens=6000, reasoning="low", timeout=180):
        self.model, self.budget, self.price, self.max_tokens, self.reasoning, self.timeout = model, budget, price, max_tokens, reasoning, timeout
        self._key = read_key(key_path)
        self.tokens_in = self.tokens_out = 0

    def body(self, messages, schema, name):
        b = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens, "temperature": 0.4,
             "provider": {"data_collection": "deny", "require_parameters": True}, "usage": {"include": True}}
        if isinstance(self.reasoning, int):
            b["reasoning"] = {"max_tokens": self.reasoning, "exclude": True}
        elif self.reasoning:
            b["reasoning"] = {"effort": self.reasoning, "exclude": True}
        if schema:
            b["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}
        return b

    def _post(self, path, data=None):
        req = urllib.request.Request(ENDPOINT + path, data=data, method="POST" if data else "GET", headers={
            "Authorization": "Bearer " + self._key, "Content-Type": "application/json",
            "HTTP-Referer": "https://tenthdaylabs.com", "X-Title": "SheetZero brief to layout experiment"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read()

    def complete(self, messages, schema=None, name="answer"):
        body = self.body(messages, schema, name)
        chars = sum(len(m["content"]) for m in messages) + len(json.dumps(schema or {}))
        worst = (chars / 3.0) * self.price[0] + self.max_tokens * self.price[1]
        self.budget.allow(worst)
        t0 = time.time()
        try:
            raw = self._post("/chat/completions", json.dumps(body).encode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (402, 429):
                raise StopBatch("service answered HTTP %d" % e.code)
            raise CallFailed("HTTP %d" % e.code)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise CallFailed("connection: %s" % type(e).__name__)
        dt = time.time() - t0
        text = _scrub(raw.decode("utf-8", "replace"), self._key)
        try:
            d = json.loads(text)
        except ValueError:
            raise CallFailed("reply is not JSON")
        usage = d.get("usage") or {}
        usd = usage.get("cost")
        cost_from = "reply"
        if usd is None and d.get("id"):
            try:
                time.sleep(1.5)
                g = json.loads(_scrub(self._post("/generation?id=" + d["id"]).decode("utf-8", "replace"), self._key))
                usd = (g.get("data") or {}).get("total_cost")
                cost_from = "generation"
            except Exception:
                usd = None
        if usd is None:
            usd = usage.get("prompt_tokens", 0) * self.price[0] + usage.get("completion_tokens", 0) * self.price[1]
            cost_from = "estimate from list price"
        usd = float(usd)
        self.budget.add(usd)
        self.tokens_in += int(usage.get("prompt_tokens") or 0)
        self.tokens_out += int(usage.get("completion_tokens") or 0)
        if isinstance(d.get("error"), dict):
            code = d["error"].get("code")
            if code in (402, 429):
                raise StopBatch("service answered error %s" % code)
            raise CallFailed("error in reply: %s" % code)
        try:
            content = d["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError):
            content = ""
        return {"content": content, "tokens_in": int(usage.get("prompt_tokens") or 0), "tokens_out": int(usage.get("completion_tokens") or 0),
                "usd": usd, "cost_from": cost_from, "seconds": round(dt, 2), "model": d.get("model") or self.model,
                "finish": (d.get("choices") or [{}])[0].get("finish_reason"), "request": body, "reply": d}


class ReplayClient:
    """Answers from saved traces, in order, so any run can be repeated without calling the model."""

    def __init__(self, trace_files):
        self.items = []
        for p in trace_files:
            with open(p, encoding="utf-8") as f:
                self.items.append(json.load(f))
        self.model = self.items[0]["model"] if self.items else "replay"

    def complete(self, messages, schema=None, name="answer"):
        if not self.items:
            raise CallFailed("no saved reply left (the live run stopped here)")
        t = self.items.pop(0)
        return dict(t["result"], request=t["request"], reply=None)


class FakeClient:
    """Canned answers for tests."""

    def __init__(self, answers, model="test/fake"):
        self.answers, self.model, self.calls = list(answers), model, []

    def complete(self, messages, schema=None, name="answer"):
        self.calls.append(messages)
        if not self.answers:
            raise CallFailed("no canned answer left")
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        if not isinstance(a, str):
            a = json.dumps(a)
        return {"content": a, "tokens_in": 100, "tokens_out": 50, "usd": 0.0, "cost_from": "fake", "seconds": 0.0,
                "model": self.model, "finish": "stop", "request": {"messages": messages}, "reply": None}


def save_trace(path, res):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    keep = {k: res[k] for k in ("content", "tokens_in", "tokens_out", "usd", "cost_from", "seconds", "model", "finish")}
    rec = {"model": res["model"], "request": res["request"], "result": keep, "reply": res.get("reply")}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)


def ledger_row(path, tool, run, model, tin, tout, usd):
    new = not os.path.exists(path)
    stamp = datetime.datetime.now(IST).strftime("%Y-%m-%d %H:%M")
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("date_ist,tool,run,model,tokens_in,tokens_out,usd,inr\n")
        f.write("%s,%s,%s,%s,%d,%d,%.4f,%.2f\n" % (stamp, tool, run, model, tin, tout, usd, usd * INR_PER_USD))
