"""The routes of the MCMC tab: /api/mcmc/... The page gets pictures, tables and numbers, never the samples.

A chain is the samples.mcmc in the folder of a run in the list (id run-<run>), or a file added by its path (id file-<..>).
Chains are only read. What the app remembers about them is in state/mcmc.json, copies of their decks in state/mcmc_decks, and the
compact copies of the samples in the cache."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
from dataclasses import asdict

import numpy as np
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import Response

from azplot import azr, chain, chain_fig, chain_look, chain_names, chain_stats, chain_tables, outputs, physics, tex
from azplot import run as run_module
from azplot.chain_names import Param
from azplot.run import Run

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "state", "mcmc.json")
_CODE = ""                                                # what was calculated by other code is calculated again
for _m in (chain_stats, chain_names, physics, azr, run_module, outputs, tex):
    with open(_m.__file__, "rb") as _f:
        _CODE = hashlib.sha1(_CODE.encode() + _f.read()).hexdigest()[:8]

_state_lock = threading.Lock()                            # from reading STATE_FILE to writing it
_reading = threading.Lock()                               # one chain is read at a time: each takes a processor and much memory
_open = {}                                                # id -> dict(state, done, error, key, chain)


def _bad(e, code=400):
    raise HTTPException(code, str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}")


# ------------------------------------------------------------------ what is remembered
def _read_state():
    """(what is remembered, whether the file could be read)"""
    empty = {"files": [], "chains": {}}
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            s = json.load(f)
        if isinstance(s, dict) and isinstance(s.get("files", []), list) and isinstance(s.get("chains", {}), dict):
            return {"files": s.get("files", []), "chains": s.get("chains", {})}, True
    except FileNotFoundError:
        return empty, True
    except (OSError, ValueError):
        pass
    return empty, False


def _load_state():
    return _read_state()[0]


def _change_state(f):
    with _state_lock:
        s, good = _read_state()
        out = f(s)
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        if not good:                                      # it may be repaired by hand: do not write over it
            os.replace(STATE_FILE, STATE_FILE + ".damaged")
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(s, fh, indent=1)
        os.replace(tmp, STATE_FILE)
        return out


MOST_STYLES = 200


def _styles_file():
    return os.path.join(os.path.dirname(STATE_FILE), "mcmc_styles.json")


def _load_styles():
    """([dict(name, look)], whether the file could be read)"""
    try:
        with open(_styles_file(), encoding="utf-8") as f:
            got = json.load(f)
    except FileNotFoundError:
        return [], True
    except (OSError, ValueError):
        return [], False
    if not isinstance(got, list):
        return [], False
    return [dict(name=s["name"], look=chain_look.look_of(s.get("look"))) for s in got if isinstance(s, dict) and isinstance(s.get("name"), str)], True


def _change_styles(f):
    """f(the styles) -> the new ones"""
    with _state_lock:
        old, good = _load_styles()
        new = sorted(f(old), key=lambda s: s["name"].lower())
        path = _styles_file()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not good:                                      # it may be repaired by hand: do not write over it
            os.replace(path, path + ".damaged")
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(new, fh, indent=1)
        os.replace(path + ".tmp", path)
        return new


def _remember(cid, **what):
    def f(s):
        s["chains"].setdefault(cid, {}).update(what)
    _change_state(f)


def make_router(registry_run, load_registry, attachment):
    """registry_run(id) -> (spec, Run); load_registry() -> the list of runs; attachment(name) -> headers of a download."""
    api = APIRouter(prefix="/api/mcmc")

    # -------------------------------------------------------------- the list
    def entries():
        """{id: dict(id, label, path, run, deck)} of every chain there is."""
        s, out = _load_state(), {}
        for spec in load_registry():
            f = os.path.join(os.path.normpath(os.path.abspath(os.path.expanduser(spec["output_dir"]))), "samples.mcmc")
            if os.path.isfile(f):
                cid = "run-" + spec["id"]
                out[cid] = dict(id=cid, label=spec.get("label") or os.path.basename(os.path.dirname(f)), path=f, run=spec["id"], deck=spec["deck"])
        for e in s["files"]:
            out[e["id"]] = dict(id=e["id"], label=e["label"], path=e["path"], run=None, deck=None)
        for cid, e in out.items():
            own = s["chains"].get(cid, {})
            e["label"], e["deck"] = own.get("label") or e["label"], own.get("deck") or e["deck"]
        return out

    def entry(cid):
        e = entries().get(cid)
        if e is None:
            raise HTTPException(404, f"no chain '{cid}'")
        return e

    def described(e):
        o = _open.get(e["id"]) or dict(state="closed", done=0, error=None, key=None)
        try:
            size, key = os.path.getsize(e["path"]), chain.file_key(e["path"])
        except OSError:
            size = key = None
        return dict(e, size=size, copy_size=chain.copy_size(e["path"]), state=o["state"], done=o["done"], error=o["error"],
                    changed=o["state"] == "ready" and key != o["key"], stamp=o["key"] and f"{o['key']} {file_stamp(e['deck'])}")

    def file_stamp(path):
        """Changes when the file does, or when it is another one."""
        try:
            st = os.stat(path or "")
            return hashlib.sha1(f"{path}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()[:8]
        except OSError:
            return "none"

    def ready(cid):
        """(entry, its open chain)"""
        e, o = entry(cid), _open.get(cid)
        if not o or o["state"] != "ready":
            raise HTTPException(409, f"the chain '{e['label']}' is not open")
        return e, o["chain"]

    @api.get("/chains")
    def list_chains():
        return [described(e) for e in entries().values()]

    @api.post("/chains")
    def add_chain(body: dict = Body(...)):
        path = str(body.get("path") or "").strip().strip('"')
        if not path:
            raise HTTPException(400, "give the path of a file of samples, or of its folder")
        path = os.path.abspath(os.path.expanduser(path))
        if os.path.isdir(path):
            inside = os.path.join(path, "samples.mcmc")
            if not os.path.isfile(inside):
                other = sorted(n for n in os.listdir(path) if n.startswith("posterior_samples") or n.endswith((".h5", ".hdf5")))[:6]
                raise HTTPException(400, f"there is no samples.mcmc in {path}" + (f". Give one of its files: {', '.join(other)}" if other else ""))
            path = inside
        if not os.path.isfile(path):
            raise HTTPException(400, f"{path} does not exist")
        try:
            chain.kind_of(path)
        except (OSError, ValueError) as e:
            _bad(e)
        have = next((e for e in entries().values() if e["path"] == path), None)
        if have is None:
            name = os.path.basename(os.path.dirname(path)) if os.path.basename(path) == "samples.mcmc" else os.path.splitext(os.path.basename(path))[0]
            cid = "file-" + hashlib.sha1(path.encode()).hexdigest()[:8]
            _change_state(lambda s: s["files"].append(dict(id=cid, path=path, label=str(body.get("label") or "").strip() or name)))
            have = entry(cid)
        return described(have)

    @api.patch("/chains/{cid}")
    def edit_chain(cid: str, body: dict = Body(...)):
        entry(cid)
        what = {}
        if "label" in body:
            what["label"] = str(body["label"] or "").strip()
        if "deck" in body:
            deck = str(body["deck"] or "").strip()
            deck = os.path.abspath(os.path.expanduser(deck)) if deck else ""
            if deck and not os.path.isfile(deck):
                raise HTTPException(400, f"{deck} does not exist")
            what["deck"] = deck
        if "names" in body:
            if not isinstance(body["names"], dict):
                raise HTTPException(400, "names must be an object of column: name")
            own, model = _load_state()["chains"].get(cid, {}), None
            now = own.get("names", {})
            if (_open.get(cid) or {}).get("state") == "ready":
                e, c = ready(cid)
                model = chain_names.model_of(c.param, found(e, c)[0])
                if own.get("names_of") and not chain_names.one_model(own["names_of"], model):         # typed for an earlier chain
                    now = {}
            what["names"] = {k: v for k, v in {**now, **{str(int(k)): str(v).strip() for k, v in body["names"].items()}}.items() if v}
            what["names_of"] = model
        _remember(cid, **what)
        return described(entry(cid))

    @api.delete("/chains/{cid}")
    def remove_chain(cid: str):
        e = entry(cid)
        if e["run"]:
            raise HTTPException(400, "this chain belongs to a run: it goes when the run is removed in the Runs tab")

        def f(s):
            s["files"] = [x for x in s["files"] if x["id"] != cid]
            return s["chains"].pop(cid, {})
        gone = _change_state(f)
        _open.pop(cid, None)
        for deck in gone.get("decks", {}):
            if os.path.exists(kept_file(cid, deck)):
                os.remove(kept_file(cid, deck))
        return dict(ok=True)

    @api.delete("/chains/{cid}/copy")
    def delete_copy(cid: str):
        e = entry(cid)
        if (_open.get(cid) or {}).get("state") == "reading":
            raise HTTPException(409, "the chain is being read")
        _open.pop(cid, None)
        return dict(freed=chain.drop_copy(e["path"]))

    # -------------------------------------------------------------- open and name
    @api.post("/chains/{cid}/open")
    def open_chain(cid: str):
        e, o = entry(cid), _open.get(cid)
        if o and o["state"] == "reading":
            return described(e)
        try:
            key = chain.file_key(e["path"])
        except OSError as x:
            _bad(x)
        if o and o["state"] == "ready" and o["key"] == key:
            return described(e)
        new = _open[cid] = dict(state="reading", done=0.0, error=None, key=key, chain=None)

        def read():
            try:
                with _reading:
                    new["chain"] = chain.open_chain(e["path"], lambda v: new.update(done=v))
                new.update(state="ready", done=1.0, key=new["chain"].key)
            except Exception as x:
                new.update(state="error", error=str(x) or type(x).__name__)
        threading.Thread(target=read, daemon=True).start()
        return described(e)

    # What the columns of a chain are follows from the deck, and that file can be edited after the run. So a copy is kept of every deck that
    # was chosen for the chain and fits it (chain_names), tied to the first samples of the chain. It is sure if the deck was saved before the
    # last sample. A copy that is sure stays; one that is not is replaced by a later deck that fits, and the doubt about it stays too.
    def kept_file(cid, deck):
        return os.path.join(os.path.dirname(STATE_FILE), "mcmc_decks", f"{cid}-{hashlib.sha1(deck.encode()).hexdigest()[:8]}.azr")

    def deck_now(e):
        """The Run with the deck as it is now, or None without one."""
        if not e["deck"]:
            return None
        if e["run"]:
            spec, run = registry_run(e["run"])
            if os.path.abspath(os.path.expanduser(spec["deck"])) == os.path.abspath(e["deck"]):
                return run
        return Run(os.path.dirname(e["path"]), e["deck"], e["label"])

    def text_of(path):
        try:
            with open(path or "", "rb") as f:
                return f.read()
        except OSError:
            return None

    def read_names(e, c, run):
        """([Param], notes) with this deck, worked out once for the chain and the deck."""
        def make():
            params, notes = chain_names.name_params(c, c.param, run, other)
            return dict(params=[asdict(p) for p in params], notes=notes)
        other = os.path.join(os.path.dirname(e["path"]), "posterior_summary.csv")
        got = chain.saved(c, f"names {_deck_key(run)} {file_stamp(other)} {_CODE}", make)
        return [Param(**p) for p in got["params"]], got["notes"]

    def keep_deck(e, start, sure):
        """A copy of the deck as it is now."""
        file = kept_file(e["id"], e["deck"])
        os.makedirs(os.path.dirname(file), exist_ok=True)
        part = f"{file}.{threading.get_ident()}.part"
        with open(e["deck"], "rb") as f, open(part, "wb") as g:
            g.write(f.read())
        os.replace(part, file)
        _change_state(lambda s: s["chains"].setdefault(e["id"], {}).setdefault("decks", {}).update({e["deck"]: dict(start=start, sure=sure)}))

    def doubt(e, c, run):
        """What nobody can know about a deck that was saved after the chain was written."""
        params = [p for p in read_names(e, c, run)[0] if p.pair is not None]
        if any(p.kind == "amplitude" for p in params):
            return "A chain of amplitudes cannot show whether its channels are still the same, so check the pairs, ℓ and s."
        gamma = [run.deck.pairs[p.pair].is_gamma for p in params]
        if all(gamma):
            return "The chain has only gamma widths, which cannot show whether its channels are still the same, so check the pairs, ℓ and s."
        return "The pairs and ℓ of its channels do give the widths of the chain, but J, parity and s cannot be checked." + (
            " Nor can the channels of gamma rays." if any(gamma) else "")

    def deck_of(e, c):
        """(the Run with the deck that this chain was made with, as far as is known, or None; a note about that deck or None)"""
        o, stamp = _open.get(e["id"]) or {}, (e["deck"], file_stamp(e["deck"]), c.key)
        if o.get("deck") and o["deck"][0] == stamp:
            return o["deck"][1:]
        now = deck_now(e)
        if c.kind != "azure2" or now is None:
            return now, None
        fits, name = lambda run: any(p.J is not None for p in read_names(e, c, run)[0]), os.path.basename(e["deck"])
        start, file, copy = hashlib.sha1(np.asarray(c.x[0]).tobytes()).hexdigest()[:12], kept_file(e["id"], e["deck"]), None
        kept = _load_state()["chains"].get(e["id"], {}).get("decks", {}).get(e["deck"])
        if kept and kept["start"] == start and os.path.isfile(file):
            copy = Run(os.path.dirname(e["path"]), file, e["label"], now.pair_label_overrides, copy_of=e["deck"])
            copy = copy if fits(copy) else None
        there = os.path.isfile(e["deck"])
        good = there and fits(now)
        early = good and os.path.getmtime(e["deck"]) <= c.written                                            # saved before the last sample
        same = bool(copy and good) and chain_names.facts(copy) == chain_names.facts(now)
        if copy and not same and (kept["sure"] or not good):
            run, sure = copy, kept["sure"]
            note = f"The deck {name} {'was edited after this chain was made' if there else 'is not there any more'}, so what is shown follows the copy kept from {name} as it was before. "
            note += (f"That copy was itself saved after this chain was written. {doubt(e, c, copy)}" if not sure else
                     "To use the deck as it is now, save it under another name and choose that one under File." if there else "")
        else:
            run, sure = now, early or same and kept["sure"]
            note = f"The deck {name} was saved after this chain was written. {doubt(e, c, now)}" if good and not sure else None
            if good and not (same and kept["sure"] == sure):
                keep_deck(e, start, sure)
        if o:
            o["deck"] = (stamp, run, note and note.strip())
        return run, note and note.strip()

    def run_of(e, c):
        """The Run that says what the levels and the data of this chain are, or None."""
        return deck_of(e, c)[0]

    def found(e, c):
        """([Param], notes) without the names that were typed."""
        run, note = deck_of(e, c)
        params, notes = read_names(e, c, run)
        return params, [note, *notes] if note else notes

    def named(e, c):
        """([Param], notes) with the names that the user typed, if they were typed for this chain or one of the same model."""
        (params, notes), own = found(e, c), _load_state()["chains"].get(e["id"], {})
        if own.get("names"):
            model = chain_names.model_of(c.param, params)
            if own.get("names_of") and not chain_names.one_model(own["names_of"], model):
                return params, [*notes, "The names that were typed belong to an earlier chain in this file, with other levels or parameters, so they are not used."]
            if not own.get("names_of"):
                _remember(e["id"], names_of=model)
            params = chain_names.with_typed(params, own["names"])
        return params, notes

    @api.get("/chains/{cid}/info")
    def info(cid: str):
        e, c = ready(cid)
        params, notes = named(e, c)
        b = chain_stats.best(c)
        priors, run = priors_of(e, c, params), run_of(e, c)
        unused = chain_stats.left_over_note(run) if chain_names.levels_of(run, params) else None
        notes = notes + [unused] if unused else notes
        return dict(id=cid, priors=dict(state=priors["state"], text=priors["text"], columns=sorted(priors["gauss"])), label=e["label"], kind=c.kind, n_steps=c.x.shape[0], n_walkers=c.x.shape[1], n_params=c.x.shape[2],
                    params=[dict(asdict(p), symbol=p.symbol) for p in params], notes=notes, problems=c.problems,
                    suggested_burn=0 if c.lp is None else chain_stats.suggest_burn(c.lp), best=b and dict(b, values=b["values"].tolist()))

    def matching(first, other):
        """({column of the first chain: column of the other} of the quantities that both have, whether only their numbers say so).
        first, other: (entry, chain, params)"""
        decks = [run_of(e, c) if any(p.J is not None for p in params) else None for e, c, params in (first, other)]
        same = chain_names.model_of(first[1].param, first[2]) == chain_names.model_of(other[1].param, other[2])
        pairs, sets = (chain_stats.same_pairs(*decks), chain_stats.same_sets(*decks)) if all(decks) else (None, {} if any(decks) else None)
        got = dict(chain_stats.match_params(first[2], other[2], pairs, same, sets))
        return got, not any(decks) and any((first[2][i].level or first[2][i].segment) is not None for i in got)

    def fit_run(e, c, run_id):
        """(spec, Run) of a run in the list, with the copy of its deck that was kept for this chain if the deck itself is gone."""
        (spec, run), own = registry_run(run_id), run_of(e, c)
        gone = own and own.copy_of == run.deck_path and own.output_dir == run.output_dir and not os.path.isfile(run.deck_path)
        return spec, own if gone else run

    def fit_lines(e, c, params, signs, run):
        """{column: (value, error)} of the normal fit of `run`, with the signs of the samples that are shown."""
        fit = chain_stats.fit_values(run, params, None, c.param, run_of(e, c)) if run else {}
        row = np.array([fit[i]["value"] if i in fit else 0.0 for i in range(len(params))])
        if signs == "aligned":
            row = chain_stats.align(row[None, None, :], chain_names.level_groups(params), *chain_stats.reference(c))[0, 0]
        elif signs == "size":
            row = np.where([p.kind in chain_names.SIGNED for p in params], np.abs(row), row)
        return {i: (float(row[i]), fit[i]["error"]) for i in fit}

    def priors_of(e, c, params):
        run = run_of(e, c)
        try:
            return chain_stats.prior_of(c, params, chain_names.read_mcmc_block(run.deck_path) if run else None, run.deck if run else None)
        except (OSError, ValueError):                    # the deck is gone or damaged
            return chain_stats.prior_of(c, params, None, None)

    # -------------------------------------------------------------- numbers
    def burn_of(body, c):
        if body.get("burn") == "suggested":
            return 0 if c.lp is None else chain_stats.suggest_burn(c.lp)
        try:
            burn = int(body.get("burn"))
            if body.get("clip"):                         # a cut from an earlier time: the chain can be shorter now
                burn = min(burn, max(0, len(c.x) - chain_stats.FEWEST))
            if burn != float(body.get("burn")) and not body.get("clip") or not 0 <= burn <= len(c.x) - chain_stats.FEWEST:
                raise ValueError
            return burn
        except (TypeError, ValueError):
            most = max(0, len(c.x) - chain_stats.FEWEST)
            raise HTTPException(400, f"the steps to leave out must be a whole number from 0 to {most}: the chain has {len(c.x)} steps") from None

    def usable(e, c, burn):
        """The chain without the walkers that hold no samples after this cut."""
        try:
            return chain_stats.usable(c, burn)
        except ValueError as x:
            raise HTTPException(400, f"{e['label']}: {x}") from None

    def keep(c, params, name, make):
        """make(), kept with the copy of the chain for as long as the chain, the names and the code are the same."""
        sig = hashlib.sha1(repr([(p.kind, p.level, p.label) for p in params]).encode()).hexdigest()[:8]
        return chain.saved(c, f"{name} {sig} {_CODE}", make)

    def diagnosis(e, c, params, burn, signs):
        return keep(c, params, f"diagnosis {signs} {burn}", lambda: chain_stats.diagnose(c, params, burn, signs))

    @api.post("/chains/{cid}/diagnose")
    def diagnose(cid: str, body: dict = Body(...)):
        e, c = ready(cid)
        burn, signs = burn_of(body, c), body.get("signs", "size")
        params, _ = named(e, c)
        c = usable(e, c, burn)
        try:
            return dict(diagnosis(e, c, params, burn, signs), id=cid, burn=burn, signs=signs)
        except ValueError as x:
            _bad(x)

    def summary(e, c, params, burn, signs, tails):
        def make():
            rows = chain_stats.summary(c, params, burn, signs, tails, None if c.kind == "samples" else diagnosis(e, c, params, burn, signs))
            if priors_of(e, c, params)["state"] == "known":
                follows = chain_stats.sensitivity(chain_stats.select(c, params, burn, signs), c.prior[burn:])
                rows = [dict(r, prior=v) for r, v in zip(rows, follows)]
            return rows
        return keep(c, params, f"summary {signs} {tails} {burn} {_deck_key(run_of(e, c))}", make)

    def derived(e, c, params, burn, tails):
        """The rows with intervals in place of the samples, and what could not be worked out."""
        def make():
            run, notes = run_of(e, c), []
            deck = chain_names.levels_of(run, params)
            fixed = chain_names.fixed_widths(c.param, params, run, deck)
            rows = [dict({k: v for k, v in r.items() if k != "values"}, **chain_stats.intervals(r["values"], tails))
                    for r in chain_stats.derived(c, params, burn, run, deck, fixed, notes)]
            return dict(rows=rows, notes=notes)
        return keep(c, params, f"derived {tails} {burn} {_deck_key(run_of(e, c))}", make)

    def pairs(x, params, by_rank):
        """The strongest pairs, with both kinds of correlation."""
        r, rank = chain_stats.matrix(x, "correlation"), chain_stats.matrix(x, "rank")
        return [dict(a=a, b=b, label_a=params[a].label, label_b=params[b].label, r=float(r[a, b]), rank=float(rank[a, b]))
                for a, b, _ in chain_stats.strongest(rank if by_rank else r)]

    def _deck_key(run):
        return "" if run is None else hashlib.sha1((text_of(run.deck_path) or b"\0gone ") + (run.copy_of or run.deck_path).encode()).hexdigest()[:8]

    @api.post("/table")
    def table(body: dict = Body(...)):
        kind, fmt, opts = body.get("kind"), body.get("format", "json"), body.get("opts") or {}
        chains = body.get("chains")
        if not isinstance(chains, list) or len(chains) != 1 or not isinstance(chains[0], dict):
            raise HTTPException(400, "choose one chain")
        if fmt not in ("json", "csv", "tex"):
            raise HTTPException(400, f"unknown format {fmt!r}")
        o = chain_fig.options(opts if isinstance(opts, dict) else {})
        e, c = ready(str(chains[0].get("id")))
        burn, signs = burn_of(chains[0], c), chains[0].get("signs", "size")
        params, _ = named(e, c)
        whole, c, notes = c, usable(e, c, burn), []
        try:
            if kind == "summary":
                rows, caption = summary(e, c, params, burn, signs, o["tails"]), "Posteriors of the parameters"
            elif kind == "derived":
                d = derived(e, c, params, burn, o["tails"])
                rows, notes, caption = d["rows"], d["notes"], "Total widths, branching ratios and Wigner factors from the posterior"
            elif kind == "matrix" and fmt != "tex":
                x = chain_stats.select(c, params, burn, signs)
                if fmt == "csv":
                    units = [chain_fig.unit_of(p, x[:, :, i], o["unit"]) for i, p in enumerate(params)]
                    text = chain_tables.matrix_csv(chain_stats.matrix(x, o["how"]), params, units, o["how"] == "covariance", diagnosis(e, c, params, burn, signs)["verdict"])
                    return Response(text, media_type="text/csv; charset=utf-8", headers=attachment(f"{str(body.get('name') or o['how']).strip()}.csv"))
                rows, caption = keep(c, params, f"strongest {signs} {burn} {o['how'] == 'rank'}", lambda: pairs(x, params, o["how"] == "rank")), ""
            elif kind == "best" and fmt != "tex":
                b = chain_stats.best(whole)
                if b is None:
                    raise ValueError("this file has no likelihood, so its best sample is not known")
                rows = [dict(label=p.label, unit=p.unit, value=float(v)) for p, v in zip(params, b["values"])]
            else:
                raise ValueError(f"there is no table {kind!r} as {fmt}")
            said = diagnosis(e, c, params, burn, signs)["verdict"]
        except ValueError as x:
            _bad(x)
        rows = chain_tables.in_unit(rows, o["unit"])
        if fmt == "json":
            return dict(id=e["id"], burn=burn, signs=signs, verdict=said, rows=rows, notes=notes)
        text = (chain_tables.to_csv(rows, said) if fmt == "csv" else
                chain_tables.to_latex(rows, said, f"{caption}, {e['label']}.", f"tab:mcmc-{kind}"))
        name = f"{str(body.get('name') or kind).strip()}.{fmt}"
        return Response(text, media_type="text/csv; charset=utf-8" if fmt == "csv" else "text/plain; charset=utf-8", headers=attachment(name))

    # -------------------------------------------------------------- comparisons
    def used(params):
        """The number of parameters that the likelihood depends on: in a chain of widths AZURE2 does not use the sampled norms."""
        widths = any(p.kind in ("width", "anc") for p in params)
        return sum(not (widths and p.kind == "norm") for p in params)

    @api.post("/compare")
    def compare(body: dict = Body(...)):
        """The first chain beside the others, beside a normal fit, and the scores of their models. Widths are compared by their size."""
        chains, opts = body.get("chains"), body.get("opts") or {}
        if not isinstance(chains, list) or not chains or not all(isinstance(i, dict) for i in chains):
            raise HTTPException(400, "choose a chain first")
        if len(chains) > len(chain_fig.COLORS):
            raise HTTPException(400, f"compare at most {len(chain_fig.COLORS)} chains")
        if len({str(i.get("id")) for i in chains}) < len(chains):
            raise HTTPException(400, "a chain cannot be compared with itself")
        o = chain_fig.options(opts if isinstance(opts, dict) else {})
        got, notes = [], []
        for spec in chains:
            e, c = ready(str(spec.get("id")))
            burn, (params, _) = burn_of(spec, c), named(e, c)
            run, c = run_of(e, c), usable(e, c, burn)
            got.append(dict(e=e, c=c, burn=burn, params=params, x=chain_stats.select(c, params, burn, "size"), rows=summary(e, c, params, burn, "size", o["tails"]),
                            run=run if chain_names.levels_of(run, params) else None, verdict=verdict(e, c, params, burn, "size")))
        first = got[0]
        maps = [{i: i for i in range(len(first["params"]))}]
        for g in got[1:]:
            both, by_number = matching(*((v["e"], v["c"], v["params"]) for v in (first, g)))
            maps.append(both)
            if by_number:
                notes.append(f"The decks of {first['e']['label']} and {g['e']['label']} are not known. They have as many levels and channels, at the same "
                             "energies, so their parameters are matched, but only by the number of each level and channel.")
        joint = [{}, *({r["a"]: r for r in chain_stats.two_chains(first["x"], g["x"], sorted(m.items()))} for g, m in zip(got[1:], maps[1:]))]
        shared = []
        for i, p in enumerate(first["params"]):
            if any(i in m for m in maps[1:]):
                unit = chain_tables.in_unit([first["rows"][i]], o["unit"])[0]["unit"]
                values = []
                for g, m, j in zip(got, maps, joint):
                    r = dict(chain_tables.in_unit([g["rows"][m[i]]], unit)[0]) if i in m else None
                    values.append(r and dict({k: r.get(k) for k in ("median", "lo68", "hi68", "lo95", "hi95", "upper95")}, index=m[i],
                                             shift=-j[i]["shift"] if i in j and j[i]["shift"] is not None else None, rhat=j[i]["rhat"] if i in j else None))
                shared.append(dict(index=i, label=p.label, unit=unit, values=values))
        points = [chain_stats.points(g["run"]) if g["run"] else None for g in got]
        table = [dict(id=g["e"]["id"], label=g["e"]["label"], verdict=g["verdict"],
                      **(chain_stats.scores(g["c"], g["burn"], used(g["params"]), n) or {})) for g, n in zip(got, points)]
        same = len(got) > 1 and all(chain_stats.same_data(first["run"], g["run"]) for g in got[1:])
        if len(got) > 1 and not same:
            no_deck = [g["e"]["label"] for g in got if not g["run"]]
            no_output = [g["e"]["label"] for g in got if g["run"] and any(s["n"] is None for s in g["run"].segments()[0])]
            why = ([f"the deck of {' and '.join(no_deck)} is missing or has changed"] if no_deck else []) + \
                  ([f"the output of a calculation with the data is missing for {' and '.join(no_output)}"] if no_output else [])
            notes.append(f"It is not known whether these chains used the same data, because {' and '.join(why)}. Their scores are not compared." if why else
                         "These runs were not fitted to the same data, so their scores cannot be compared.")
        elif same:
            for k in ("aic", "bic", "dic"):
                have = [s[k] for s in table if s.get(k) is not None]
                for s in table:
                    s.setdefault("delta", {})[k] = s[k] - min(have) if s.get(k) is not None and len(have) > 1 else None
        return dict(chains=[dict(id=g["e"]["id"], label=g["e"]["label"], verdict=g["verdict"], burn=g["burn"], n_params=len(g["params"]), color=color)
                            for g, color in zip(got, chain_fig.chain_colors(o))],
                    shared=shared, scores=table, same_data=same, notes=notes, fit=beside_fit(first, body["fit"], o) if body.get("fit") else None)

    def beside_fit(g, run_id, o):
        spec, run = fit_run(g["e"], g["c"], run_id)
        notes, rows = [], []
        for i, f in chain_stats.fit_values(run, g["params"], notes, g["c"].param, run_of(g["e"], g["c"])).items():
            p, v = g["params"][i], g["x"][:, :, i]
            value = abs(f["value"]) if p.kind in chain_names.SIGNED else f["value"]
            rows.append(dict(g["rows"][i], value=value, error=f["error"], note=f["note"], place=float((v[np.isfinite(v)] < value).mean())))
        return dict(run=run_id, label=spec.get("label") or run_id, notes=notes, rows=chain_tables.in_unit(rows, o["unit"]))

    # -------------------------------------------------------------- figures
    def verdict(e, c, params, burn, signs):
        if chain_stats.surely_bad(c, burn):
            return chain_stats.VERDICTS[chain_stats.BAD]
        return diagnosis(e, c, params, burn, signs)["verdict"]

    def asked(body):
        """(view, [Item], chosen parameters, settings) of a request for a figure or a table."""
        view, chains, chosen, opts = body.get("view"), body.get("chains"), body.get("params") or [], body.get("opts") or {}
        if not isinstance(chains, list) or not chains or not all(isinstance(i, dict) for i in chains):
            raise HTTPException(400, "choose a chain first")
        if not isinstance(chosen, list):
            raise HTTPException(400, "params must be a list of columns")
        if not isinstance(opts, dict):
            raise HTTPException(400, "opts must be an object")
        items, o = [], chain_fig.options(opts)
        if view == "compare" and len(chains) > len(chain_fig.COLORS):
            raise HTTPException(400, f"compare at most {len(chain_fig.COLORS)} chains")
        begin = None
        for spec in chains:
            e, c = ready(str(spec.get("id")))
            burn, signs = burn_of(spec, c), spec.get("signs", "size")
            (params, _), whole = named(e, c), c
            c = usable(e, c, burn)
            shown = whole if view in ("trace", "likelihood") else c
            x = chain_stats.select(shown, params, 0 if view == "trace" else burn, signs)
            items.append(chain_fig.Item(e["label"], shown, params, x, burn, verdict(e, c, params, burn, signs) if o["mark"] else None, dict(signs=signs)))
            extra = items[-1].extra
            if view == "compare":
                begin = begin or (e, c, params)
                extra["match"] = matching(begin, (e, c, params))[0]
            if view in ("posterior", "compare") and o["fit"] and len(items) == 1:
                extra["fit"] = fit_lines(e, c, params, signs, fit_run(e, c, body["fit"])[1] if body.get("fit") else run_of(e, c))
            if view == "posterior":
                if o["prior"]:
                    extra["priors"] = priors_of(e, c, params)["gauss"]
                if o["wigner"]:
                    run = run_of(e, c)
                    extra["wigner"] = chain_stats.wigner_limits(c, params, burn, run, chain_names.levels_of(run, params))
        return view, items, chosen, opts

    @api.get("/styles")
    def list_styles():
        return _load_styles()[0]

    @api.put("/styles")
    def save_style(body: dict = Body(...)):
        """A look under a name; one of that name is replaced."""
        name, look = body.get("name"), body.get("look")
        name = name.strip() if isinstance(name, str) else ""
        if not name or len(name) > 60 or not name.isprintable():
            raise HTTPException(400, "give the style a name of up to 60 characters")
        if name.lower() in [s["name"].lower() for s in chain_look.READY]:
            raise HTTPException(400, f"'{name}' is one of the ready styles: choose another name")
        if not isinstance(look, dict):
            raise HTTPException(400, "look must be an object")

        def f(old):
            others = [s for s in old if s["name"] != name]
            if len(others) >= MOST_STYLES:
                raise HTTPException(400, f"there are already {MOST_STYLES} styles: delete one first")
            return others + [dict(name=name, look=chain_look.look_of(look))]
        return _change_styles(f)

    @api.delete("/styles")
    def delete_style(name: str):
        def f(old):
            if name not in [s["name"] for s in old]:
                raise HTTPException(404, f"no style '{name}'")
            return [s for s in old if s["name"] != name]
        return _change_styles(f)

    @api.post("/figure")
    def figure(body: dict = Body(...)):
        try:
            image, info = chain_fig.draw(*asked(body))
        except ValueError as e:
            _bad(e)
        return dict(info, image=base64.b64encode(image).decode())

    @api.post("/export")
    def export(body: dict = Body(...)):
        fmt = body.get("format", "pdf")
        try:
            data, _ = chain_fig.draw(*asked(body), fmt, float(body.get("dpi") or 300))
        except (TypeError, ValueError) as e:
            _bad(e)
        return Response(data, media_type=chain_fig.FORMATS[fmt], headers=attachment(f"{str(body.get('name') or 'mcmc').strip()}.{fmt}"))

    return api
