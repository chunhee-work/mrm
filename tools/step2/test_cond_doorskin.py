#!/usr/bin/env python3
"""Round 2 (b22, 2026-12-26) mistakes: conditions of estfill.mjs cond(), and Doorskin R for a replaced door:  python3 tools/step2/test_cond_doorskin.py"""
import json, os, subprocess, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import labour_rules
EST = os.path.join(HERE, "..", "mrm-bot", "estfill.mjs")
JS = """const s=require('fs').readFileSync(process.argv[1],'utf8');let i=s.indexOf('function cond('),b=i,d=0;for(;i<s.length;i++){if(s[i]==='{')d++;if(s[i]==='}'&&--d===0)break;}
eval('globalThis.C='+s.slice(b,i+1));console.log(JSON.stringify(JSON.parse(process.argv[2]).map(n=>C(n))))"""


def cond(*names):
    return json.loads(subprocess.run(["node", "-e", JS, EST, json.dumps(names)], capture_output=True, text=True, check=True).stdout)


class Cond(unittest.TestCase):
    def test_bracket_text_does_not_decide(self):   # CDS7190: a bent boot lid was saved as Broken
        self.assertEqual(cond("Boot Lid [W spoiler hole]", "Boot Lid", "Spoiler Rear [Bootlid]"), ["Bent", "Bent", "Broken"])

    def test_splashshield_in_one_word(self):   # NDF9335
        self.assertEqual(cond("Boot Floor Splashshield", "Engine Splash Shield", "Boot Floor"), ["Broken", "Broken", "Bent"])

    def test_tow_eye_cover_is_plastic(self):   # CFG7046 CX-30 2026-12-31: the round lid in the bumper was saved as Bent
        self.assertEqual(cond("Towing Eye Rear [Cover,RH]", "Towing Eye Front Cover", "Towing Eye Front [Type-B,TYPE-A]"), ["Broken", "Broken", "Bent"])

    def test_the_rest_is_as_before(self):
        self.assertEqual(cond("Bumper Rear Cover [w/out Rev. sensor hole]", "Bumper Rear Sensor [RH]", "Lamp Assembly Rear LH (tts) [outer]", "Bumper Front Retainer/Guide RH", "Door Glass Quarter Front RH (tts) [Frt. corner]"),
                         ["Broken", "Cut", "Cracked", "Bracket cracked", "Cracked"])


class Doorskin(unittest.TestCase):
    CAT = {"cat": [["1@a", "RFD000 [All] Door Front RH (670)", ""], ["1@b", "RRD000 [All] Door Rear RH (675)", ""], ["1@c", "RM0051 [All] Door Rear Hinge Lower RH (679)", ""]],
           "labs": [["Doorskin Front RH", ""], ["Doorskin Rear RH", ""], ["Doorskin Front LH", ""], ["Door Front RH", ""]]}

    def test_every_replaced_door_gets_it(self):   # RP4115
        P = {"CP": ["1@a", "1@b"], "N": [], "R": []}
        self.assertEqual(labour_rules.doorskins(P, self.CAT), ["Doorskin Front RH", "Doorskin Rear RH"]); self.assertEqual(P["R"], ["Doorskin Front RH", "Doorskin Rear RH"])
        self.assertEqual(labour_rules.doorskins(P, self.CAT), [])

    def test_no_door_no_label_or_already_n(self):
        self.assertEqual(labour_rules.doorskins({"CP": ["1@c"], "N": [], "R": []}, self.CAT), [])
        self.assertEqual(labour_rules.doorskins({"CP": ["1@a"], "N": ["Doorskin Front RH"], "R": []}, self.CAT), [])
        self.assertEqual(labour_rules.doorskins({"CP": ["1@a"], "N": [], "R": []}, {"cat": self.CAT["cat"], "labs": []}), [])


if __name__ == "__main__":
    unittest.main()
