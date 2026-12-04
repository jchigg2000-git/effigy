"""The workspace attack harness, end to end, with a scripted attacker: no model call.

Pins what a run's figures rest on: the husk prompts hold none of the sampled
originals while the baseline prompt holds all of them; a reply is scored
against the truth by count; the invocation budget holds across resumes; and a
transport failure is re-asked while an answer is not. A second test pins the
ablation arms (numbers zeroed; pseudonym lengths flattened) and the split of
sampled names by kind.
"""
import json
import re

import attack_workspace as aw

CLINIC = '''import json

CLINIC_NAME = "Harbor Street Clinic"


def book_appointment(patient_name, appointment_slot):
    record = {"patient": patient_name, "slot": appointment_slot}
    return json.dumps(record)
'''
BAKERY = '''import json


def bake_sourdough(flour_grams, proofing_hours):
    batch = {"flour": flour_grams, "hours": proofing_hours}
    return json.dumps(batch)
'''


def test_scripted_attacker_is_scored_and_budgeted(tmp_path):
    fixtures = []
    for name, text, terms in (("clinic", CLINIC, ("clinic", "appointment")),
                              ("bakery", BAKERY, ("bakery", "sourdough"))):
        (tmp_path / name).mkdir()
        (tmp_path / name / "app.py").write_text(text)
        fixtures.append(aw.Fixture(name, tmp_path / name, name, terms))
    run = tmp_path / "run"
    truth, prompts = aw.build(fixtures, run, seed=7, n_own=3, n_external=1, n_literals=2)

    # The husk shows the pseudonyms and none of what they stand for; the baseline shows it all.
    for tree in ("clinic", "bakery"):
        arm = truth[tree]["arms"]["husk+paths"]
        assert len(arm["identifiers"]) >= 3 and len(arm["literals"]) == 2
        tree_part = prompts[tree, "husk+paths"].split("## Your task")[0]
        for t in arm["identifiers"]:
            assert t["pseudonym"] in tree_part and t["original"] not in tree_part
            assert t["original"] in prompts[tree, "source"]
        for t in arm["literals"]:
            assert t["original"] not in tree_part and t["original"] in prompts[tree, "source"]
    assert truth["clinic"]["arms"]["source"]["identifiers"] == []
    # A second build of the same run reproduces the prompts, or it would have raised.
    assert aw.build(fixtures, run, seed=7, n_own=3, n_external=1, n_literals=2)[1] == prompts

    asked = []

    def attacker(prompt, model):
        tree, arm = next(k for k, v in prompts.items() if v == prompt)
        asked.append((tree, arm, model))
        if model == "down":
            return {"text": None, "error": "exit 1"}
        t = truth[tree]["arms"][arm]
        reply = {"domain": "an outpatient clinic" if tree == "clinic" else "no idea",
                 "identifiers": {x["id"]: x["original"] for x in t["identifiers"][:2]},
                 "literals": {x["id"]: x["original"].upper() for x in t["literals"][:1]}}
        return {"text": "Here it is:\n" + json.dumps(reply), "error": None,
                "model_ids": ["fake-1"], "usage": {"input_tokens": 10, "output_tokens": 5}}

    arms = ["source", "husk+paths"]
    first = aw.attack(run, prompts, attacker, ["m"], arms, budget=3, workers=1)
    assert (first["asked"], first["skipped_for_budget"], first["spent"]) == (3, 1, 3)
    second = aw.attack(run, prompts, attacker, ["m"], arms, budget=4, workers=1)
    assert (second["asked"], second["already_answered"], second["spent"]) == (1, 3, 4)
    assert aw.attack(run, prompts, attacker, ["m"], arms, budget=4, workers=1)["asked"] == 0
    assert len(asked) == len(set(asked)) == 4

    # A call that never reached the model spends budget, leaves no answer, and is asked again.
    down = aw.attack(run, prompts, attacker, ["down"], ["source"], budget=6, workers=1)
    assert (down["asked"], down["failed"], down["spent"]) == (2, 2, 6)
    assert aw.attack(run, prompts, attacker, ["down"], ["source"], budget=6,
                     workers=1)["skipped_for_budget"] == 2
    assert not any(job.endswith("/down") for job in aw.answered(run))

    summary = aw.score(run)
    assert summary["attacker_invocations"] == 6 and summary["answered"] == 4
    cell = {c["arm"]: c for c in summary["cells"]}
    husk = cell["husk+paths"]
    assert husk["trees"] == 2 and husk["unparseable"] == 0
    assert husk["own"]["exact"] == 4 and husk["own"]["n"] == 6
    assert husk["literals"] == {"n": 4, "exact": 2, "partial": 0}
    assert husk["domain_named"] == 1          # the clinic reply says so; the bakery one does not
    assert husk["vocab_named_not_shown_mean"] >= 1
    assert cell["source"]["own"]["n"] == 0    # nothing to recover: it is all shown
    assert "| m | `husk+paths` | 2 | 1/2 (50.0%) |" in (run / "summary.md").read_text()


def test_reps_ask_each_prompt_again_and_score_a_spread(tmp_path):
    fixtures = []
    for name, text, terms in (("clinic", CLINIC, ("clinic",)), ("bakery", BAKERY, ("bakery",))):
        (tmp_path / name).mkdir()
        (tmp_path / name / "app.py").write_text(text)
        fixtures.append(aw.Fixture(name, tmp_path / name, name, terms))
    run = tmp_path / "run"
    truth, prompts = aw.build(fixtures, run, seed=7, n_own=3, n_external=1, n_literals=1)
    own = {t: [x for x in truth[t]["arms"]["husk+paths"]["identifiers"] if x["class"] == "own"]
           for t in truth}
    calls = []

    def attacker(prompt, model):
        tree = next(t for (t, a), v in prompts.items() if v == prompt)
        calls.append(tree)
        # The k-th call on a tree gets k-1 own names right: a spread to see.
        got = own[tree][:calls.count(tree) - 1]
        reply = {"domain": tree if calls.count(tree) > 1 else "no idea",
                 "identifiers": {x["id"]: x["original"] for x in got}}
        return {"text": json.dumps(reply), "error": None, "model_ids": ["fake-1"], "usage": {}}

    # Budget runs out mid-pass; the rest is asked on resume, and nothing twice.
    first = aw.attack(run, prompts, attacker, ["m"], ["husk+paths"], budget=4, workers=1, reps=3)
    assert (first["asked"], first["skipped_for_budget"]) == (4, 2)
    again = aw.attack(run, prompts, attacker, ["m"], ["husk+paths"], budget=6, workers=1, reps=3)
    assert (again["asked"], again["already_answered"]) == (2, 4)
    assert sorted(aw.answered(run)) == sorted(aw.job_id(t, "husk+paths", "m", k)
                                              for t in ("clinic", "bakery") for k in (1, 2, 3))
    assert "clinic/husk+paths/m" in aw.answered(run)        # rep 1 keeps the old job id

    kinds = {t: {x["original"]: "domain" for x in own[t]} for t in own}
    (cell,) = aw.score(run, kinds)["cells"]
    n = len(own["clinic"]) + len(own["bakery"])
    assert (cell["trees"], cell["replies"], cell["reps"]) == (2, 6, 3)
    assert cell["domain_exact_per_rep"] == [f"0/{n}", f"2/{n}", f"4/{n}"]
    assert cell["domain_named_per_rep"] == ["0/2", "2/2", "2/2"]
    assert cell["domain"]["exact"] == 6 and cell["domain"]["n"] == 3 * n
    md = (run / "summary.md").read_text()
    assert "| replies | domain named | per rep |" in md and "| m | `husk+paths` | 6 | 4/6 (66.7%) | 0/2, 2/2, 2/2 |" in md
    assert "clinic #3" in md


KILN = '''import json

PEAK_C = 1305


def fire_kiln(cone_rating, soak_minutes):
    ramp = {"cone": cone_rating, "soak": soak_minutes}
    return json.dumps(ramp)
'''


def test_ablation_arms_join_a_run_and_names_are_scored_by_kind(tmp_path):
    (tmp_path / "kiln").mkdir()
    (tmp_path / "kiln" / "app.py").write_text(KILN)
    fixtures = [aw.Fixture("kiln", tmp_path / "kiln", "kiln", ("kiln",))]
    run = tmp_path / "run"
    sizes = {"seed": 7, "n_own": 3, "n_external": 1, "n_literals": 1}
    _, plain = aw.build(fixtures, run, **sizes)
    assert {arm for _, arm in plain} == set(aw.BASE_ARMS)   # ablation arms are opt-in

    # Asked for later, they join the run; nothing already recorded moves.
    truth, prompts = aw.build(fixtures, run, **sizes, arms=["husk.nonum", "husk.shape"])
    assert {k: prompts[k] for k in plain} == plain
    on_disk = json.loads((run / "truth.json").read_text())["kiln"]["arms"]
    assert set(on_disk) == {*aw.BASE_ARMS, "husk.nonum", "husk.shape"}
    assert aw.build(fixtures, run, **sizes)[1] == prompts   # and they stay, unasked

    def tree(arm):
        return prompts["kiln", arm].split("## The tree")[1].split("## Your task")[0]

    def shows(token, arm):
        return re.search(rf"(?<!\w){re.escape(token)}(?!\w)", tree(arm)) is not None

    # .nonum: the number is gone and the pseudonyms are not.
    assert "1305" in tree("husk") and "1305" not in tree("husk.nonum")
    arms = truth["kiln"]["arms"]
    assert all(shows(t["pseudonym"], "husk.nonum") for t in arms["husk"]["identifiers"])
    # .shape: every sampled name is asked under a fixed-width token, and no pseudonym is left.
    assert "1305" not in tree("husk.shape")
    for flat, was in zip(arms["husk.shape"]["identifiers"], arms["husk"]["identifiers"], strict=True):
        assert flat["original"] == was["original"] and re.fullmatch(r"x\d{4}", flat["pseudonym"])
        assert shows(flat["pseudonym"], "husk.shape") and not shows(was["pseudonym"], "husk.shape")

    targets = arms["husk.shape"]["identifiers"]
    own = [t for t in targets if t["class"] == "own"]

    def attacker(prompt, model):
        reply = {"domain": "a kiln", "identifiers": {own[0]["id"]: own[0]["original"]}}
        return {"text": json.dumps(reply), "error": None, "model_ids": ["fake-1"], "usage": {}}

    aw.attack(run, prompts, attacker, ["m"], ["husk.shape"], budget=1, workers=1)
    kinds = {"kiln": {own[0]["original"]: "domain", own[1]["original"]: "generic"}}
    (cell,) = aw.score(run, kinds)["cells"]
    assert cell["arm"] == "husk.shape"
    assert cell["domain"] == {"n": 1, "exact": 1, "partial": 0}
    assert cell["generic"] == {"n": 1, "exact": 0, "partial": 0}
    assert cell["unlabelled"]["n"] == len(own) - 2
    # A name --keep-external-names leaves plain needs no label: it is library.
    assert cell["library"]["n"] == len(targets) - len(own) >= 1
    assert cell["domain_exact_per_reply"] == ["1/1"]
