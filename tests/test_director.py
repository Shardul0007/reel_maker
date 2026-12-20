"""Milestone 5: the director (writer + critic) on the free Gemini key, mock by default, at most one rewrite."""
import copy
import json
from pathlib import Path

import pytest

from reelkit import config
from reelkit.director import checks, llm as llmmod
from reelkit.director.brief import Brief
from reelkit.director.run import direct
from reelkit.director.writer import WriterOutput
from reelkit.director.critic import Review
from reelkit.templates import TEMPLATES

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "samples"

BRIEF = {
    "shop": {"name": "Gupta Boutique", "name_local": "गुप्ता बुटीक", "area": "Paschim Vihar, Delhi",
             "whatsapp": "+91 90000 00000", "logo": "logo_test.png", "brand_color": "#7A1F2B"},
    "facts": {"prices": ["Zari blouse ₹2,499"], "offers": ["Diwali: 15% off on blouses"], "claims": []},
    "category": "clothing",
    "product": "maroon zari blouse",
    "theme": "Diwali",
    "images": [
        {"path": "character_wearing_blouse.png", "about": "woman wearing the maroon zari blouse with a saree at a wedding"},
        {"path": "blouse_detail_zari.png", "about": "close-up of the blouse's gold zari embroidery on a dress form"},
        {"path": "blouse_mannequin.png", "about": "the maroon zari blouse on a mannequin, plain background"},
        {"path": "character_plain_blouse.png", "about": "woman holding up a plain beige blouse, unhappy"},
        {"path": "character_holding_blouse.png", "about": "woman in a pink saree next to the blouse on a mannequin"},
        {"path": "character_waving.png", "about": "woman in a pink saree waving at the shop door"},
    ],
}


def brief(**changes) -> Brief:
    b = copy.deepcopy(BRIEF)
    b.update(changes)
    return Brief.model_validate(b)


# ------------------------------------------------------------------ mode: mock unless a real free key and live mode

def test_mock_is_the_default():
    assert isinstance(llmmod.from_env({}), llmmod.MockLLM)
    assert isinstance(llmmod.from_env({"GEMINI_FREE_API_KEY": "AIza-real-looking-key-123456"}), llmmod.MockLLM)


def test_live_needs_a_real_key_or_falls_back_to_mock():
    env = {"PROVIDER_MODE": "live"}
    assert isinstance(llmmod.from_env(env), llmmod.MockLLM)
    for fake in ("", "your-key-here", "PLACEHOLDER", "xxxx", "changeme"):
        assert isinstance(llmmod.from_env({**env, "GEMINI_FREE_API_KEY": fake}), llmmod.MockLLM)
    live = llmmod.from_env({**env, "GEMINI_FREE_API_KEY": "AIza-real-looking-key-123456"}, client=object())
    assert isinstance(live, llmmod.GeminiLLM)


def test_the_key_is_never_shown():
    key = "AIza-real-looking-key-123456"
    live = llmmod.GeminiLLM(key, client=object())
    assert key not in repr(live) and key not in str(live) and key not in json.dumps(live.describe())


def test_env_file_is_read_without_printing(tmp_path, capsys):
    f = tmp_path / ".env"
    f.write_text("# comment\nPROVIDER_MODE=live\nGEMINI_FREE_API_KEY='AIza-abc'\nEMPTY=\n", encoding="utf-8")
    env = config.read_env(f)
    assert env == {"PROVIDER_MODE": "live", "GEMINI_FREE_API_KEY": "AIza-abc", "EMPTY": ""}
    assert "AIza" not in capsys.readouterr().out


# ------------------------------------------------------------------ done when: 10 runs give 10 valid stories

def test_ten_mock_runs_give_ten_valid_stories():
    results = [direct(brief(), S, llmmod.MockLLM(seed=i)) for i in range(10)]
    for r in results:
        assert r.ok, r.problems
        assert r.story.total <= 15.0 and checks.hook_time(r.story) <= 3.0
        assert r.calls == 2 and r.rewrites == 0                    # writer + critic, free
    assert {r.story.template for r in results} == set(TEMPLATES)
    assert len({r.script.hook for r in results}) >= 8               # not the same reel ten times


def test_the_writer_only_picks_templates_the_images_allow():
    one = brief(images=[BRIEF["images"][2]])                        # one product photo
    for i in range(6):
        r = direct(one, S, llmmod.MockLLM(seed=i))
        assert r.ok and r.story.template in ("T3", "T5")
    no_offer = brief(images=[BRIEF["images"][2]], facts={"prices": [], "offers": [], "claims": []})
    for i in range(4):
        assert direct(no_offer, S, llmmod.MockLLM(seed=i)).story.template == "T3"


def test_an_owner_chosen_template_is_kept():
    for i in range(3):
        assert direct(brief(template="T4"), S, llmmod.MockLLM(seed=i)).story.template == "T4"


# ------------------------------------------------------------------ the free checks

def _story(**script_changes):
    r = direct(brief(template="T3"), S, llmmod.MockLLM(seed=1))
    sc = r.script.model_dump()
    sc.update(script_changes)
    return r, sc


def test_brand_names_are_caught_but_not_the_shop_itself():
    assert checks.brand_names("Bilkul Sabyasachi jaisa look", shop="Gupta Boutique") == ["Sabyasachi"]
    assert checks.brand_names("Tanishq se bhi pyaara", shop="Gupta Boutique") == ["Tanishq"]
    assert checks.brand_names("Gupta Boutique ka kaam", shop="Gupta Boutique") == []


def test_claims_need_the_owner():
    b = brief()
    assert checks.unconfirmed_claims("Delhi ka best blouse", b)
    assert checks.unconfirmed_claims("100% pure silk", b)
    assert checks.unconfirmed_claims("Ek din mein ready", b)
    assert checks.unconfirmed_claims("Free home delivery", b)
    assert not checks.unconfirmed_claims("Haath ki zari", b)
    ok = brief(facts={"prices": [], "offers": [], "claims": ["Pure silk", "Ready in ek din mein"]})
    assert not checks.unconfirmed_claims("Pure silk ka blouse, ek din mein ready", ok)


def test_a_late_hook_is_caught():
    r = direct(brief(template="T3"), S, llmmod.MockLLM(seed=0))
    story = r.story.model_copy(deep=True)
    story.scenes[0].captions[0].start = 3.4
    assert any(p.kind == "hook_late" for p in checks.run(story, r.script, brief()))


def test_a_caption_too_big_for_the_safe_zone_is_caught():
    r = direct(brief(template="T3"), S, llmmod.MockLLM(seed=0))
    story = r.story.model_copy(deep=True)
    story.scenes[1].captions[0].text = "Ekdumzabardastkaarigarikanamoona"
    story.scenes[1].captions[0].size = 0.1
    assert any(p.kind == "caption_fit" for p in checks.run(story, r.script, brief()))


def test_a_hook_used_recently_is_caught():
    r = direct(brief(), S, llmmod.MockLLM(seed=0))
    again = brief(recent_hooks=[r.script.hook.upper()])
    assert any(p.kind == "repeat_hook" for p in checks.run(r.story, r.script, again))


# ------------------------------------------------------------------ at most one rewrite

class Scripted(llmmod.LLM):
    """A fake model that returns prepared answers in order and records what it was asked."""

    def __init__(self, writer_outputs, reviews):
        self.writer_outputs, self.reviews = list(writer_outputs), list(reviews)
        self.prompts = []

    def generate(self, task, prompt, schema, images=(), context=None):
        self.prompts.append((task, prompt, len(images)))
        return (self.writer_outputs if task == "writer" else self.reviews).pop(0)


def _good(seed=0, template="T3"):
    return llmmod.MockLLM(seed=seed).generate("writer", "", WriterOutput,
                                              context={"brief": brief(template=template)})


def test_a_brand_name_is_rewritten_once_then_passes():
    bad = _good().model_copy(update={"hook": "Sabyasachi jaisa blouse?"})
    fake = Scripted([bad, _good(seed=3)], [Review(ok=True)])
    r = direct(brief(template="T3"), S, fake)
    assert r.ok and r.rewrites == 1 and r.calls == 3
    rewrite_prompt = fake.prompts[1][1]
    assert fake.prompts[1][0] == "writer" and "Sabyasachi" in rewrite_prompt
    assert fake.prompts[2][0] == "critic"


def test_a_script_that_does_not_fit_its_template_is_rewritten():
    sc = _good()
    bad = sc.model_copy(update={"scenes": sc.scenes[:-1]})
    fake = Scripted([bad, _good(seed=2)], [Review(ok=True)])
    r = direct(brief(template="T3"), S, fake)
    assert r.ok and r.rewrites == 1
    assert "slots" in fake.prompts[1][1]


def test_never_more_than_one_rewrite():
    bad = _good().model_copy(update={"hook": "Zara se bhi sasta!"})
    fake = Scripted([bad, bad, bad], [Review(ok=True)])
    r = direct(brief(template="T3"), S, fake)
    assert not r.ok and r.rewrites == 1 and r.calls == 2
    assert any(p.kind == "brand_name" for p in r.problems)


def test_the_critics_problems_reach_the_rewrite_and_the_critic_sees_the_images():
    review = Review(ok=False, problems=[{"where": "detail1", "problem": "caption talks about sleeves, the image shows the neckline",
                                         "fix": "talk about the neckline"}])
    fake = Scripted([_good(), _good(seed=4)], [review])
    r = direct(brief(template="T3"), S, fake)
    assert fake.prompts[1] [0] == "critic" and fake.prompts[1][2] >= 1          # images were attached
    assert fake.prompts[2][0] == "writer" and "neckline" in fake.prompts[2][1]
    assert r.ok and r.rewrites == 1 and r.calls == 3
    assert any("critic not re-run" in n for n in r.notes)


# ------------------------------------------------------------------ the live client's request (no network)

class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def generate_content(self, model, contents, config):
        self.calls.append((model, contents, config))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return FakeResponse(a)


class FakeClient:
    def __init__(self, answers):
        self.models = FakeModels(answers)


class Busy(Exception):
    code = 429


def test_gemini_asks_for_json_in_the_schema_and_parses_it():
    review = Review(ok=True).model_dump_json()
    client = FakeClient([review])
    g = llmmod.GeminiLLM("AIza-real-looking-key-123456", client=client, model="gemini-3.1-flash-lite")
    out = g.generate("critic", "check this", Review, images=[b"\xff\xd8jpeg-bytes"])
    assert isinstance(out, Review) and out.ok
    model, contents, cfg = client.models.calls[0]
    assert model == "gemini-3.1-flash-lite"
    assert cfg.response_mime_type == "application/json" and cfg.response_json_schema
    assert any(getattr(p, "inline_data", None) is not None for p in contents)
    assert contents[-1] == "check this"


def test_gemini_retries_a_busy_free_tier_then_gives_up(monkeypatch):
    monkeypatch.setattr(llmmod.time, "sleep", lambda s: None)
    review = Review(ok=True).model_dump_json()
    g = llmmod.GeminiLLM("AIza-real-looking-key-123456", client=FakeClient([Busy(), review]))
    assert g.generate("critic", "x", Review).ok
    g = llmmod.GeminiLLM("AIza-real-looking-key-123456", client=FakeClient([Busy(), Busy(), Busy()]))
    with pytest.raises(llmmod.LLMError):
        g.generate("critic", "x", Review)
