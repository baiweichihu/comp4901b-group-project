import unittest

from discard_facts import conflict_options, discard_facts, public_information
from baseline_eff import TILE_INDEX
from eval_discard_facts import summarize
from train_lora import build_examples


def sample(hand, legal, *, rivers=None, melds=None, reach=None, dora=None):
    return {"input": {"self": 0, "tehai": hand.split(), "discards": rivers or [[], [], [], []],
                      "melds": melds or [[], [], [], []], "reach": reach or [False] * 4,
                      "dora_markers": dora or []}, "legal": legal}


class DiscardFactsTest(unittest.TestCase):
    def test_exhausted_wait_and_discard_stays_visible(self):
        row = sample("1m 2m 3m 1p 2p 3p 1s 2s 3s E E E N N", ["N", "1m"],
                     rivers=[[], ["N", "3m"], [], []], dora=["N"])
        facts = discard_facts(row)
        self.assertEqual(facts["N"], [1, 0, []])
        self.assertEqual(facts["1m"], [1, 7, []])

    def test_red_and_multiple_riichi(self):
        row = sample("1m 2m 3m 1p 2p 3p 1s 2s 3s E E E 5pr N", ["5p", "N"],
                     rivers=[[], ["5p", "N"], ["5p"], ["N"]],
                     reach=[True, True, True, False])
        facts = discard_facts(row)
        self.assertEqual(facts["5p"][2], [1, 2])
        self.assertEqual(facts["N"][2], [1])

    def test_kakan_and_hidden_ankan(self):
        row = sample("1m 2m", ["1m"], melds=[
            [], [{"type": "pon", "tiles": ["5p"] * 3, "from": 3},
                 {"type": "kakan", "tiles": ["5p"] * 3 + ["5pr"], "from": 1}],
            [{"type": "ankan", "tiles": None}], [],
        ])
        counts, rivers = public_information(row["input"])
        self.assertEqual(sum(counts), 4)
        self.assertEqual(counts[TILE_INDEX["5p"]], 4)
        self.assertEqual(rivers[3], set())

    def test_called_tiles_are_visible_but_not_river_genbutsu(self):
        row = sample("1m 2m 3m 1p 2p 3p 1s 2s 3s E E E 5pr N", ["5p", "N"],
                     reach=[False, True, False, False], rivers=[[], ["N"], [], []],
                     melds=[[], [], [{"type": "pon", "tiles": ["5p"] * 3, "from": 1}], []])
        self.assertEqual(public_information(row["input"])[0][TILE_INDEX["5p"]], 3)
        self.assertEqual(discard_facts(row)["5p"][2], [])
        self.assertEqual(discard_facts(row)["N"][2], [1])

    def test_open_hand_counts_and_after_discard_shanten(self):
        row = sample("1p 2p 3p 1s 2s 3s E E E N N", ["N"],
                     melds=[[{"type": "chi", "tiles": ["1m", "2m", "3m"], "from": 3}],
                            [], [], []])
        self.assertEqual(discard_facts(row), {"N": [1, 2, []]})

    def test_matched_training_excludes_oversized_pair_from_both_inputs(self):
        class Choice:
            @staticmethod
            def choice(text, options, name):
                return type("Question", (), {"options": options})()

        def tokenizer(text, add_special_tokens):
            return {"input_ids": list(range(4 if "discard_facts" in text else 1))}

        def prompt(state, question, order, labels):
            return type("Prompt", (), {"system": "", "user": state})()

        row = sample("1m 2m 3m 1p 2p 3p 1s 2s 3s E E E N N", ["N"])
        row.update(game_id="game", kyoku_index=0, label="N", meta={"disc_seq": 1})
        for with_facts in (False, True):
            args = ([row], tokenizer, Choice, prompt, lambda _, system, user: user, lambda _: ["A"])
            examples, skipped = build_examples(*args, 3, with_facts=with_facts, match_inputs=True)
            self.assertEqual(examples, [])
            self.assertEqual(skipped["too_long"], 1)
            examples, skipped = build_examples(*args, 4, with_facts=with_facts, match_inputs=True)
            self.assertEqual(examples[0]["key"], ("game", 0, 0, 1))
            self.assertEqual(len(examples[0]["ids"]), 4 if with_facts else 1)

    def test_conflict_keeps_all_ukeire_ties_regardless_of_shanten(self):
        row = sample("", [], reach=[False, True, True, False])
        facts = {"1m": [0, 10, [1]], "2m": [1, 10, [1, 2]],
                 "3m": [0, 9, [1, 2]], "4m": [0, 8, []]}
        maximum, safe = conflict_options(row, facts)
        self.assertEqual(maximum, {"1m", "2m"})
        self.assertEqual(safe, {"2m", "3m"})
        scored = dict(conflict=True, maximum=maximum, safe=safe, label="2m", b0="1m")
        report = summarize([scored] * 4, list(facts))["conflict"]
        self.assertEqual(list(report["with_safe"].values()), [1, 1, 1, 1])
        self.assertEqual(sum(report["without_safe"].values()), 0)
        scored = dict(scored, safe=set())
        report = summarize([scored] * 4, list(facts))["conflict"]
        self.assertEqual(report["without_safe"]["dangerous_max"], 2)


if __name__ == "__main__":
    unittest.main()
