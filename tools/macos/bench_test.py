"""Supervisor tests. Never launch CE, access a real profile or connect to Android."""
from contextlib import redirect_stdout
import fcntl
import io
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bench
from ce_hooks import ANDROID_LINKS, CITY, DIE, DODGE, DUEL, IMG_LIST, IMG_MEMBER, RECEIVE, visual_hooks
import scenes


class BenchTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_street_take_matches_its_actor_and_game_camera(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = ["street ms=11 camera=game across=0",
                 "duel_spawn ms=20 model=2fb107c1 street=1 across=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        duel.check_view(events, "along", "factory")
        with self.assertRaises(ValueError):
            duel.check_view(events, "along", "factory", sleeve=True)
        repair = dict(events, duel_spawn=[dict(events["duel_spawn"][0], sleeve="1")])
        duel.check_view(repair, "along", "factory", sleeve=True)
        repair["duel_sleeve"] = [dict(ms="2330")]
        duel.check_view(repair, "along", "factory", sleeve=True)
        with self.assertRaises(ValueError):
            duel.check_view(repair, "along", "factory")
        with self.assertRaises(ValueError):
            duel.check_view(dict(events, duel_sleeve=repair["duel_sleeve"]), "along", "factory")
        for view, actor in (("across", "factory"), ("along", "builder"), (None, "factory")):
            with self.assertRaises(ValueError):
                duel.check_view(events, view, actor)
        for wrong in (dict(camera="fixed"), dict(across="1"), dict(ms=21)):
            with self.assertRaises(ValueError):
                duel.check_view({**events, "street": [{**events["street"][0], **wrong}]},
                                "along", "factory")

    def test_combat_take_must_match_player_and_camera_options(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "street ms=11 camera=game across=0",
            "duel_spawn ms=20 model=2fb107c1 street=1 across=0 hold=1 guard=3",
            "duel_guard ms=1300 live=1 applied=5", "duel_fall ms=2400 t=0",
            "duel_target ms=2400 held=1 same=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        duel.check_view(events, "along", "factory", True, 3)
        with self.assertRaises(ValueError):
            duel.check_view(events, "along", "factory")
        for change in (dict(duel_guard=[]), dict(duel_target=[]), dict(duel_target=[dict(held="0")])):
            with self.assertRaises(ValueError):
                duel.check_view({**events, **change}, "along", "factory", True, 3)
        spawn = dict(events["duel_spawn"][0], run_in="1", guard="7", hold="0")
        changes = dict(duel_spawn=[spawn], duel_guard=[dict(approach="1"), dict(approach="0")])
        duel.check_view({**events, **changes}, "along", "factory", guard_motion=7, run_in=True)
        with self.assertRaises(ValueError):
            duel.check_view({**events, **changes}, "along", "factory", guard_motion=7)
        changes["duel_guard"].reverse()
        with self.assertRaisesRegex(ValueError, "repeated approach"):
            duel.check_view({**events, **changes}, "along", "factory", guard_motion=7, run_in=True)
        jab = dict(ms=1370, other="fb079a68", changed="1", rate="16.00", site="start", npc="0")
        for mode, change in [(8, {}), (8, {"other":"12bf2c27"}), (3, {}), (8, {"other":"0"}),
                             (8, {"rate":"1000.00"}), (8, {"site":"late"}), (8, {"npc":"1"}),
                             (8, {"npc":"1","other":"9f660a0b"}), (8, {"other":"c43ca0e8"})]:
            take = dict(events, duel_spawn=[dict(spawn, guard=str(mode), run_in="0")],
                        duel_receive=[dict(jab, **change)])
            if mode == 8 and (not change or change.get("other") in ("12bf2c27","9f660a0b")):
                duel.check_view(take, "along", "factory", guard_motion=mode)
            else:
                with self.assertRaisesRegex(ValueError, "incoming jab"):
                    duel.check_view(take, "along", "factory", guard_motion=mode)

    def test_only_the_next_pair_of_tasks_can_use_a_live_mutual_hit(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        guards = [dict(ms=t, live="1") for t in (210, 243, 276)]
        rows = [dict(ms=210, hp="176,192"), dict(ms=243, hp="169,183", moves="9c896fef,f8ca225d"),
                dict(ms=276)]
        pair = [dict(ms=276, hit="243", npc=n, result="027479ca", changed="1", rate="16") for n in "01"]
        take = dict(duel=rows, duel_guard=guards, duel_trade=pair)
        duel.check_trades(take, 16)
        duel.check_trades(dict(take, duel_trade=pair[:1]), 24)
        with self.assertRaises(ValueError):
            duel.check_trades(take, 8)
        for bad in (dict(duel_trade=pair*2), dict(duel_guard=guards[1:]),
                    dict(duel_trade=[dict(pair[0], rate="1000")]), dict(duel_trade=[dict(pair[1], ms=277)]),
                    dict(duel_trade=[dict(pair[1], result="94a590b3")])):
            with self.assertRaises(ValueError):
                duel.check_trades({**take, **bad}, 16)
        for hp in ("176,183", "169,192", "99,183", "169,0"):
            with self.assertRaises(ValueError):
                duel.check_trades(dict(take, duel=[rows[0],dict(rows[1],hp=hp),rows[2]]), 16)

    def test_street_placement_uses_both_pools_at_both_ends(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        name = "BM_NY_FIRE_H.wft"
        scans = [dict(ms=t,model="57f336ca",objects="1",dummies="1") for t in (220,15250)]
        prop = dict(ms=220,model="57f336ca",dummy="1",handle="230",x="10",y="11",z="12")
        events = dict(city_start=[dict(ms=220)],city_end=[dict(ms=15250)],street_scan=scans)
        self.assertEqual(duel.street_props(events,name), [])
        repeat = [prop,dict(prop,dummy="0"),dict(prop,ms=15250)]
        self.assertEqual(duel.street_props(dict(events, street_prop=repeat),name), repeat)
        for bad in (dict(street_scan=scans[:1]), dict(street_scan=[scans[0],dict(scans[1],objects="0")]),
                    dict(street_prop=[prop]*2), dict(street_prop=[dict(prop,ms=302)]),
                    dict(street_prop=[dict(prop,x="nan")]), dict(street_prop=[dict(prop,model="c1981076")])):
            with self.assertRaises(ValueError):
                duel.street_props({**events, **bad}, name)

    def test_recorded_exchange_stops_at_low_health_only_after_breaking_combat(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        rows = [dict(ms=15, fight="10", hp="193,100"), dict(ms=48, fight="11", hp="193,99"),
                dict(ms=81, fight="10", hp="193,99"), dict(ms=5581, fight="00", hp="193,89")]
        data = dict(duel=rows, duel_key=[dict(ms=48)], duel_watch=[dict(ms=81, held="0")])
        self.assertEqual(duel.exchange_watch(data), dict(start=81, elapsed=5500))
        held = dict(data, duel_watch=[dict(ms=81, held="1")])
        self.assertEqual(duel.exchange_watch(held, True), dict(start=81, elapsed=5500))
        for bad in (held, dict(data, duel_watch=[]), dict(data, duel_watch=data["duel_watch"]*2),
                    dict(data, duel_watch=[dict(ms=48, held="0")]),
                    dict(data, duel=rows[:-1]+[dict(rows[-1], ms=5580)]),
                    dict(data, duel_key=[dict(ms=81)]), dict(data, duel_key=[dict(ms=379)])):
            with self.assertRaises(ValueError):
                duel.exchange_watch(bad)
        self.assertIsNone(duel.exchange_watch(dict(duel=rows[:2])))
        self.assertIsNone(duel.exchange_watch(dict(duel=[dict(rows[2], hp="193,0")])))
        self.assertIsNone(duel.exchange_watch(dict(duel=rows, duel_fall=[dict(ms=81)])))
        # A left hook can leave the other fighter at 99, still targeted,
        # and already out of combat before the scripted second Y is due.
        dropped = dict(duel=[dict(ms=211443, fight="11", hp="196,99", lock="1"),
                             dict(ms=211476, fight="10", hp="196,99", lock="1"),
                             dict(ms=216976, fight="00", hp="196,99", lock="0")],
                       duel_key=[], duel_watch=[dict(ms=211476, held="0")])
        self.assertEqual(duel.exchange_watch(dropped)["start"], 211476)
        with self.assertRaisesRegex(ValueError, "input after end of exchange"):
            duel.exchange_watch(dict(dropped, duel_key=[dict(ms=211610, key="3")]))
        short = dict(data, duel=rows[:3]+[dict(rows[-1], hp="55,99", ms=114)])
        self.assertEqual(duel.exchange_watch(short)["elapsed"], 33)

    def test_first_hit_respects_lock_stance_and_the_incoming_player_task(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        guards = [dict(ms=210,live="0",entry="1"),dict(ms=243,live="1")]
        for own,other,fight,lock,result in (("00000000","34d37bbd","01","0","5ce748e1"),
                                             ("00000000","fb079a68","01","0","320c2c27"),
                                             ("00000000","f8ca225d","01","0","027479ca"),
                                             ("00000000","f8ca225d","01","1","027479ca"),
                                             ("00000000","14134882","01","1","93ea53db"),
                                             ("5f7c662e","34d37bbd","11","1","5ce748e1")):
            hit = dict(ms=210,hp="192,200",d=".565",fight=fight,lock=lock,moves=own+","+other)
            task = dict(ms=243,hit="210",npc="0",result=result,changed="1",rate="16")
            def sample(h, row):
                return dict(duel=[h,dict(ms=243)],duel_guard=guards,duel_trade=[row])
            duel.check_trades(sample(hit,task), 64)
            duel.check_trades(sample(hit,task), 127)
            if other != "f8ca225d":
                with self.assertRaises(ValueError):
                    duel.check_trades(sample(dict(hit,lock=str(1-int(lock))),task), 64)
            for mode,h,row in ((63,hit,task), (64,dict(hit,fight="11",moves="00000000,f8ca225d"),task),
                               (64,dict(hit,fight="10"),task), (64,dict(hit,hp="99,200"),task),
                               (64,dict(hit,d="3.1"),task), (64,hit,dict(task,npc="1")),
                               (64,hit,dict(task,ms=244)), (64,hit,dict(task,result="00000000"))):
                with self.assertRaises(ValueError):
                    duel.check_trades(sample(h,row), mode)

    def test_interrupted_moves_only_blend_the_player_when_the_other_health_is_unchanged(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        guards = [dict(ms=t, live="1") for t in (210, 243, 276)]
        for moves, result in (("9c896fef,f8ca225d","027479ca"), ("027479ca,e7ed0493","bfeb0ffb"),
                              ("bfeb0ffb,ec7d2427","94a590b3"), ("41b7e5cd,220ddb00","c9a8d740")):
            hit = dict(ms=243, hp="169,192", moves=moves)
            task = dict(ms=276, hit="243", npc="0", result=result, changed="1", rate="16")
            def sample(h, task):
                return dict(duel=[dict(ms=210, hp="176,192"), h, dict(ms=276)],
                            duel_guard=guards, duel_trade=[task])
            duel.check_trades(sample(hit,task), 32)
            duel.check_trades(sample(hit,task), 63)
            duel.check_trades(sample(hit,dict(task,npc="1", changed="0", rate="1000")), 32)
            for mode, change, row in ((16,hit,task), (32,hit,dict(task,npc="1")),
                                      (32,dict(hit,moves="00000000,f8ca225d"),task),
                                      (32,dict(hit,hp="169,191"),task), (32,dict(hit,hp="169,193"),task),
                                      (32,dict(hit,hp="176,192"),task), (32,hit,dict(task,result="00000000"))):
                with self.assertRaises(ValueError):
                    duel.check_trades(sample(change,row), mode)

    def test_second_hit_only_blends_the_opponent_after_a_standing_hook(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        # ff-chain-c2. Both the player recoil and target transition can
        # start in this update. Only the latter should get a new rate.
        hit = dict(ms=214676, hp="174,176", moves="c4cf6699,bfeb0ffb", lock="1", fight="11", d=".980")
        task = dict(ms=214709, hit="214676", npc="1", result="94a590b3", changed="1", rate="16")
        def sample(row, start):
            return dict(duel=[dict(ms=214643,hp="174,189"), row, dict(ms=214709)],
                        duel_guard=[dict(ms=t,live="1") for t in (214643,214676)],
                        duel_trade=[dict(task,npc="0",changed="0",result="c0faa555"), start])
        duel.check_trades(sample(hit,task), 128)
        duel.check_trades(sample(dict(hit,hp="174,125"),task), 255)
        left = dict(hit,moves="ec87d52a,41b7e5cd")
        duel.check_trades(sample(left,dict(task,result="c9a8d740")), 128)
        for mode, row, start in ((127,hit,task), (128,dict(hit,lock="0"),task),
                                 (128,dict(hit,fight="10"),task), (128,dict(hit,d="3.0"),task),
                                 (128,dict(hit,hp="174,124"),task), (128,dict(hit,hp="174,189"),task),
                                 (128,dict(hit,hp="173,176"),task), (128,hit,dict(task,npc="0")),
                                 (128,left,task), (128,hit,dict(task,ms=214710)),
                                 (128,hit,dict(task,result="c9a8d740"))):
            with self.assertRaises(ValueError):
                duel.check_trades(sample(row,start), mode)

    def test_street_activity_needs_real_start_end_and_matched_mode(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=0 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "street ms=11 camera=game across=0", "city_start ms=55 name=sign mode=2 across=0",
            "sign_touch ms=399 phase=1 armed=0", "sign_touch ms=770 phase=2 armed=0",
            "city_end ms=15080 t=15025 applied=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        report = duel.city_result(events, "along", "sign", 2)
        self.assertEqual(report["sign_contacts"], 2)
        self.assertFalse(report["detached"])
        for change in (dict(city_start=[]), dict(city_end=[]), dict(duel_spawn=[{}]),
                       dict(city_end=[dict(ms=15080,t=15025,applied=3)])):
            with self.assertRaises(ValueError):
                duel.city_result({**events, **change}, "along", "sign", 2)
        with self.assertRaises(ValueError):
            duel.city_result(events, "along", "sign", 3)

    def test_ff_emissive_must_have_changed_a_command_during_the_street(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=0 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "street ms=11 camera=game across=0", "city_start ms=55 name=stride mode=0 across=0",
            "ff_emissive ms=55 changed=0", "ff_emissive ms=15080 changed=75",
            "city_end ms=15080 t=15025 applied=0 commands=100"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        first,last = events["ff_emissive"]
        report = duel.city_result(events, "along", "stride", 0, ff_emissive=True)
        self.assertEqual(report["emissive_commands"], 75)
        with self.assertRaises(ValueError):
            duel.city_result(events, "along", "stride", 0)
        for rows in ([], [first], [first,dict(last,changed="0")], [dict(first,ms=0),last],
                     [first,dict(last,ms=15081)], [dict(first,changed="3"),last]):
            with self.assertRaises(ValueError):
                duel.city_result(dict(events,ff_emissive=rows), "along", "stride", 0, ff_emissive=True)

    def test_puddle_keeps_the_road_stock_and_checks_the_same_player_step(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=0 reflections=0", "ripple_start enabled=1", "getup_start enabled=0",
            "city_light hour=21 minute=49 weather=4", "street ms=11 camera=game across=0",
            "city_start ms=55 name=puddle mode=1 across=0",
            "puddle_start ms=55 site=21 material=97 host_frame=2",
            "ripple_contact ms=399 wheel=0 player=1 material=97 active=1 result=created host_frame=12",
            "ripple_submit ms=432 subject=3 player=1 total=1 vertices=6",
            "puddle_end ms=15080 site=21 material=97 crossed=1 host_frame=450",
            "city_end ms=15080 t=15025 applied=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        def result():
            return duel.city_result(events, "along", "puddle", 1)["foot"]
        self.assertTrue(result()["observed"])
        manual = dict(events, city_play=[dict(ms=55)],
                      city_end=[dict(events["city_end"][0],ms=60080,t="60025",commands="0")],
                      puddle_end=[dict(ms=60080,site="21",manual="1",crossed="0",host_frame="1800")])
        def walk(**change):
            return duel.city_result({**manual,**change}, "along", "puddle", 1, hands_on=True)
        self.assertFalse(walk()["crossed"])
        self.assertTrue(walk()["foot"]["observed"])
        self.assertFalse(walk(ripple_contact=[],ripple_submit=[])["foot"]["observed"])
        for bad in (dict(foot_capture=[{}]),dict(ripple_pixels=[{}]),
                    dict(city_end=[dict(manual["city_end"][0],commands="1")]),
                    dict(puddle_end=[dict(manual["puddle_end"][0],manual="0")])):
            with self.assertRaises(ValueError):
                walk(**bad)
        with patch.dict(events["city_start"][0], mode="2"):
            with self.assertRaisesRegex(ValueError,"contrast"):
                duel.city_result(events, "along", "puddle", 2)
            with patch.dict(events["ripple_start"][0], contrast="1"):
                self.assertTrue(duel.city_result(events, "along", "puddle", 2)["foot"]["observed"])
        for kind, change in (("puddle_end", dict(crossed="0")), ("puddle_start", dict(site="22")),
                             ("ripple_submit", dict(vertices="12")), ("weather", dict(reflections="1")),
                             ("weather", dict(gusts="1")), ("ripple_start", dict(enabled="0"))):
            with patch.dict(events[kind][0], change), self.assertRaises(ValueError):
                result()
        events["ripple_submit"].clear()
        self.assertFalse(result()["observed"])
        events["city_start"][0]["mode"]="0"
        events["ripple_start"][0]["enabled"]="0"
        events["ripple_contact"][0].update(active="0",result="off")
        self.assertTrue(duel.city_result(events, "along", "puddle", 0)["foot"]["observed"])

    def test_shelter_side_requires_the_same_live_instance(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=0 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "street ms=11 camera=game across=0", "city_start ms=55 name=shelter mode=0 across=0",
            "shelter_visit prior=4 active=0", "shelter_leave active=0 restored=4",
            "shelter_arrival ms=88 stars=6 active=0", "shelter_arrival ms=1108 stars=6 active=0",
            "shelter_floor x=127.800 y=895.470", "shelter_line east=0", "shelter_line east=1",
            "shelter_walk leg=1 x=133.800 y=895.470", "shelter_walk leg=2 x=127.800 y=895.470",
            "city_end ms=15080 t=15025 applied=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        obj = dict(ms=55, state="found", model="d52508a6", index="3", handle="4", matrix="1",
                   x="130.801", y="895.473", z="13.711", m10="-1")
        events["city_pos"] = [dict(t=t,x=127.8,y=895.47) for t in range(0,15001,125)]
        def verify(**change):
            events["shelter_instance"] = [obj, {**obj, "ms":15080, **change}]
            return duel.city_result(events, "along", "shelter", 0)["shelter_side"]
        self.assertEqual(verify(), -1)
        wet = dict(events, city_start=[dict(events["city_start"][0], mode="1")],
                   shelter_drips=[dict(ms=55, started="1", x="129.8708", y="896.7229", roof_z="16.21")],
                   shelter_drips_end=[dict(active="1", cleared="1")])
        self.assertTrue(duel.city_result(wet, "along", "shelter", 1)["started_drips"])
        for bad in (dict(shelter_drips=[]), dict(shelter_drips_end=[]),
                    dict(shelter_drips=[dict(wet["shelter_drips"][0], x="131.7308")])):
            with self.assertRaises(ValueError):
                duel.city_result({**wet, **bad}, "along", "shelter", 1)
        events["city_pos"][-1]["x"] = 133.8
        with self.assertRaisesRegex(ValueError, "discontinuous"):
            verify()
        events["city_pos"][-1]["x"] = 127.8
        events["shelter_leave"][0]["restored"]="0"
        with self.assertRaisesRegex(ValueError, "island"):
            verify()
        events["shelter_leave"][0]["restored"]="4"
        events["shelter_arrival"].append(events["shelter_arrival"][0])
        with self.assertRaisesRegex(ValueError, "island"):
            verify()
        events["shelter_arrival"].pop()
        for mismatch in (dict(state="unavailable"), dict(m10="1"), dict(matrix="0"), dict(handle="7"),
                         dict(x="129"), dict(m10="nan")):
            self.assertIsNone(verify(**mismatch))
        dummy = dict(obj, state="dummy")
        live = dict(obj, ms=1550, handle="865")
        watch = dict(events, shelter_instance=[dummy, live, dict(live, ms=15080)],
                     shelter_contact=[dict(ms=1550, handle="865", list="0", ref="1")])
        report = duel.city_result(watch, "along", "shelter", 0)
        self.assertIsNone(report["shelter_side"])
        self.assertEqual(report["placement_side"], -1)
        self.assertFalse(report["listed_contact"])
        watch["shelter_contact"][0]["list"] = "1"
        self.assertTrue(duel.city_result(watch, "along", "shelter", 0)["listed_contact"])
        watch["shelter_contact"][0]["handle"] = dummy["handle"]
        with self.assertRaisesRegex(ValueError, "contact"):
            duel.city_result(watch, "along", "shelter", 0)
        events["shelter_walk"].reverse()
        with self.assertRaisesRegex(ValueError, "route"):
            verify()

    def test_manual_street_requires_control_and_a_matching_clock(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=0 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "city_light hour=17 minute=49 weather=1", "street ms=11 camera=game across=0",
            "city_start ms=55 name=sign mode=2 across=0", "city_play ms=55",
            "city_end ms=60080 t=60025 applied=0 commands=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        def verify(**change):
            return duel.city_result({**events, **change}, "along", "sign", 2, hands_on=True, sunset=True)
        self.assertEqual(verify()["elapsed_ms"], 60025)
        obj = dict(model="4bca75ef",state="found",x="1817.158",y="638.186",z="27.746")
        dukes = dict(events, city_start=[dict(events["city_start"][0], name="dukes", mode="1")],
                     shelter_instance=[dict(obj,ms=55),dict(obj,ms=60080)],
                     dukes_brick=[dict(ms=60,x="1815.758", y="637.436", z="27.75")])
        parts = [dict(ms=100+j*300,event=k) for j,k in enumerate(("ready","held","released","contact","after"))]
        def replay(**kw):
            sample = dict(dukes, shelter_parts=parts)
            return duel.city_result({**sample, **kw}, "along", "dukes", 1, hands_on=True, sunset=True)
        self.assertTrue(replay()["brick_contact"])
        # A late physical instance is valid. An observation at exit
        # alone does not put the loose brick within reach.
        promoted = [dict(obj,ms=55,state="dummy"), dict(obj,ms=1557), dict(obj,ms=60080)]
        late = dict(shelter_instance=promoted, dukes_brick=[dict(dukes["dukes_brick"][0],ms=1558)])
        self.assertTrue(replay(**late, shelter_parts=[dict(ms=2500,event="ready")])["brick_ready"])
        with self.assertRaisesRegex(ValueError, "missing loose brick"):
            replay(shelter_instance=promoted[::2], dukes_brick=[], shelter_parts=[])
        with self.assertRaisesRegex(ValueError, "unexpected brick placement"):
            replay(shelter_instance=promoted)
        drop = replay(shelter_parts=parts[:3]+[dict(ms=2500,event="unconfirmed")])
        self.assertTrue(drop["brick_released"])
        self.assertFalse(drop["brick_contact"])
        self.assertFalse(replay(shelter_parts=parts[:1])["brick_contact"])
        for change in (dict(shelter_visit=[{}]), dict(dukes_brick=[]),
                       dict(shelter_parts=[parts[0],parts[2]]), dict(shelter_parts=parts[1:]),
                       dict(shelter_parts=parts[:2]+parts[3:]),
                       dict(dukes_brick=[dict(dukes["dukes_brick"][0],x="1818.55")])):
            with self.assertRaises(ValueError):
                replay(**change)
        end = events["city_end"][0]
        for change in (dict(city_play=[]), dict(city_light=[]), dict(duel_key=[{}]), dict(sign_approach=[{}]),
                       dict(city_end=[{**end, "commands":"1"}]),
                       dict(city_end=[{**end, "ms":15080, "t":"15025"}])):
            with self.assertRaises(ValueError):
                verify(**change)
        with self.assertRaisesRegex(ValueError, "wrong city light"):
            duel.city_result(events, "along", "sign", 2, hands_on=True)
        with self.assertRaisesRegex(ValueError, "unexpected player session"):
            duel.city_result(events, "along", "sign", 2, sunset=True)

    def test_surface_uses_the_recipient_and_the_same_tick(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        duel_rows = [dict(ms=10,hp="200,200"),dict(ms=43,hp="200,189"),dict(ms=76,hp="195,189")]
        a = dict(ms=43,npc="0",part="12",known="0",paired="0",mat="112",same_body="1",tag="1205",
                 point="12.1,14.2,0.3",normal="0.6,0.8,0.0")

        def report(*hits):
            return duel.contact_surfaces(dict(duel=duel_rows,duel_contact=list(hits)))

        self.assertIsNone(report(dict(part="12",ms=43)))
        fresh, early, later = report(a, dict(a,known="1"), dict(a,mat="115",tag="1218"),
                                     dict(a,npc="1"), dict(a,ms=76,npc="1",same_body="0",tag="-1"))
        self.assertEqual([r["material"] for r in fresh["surfaces"]],[112,115])
        self.assertEqual((fresh["target"],fresh["loss"]),("npc",11))
        self.assertEqual((early["target"],early["loss"],later["loss"]),("player",0,5))
        for bad in (dict(a,mat="-1"),dict(a,same_body="0"),dict(a,point="1,2"),
                    dict(a,normal="NaN,1,1"),dict(ms=76,part="12")):
            with self.assertRaises(ValueError):
                report(a,bad)

    def test_hydrant_contact_detachment_and_ray_are_independent(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        times = [(1500,"before"),(4410,"contact"),(6100,"after"),(13420,"late")]
        probes = [dict(ms=t,event=k,ray=ray) for (t,k),ray in zip(times,"1100")]
        parts = [dict(ms=t,event=k,handle="18",n="4",live=mask) for (t,k),mask in zip(times,"ff11")]
        events = dict(hydrant_site=[dict(ms=0,gap="0.65")], hydrant_drive=[dict(ms=3200)],
                      shelter_instance=[dict(ms=1500,state="found",model="57f336ca",index="1031",
                                             x="934.642",y="-562.139",z="12.979",handle="18")],
                      hydrant_car=[dict(ms=3290,x="924",y="-565",z="13",speed="7",heading="285",
                                       fall="0",rise="0")],
                      hydrant_touch=[dict(ms=4410,handle="18")],hydrant_probe=probes,shelter_parts=parts)

        def observed(**change):
            return duel.hydrant_result({**events,**change},dict(ms=10),dict(ms=15010,commands="0"),"0",True)

        self.assertEqual(observed(),dict(listed_contact=True,lost_slots=3,clear_ray=True,walk=False,ragdoll=False))
        car = dict(events["hydrant_car"][0], checked="18", unknown="2", single="3", body_hits="1")
        self.assertEqual(observed(hydrant_car=[car])["ped_vehicle"],
                         dict(checked=18, unknown=2, single=3, body_hits=1))
        old = {k:v for k,v in car.items() if k != "single"}
        self.assertNotIn("single", observed(hydrant_car=[old])["ped_vehicle"])
        for bad in (dict(car, checked="17"), dict(car, unknown="3"), dict(car, single="4"),
                    dict(car, body_hits="2"), old):
            with self.assertRaises(ValueError):
                observed(hydrant_car=[car,dict(bad,ms=3800)])
        self.assertFalse(observed(hydrant_probe=probes[:-1]+[dict(probes[-1],ray="-2")])["clear_ray"])
        self.assertIsNone(observed(shelter_parts=parts[:-1]+[dict(ms=13420,event="late",state="unknown")])["lost_slots"])
        no_hit = observed(hydrant_touch=[],hydrant_probe=[probes[0],*probes[2:]],
                          shelter_parts=[parts[0],*parts[2:]])
        self.assertFalse(no_hit["listed_contact"])
        source = [dict(ms=t,active=v) for t,v in [(1500,"0"),(4500,"1"),(13420,"1")]]
        self.assertEqual(observed(hydrant_source=source)["source"],[[1490,0],[4490,1],[13410,1]])
        off = observed(hydrant_source=[source[0],dict(source[2],active="0")])
        self.assertEqual(off["source"],[[1490,0],[13410,0]])
        self.assertTrue(off["clear_ray"])
        self.assertTrue(observed(hydrant_site=[dict(ms=0,gap="0.95",heading="270")])["clear_ray"])
        with self.assertRaises(ValueError):
            observed(hydrant_site=[dict(ms=0,gap="0.65",heading="270")])
        def approach(x, speed):
            final = dict(events["hydrant_car"][0],ms=7287,x=x,y="-563.210",speed=speed)
            return duel.hydrant_result({**events,"hydrant_car":[*events["hydrant_car"],final],
                                        "hydrant_walk":[dict(ms=7287,parked="1")]},
                                       dict(ms=10),dict(ms=15010,commands="1"),"0",False)
        self.assertTrue(approach("937.621","0.000")["parked"])
        for at, speed in (("935","0"),("937.621","0.2"),("942","0")):
            with self.assertRaises(ValueError):
                approach(at,speed)
        for invalid in ([],source[1:],source[:-1],source[:1]+[dict(source[1],ms=1500),source[2]],
                        [source[0],dict(source[1],active="0"),source[2]]):
            with self.assertRaises(ValueError):
                observed(hydrant_source=invalid)
        for bad in (dict(hydrant_touch=[dict(ms=4410,handle="19")]),dict(hydrant_walk=[dict(ms=7650)]),
                    dict(shelter_parts=parts[:-1]+[dict(parts[-1],live="10")]),
                    dict(shelter_instance=[dict(events["shelter_instance"][0],state="dummy")])):
            with self.assertRaises(ValueError):
                observed(**bad)

    def test_dukes_probe_needs_native_contact_and_an_opening_with_intact_neighbours(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        launch = dict(ms=5300,event="launch",east="0",bay="-1",part="16",tag="6512",speed="3.0")
        hit = dict(ms=5333,event="flight",dt="33",age="33",list="1")
        parts = [dict(ms=t,handle="516",live=bits,event="test_"+name) for t,bits,name in
                 [(5300,"1ffff","before"),(5333,"1ffff","contact"),(5600,"0ffff","after")]]
        first = dict(ms=5300,handle="516",bay="-1",east="1",state="hit",part="16",tag="6512",mat="74")
        miss = dict(ms=15100,handle="516",bay="-1",east="1",state="miss")
        posts = [dict(first,ms=15100,bay="0",mat="55"),dict(first,ms=15100,bay="1",tag="6143")]
        events = dict(dukes_test=[launch,hit], shelter_parts=parts, shelter_pane=[first,miss,*posts])

        def replay(**change):
            return duel.dukes_probe({**events, **change}, 4, 100, 15100, "0", [dict(handle="516")])

        self.assertTrue(replay()["test_opening"])
        self.assertFalse(replay(shelter_parts=[*parts[:-1],dict(parts[-1],live="1fffe")])["test_opening"])
        pending = dict(ms=5267,event="body_pending",handle="501",elapsed="40")
        ready = dict(ms=5300,event="body_ready",handle="501",elapsed="73")
        delayed = dict(dukes_test=[pending,ready,launch,hit], shelter_parts=[dict(parts[0],ms=5267),*parts[1:]])
        self.assertTrue(replay(**delayed)["test_opening"])
        with self.assertRaises(ValueError):
            replay(**dict(delayed,dukes_test=[pending,dict(ready,handle="502"),launch,hit]))
        self.assertFalse(replay(shelter_pane=[first,dict(first,ms=15100),*posts])["test_opening"])
        absent = [parts[0],dict(parts[-1],event="test_unconfirmed")]
        self.assertFalse(replay(shelter_parts=absent,dukes_test=[launch])["test_opening"])
        for bad in (dict(dukes_test=[launch,dict(hit,list="0")]),
                    dict(dukes_test=[dict(launch,speed="6.0"),hit]),
                    dict(dukes_test=[launch,dict(hit,dt="122")]), dict(shelter_pane=[first,miss]),
                    dict(shelter_parts=[parts[0],parts[1],dict(parts[2],handle="513")])):
            with self.assertRaises(ValueError):
                replay(**bad)

    def test_brick_replay_uses_the_hand_only_after_pickup(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        pad = [dict(ms=n*100,stage=str(n),held=str(int(5<=n<=6))) for n in range(1,9)]
        parts = [dict(ms=t,event=e) for t,e in ((10,"ready"),(390,"held"),(625,"released"),(715,"contact"))]
        duel.dukes_replay(pad,parts,0,1000)
        duel.dukes_replay(pad[:4]+pad[7:],parts[:1],0,1000)
        for keys, parts_seen in ((pad[:4]+pad[7:],parts), (pad,parts[:1]), (pad[:-1],parts),
                                 (pad,parts[:2]+[dict(parts[2],ms=550)]+parts[3:]),
                                 (pad[:4]+[dict(pad[4],held="0")]+pad[5:],parts)):
            with self.assertRaises(ValueError):
                duel.dukes_replay(keys,parts_seen,0,1000)

    def test_pane_strength_needs_a_tracked_section_and_a_second_observation(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        parts = [dict(ms=t,handle="18",event=e,live="fffff")
                 for t,e in ((10,"ready"),(900,"contact"),(1200,"after"))]
        sample = dict(handle="18",east="1",state="hit",mat="74",base_hp="5250",part="16")
        rays = [dict(sample,ms=t,bay=k,tag=tag,mat=mat) for t in (0,1200,1550)
                for k,tag,mat in (("-1","6512","74"),("0","0","55"),("1","6143","74"))]
        for r in rays[3:]:
            if r["bay"] != "0":
                r["hp"] = "5090.53" if r["bay"] == "-1" else "5250"
        result = duel.dukes_glass(parts,rays,1550)
        self.assertEqual((result["pane_remaining"],result["neighbour_remaining"]),(5090.53,5250))
        self.assertFalse(result["brick_opening"])
        removed = [dict(handle="18",ms=r["ms"],east="1",bay="-1",state="miss")
                   if r["ms"] and r["bay"]=="-1" else r for r in rays]
        self.assertFalse(duel.dukes_glass(parts,removed,1550)["brick_opening"])
        other = [*parts[:-1],dict(parts[-1],live="effff")]
        self.assertTrue(duel.dukes_glass(other,removed,1550)["brick_opening"])
        for mask in ("dffff", "efffe"):
            off = [*other[:-1],dict(other[-1],live=mask)]
            self.assertFalse(duel.dukes_glass(off,removed,1550)["brick_opening"])
        self.assertFalse(duel.dukes_glass(other,removed[:-1]+[dict(removed[-1],hp="5249")],
                                          1550)["brick_opening"])
        early = [parts[0],dict(parts[0],ms=700,event="released",live="effff"),*other[-2:]]
        self.assertFalse(duel.dukes_glass(early,removed,1550)["brick_opening"])
        self.assertFalse(duel.dukes_glass(other,removed[:-3]+rays[-3:],1550)["brick_opening"])
        for broken in (rays[:-1],rays+[rays[2]],rays[:-1]+[dict(rays[-1],hp="nan")],
                       rays[:-1]+[dict(rays[-1],tag="6512")]):
            with self.assertRaises(ValueError):
                duel.dukes_glass(parts,broken,1550)

    def test_display_glass_requires_the_pristine_pair_on_the_actual_loaded_model(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        physical = [dict(ms=90,handle="18",index="1628")]
        parts = [dict(ms=110,handle="18")]
        for target in (15, 16):
            change = dict(ms=100,handle="18",old_gate="100",old_base="5250",gate="100",base_hp="100",
                          right=str(target),left=str(target-2))
            right = dict(ms=100,handle="18",east="1",bay="-1",part=change["right"],group="3",
                         tag="6512",gate="100",base_hp="100",mat="74")
            post = dict(right,bay="0",group="0",mat="55")
            left = dict(right,bay="1",part=change["left"],group="1",tag="6143")
            def sample(row=right, setting=change):
                return duel.dukes_display(dict(dukes_display=[setting],shelter_pane=[row,post,left]),
                                          parts,physical)
            self.assertEqual(sample(),[target,target-2])
            for bad in (dict(right,part="1"),dict(right,gate="180"),dict(right,base_hp="5250"),
                        dict(right,hp="100"),dict(right,tag="6143"),dict(right,bay="1")):
                with self.assertRaises(ValueError):
                    sample(bad)
            with self.assertRaises(ValueError):
                sample(setting=dict(change,ms=120))

    def test_avenue_has_live_traffic_and_no_staged_driver(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=1 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "street ms=11 camera=game across=0", "city_start ms=55 name=avenue mode=39 across=0",
            "avenue_start ms=55 rules=1196", "avenue ms=55 cars=3 people=1 traffic=1 parked=1",
            "city_fx ms=55 road=0 puddle=0 wake=0 plume=0",
            "avenue ms=15080 cars=9 people=5 traffic=1 parked=1",
            "city_fx ms=15080 road=13 puddle=2 wake=0 plume=3",
            "city_end ms=15080 t=15025 applied=2 commands=454"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        report = duel.city_result(events, "along", "avenue", 39)
        self.assertEqual(report["loaded_cars"], 9)
        self.assertEqual(report["street_effects"]["plume"], 3)
        live = dict(ms=11,hour="21",minute="49",wet="1")
        clock = dict(night_start=[live],night_clock=[dict(live,ms=55),dict(live,ms=15080,minute="56")])
        def night(enabled=True,**changes):
            return duel.city_result({**events, **clock, **changes}, "along", "avenue", 39, night_clock=enabled)
        self.assertEqual(night()["night_clock"]["last"],[21,56])
        for bad in (dict(night_start=[]),dict(enabled=False),dict(night_start=[dict(live,ms=55)]),
                    dict(night_clock=clock["night_clock"][:1]),dict(night_clock=[dict(live,ms=55),dict(live,ms=15080)])):
            with self.assertRaises(ValueError):
                night(**bad)

        # scenes_test covers the clock and wet pass. Keep the two
        # scripted viewpoints together without constraining free play.
        here = dict(clearing=[{}], city_pos=[dict(ms=t,foot="1",x="1272",y="32.5")
                                             for t in range(55,15081,125)])
        with patch.object(scenes, "clearing", return_value={}):
            def at_line(**change):
                return duel.city_result({**events, **here, **change}, "along", "avenue", 39, clearing="stock")
            at_line()
            rows = here["city_pos"]
            for samples in ([], rows[1:], rows[:-3], rows[:50]+rows[53:],
                            [*rows[:-1],dict(rows[-1],y="33.1")], [*rows[:-1],dict(rows[-1],foot="0")]):
                with self.assertRaisesRegex(ValueError,"comparison point"):
                    at_line(city_pos=samples)
        reset = dict(ms=50, left="0")
        first = dict(frame="111", adapt="1", draw="0", restore="0")
        second = dict(first, frame="112", adapt="1.0000001")
        def metered(enabled=True, **changes):
            trial = dict(events, street_meter=[reset], meter_view=[first,second])
            return duel.city_result({**trial, **changes}, "along", "avenue", 39, ff_meter=enabled)
        self.assertEqual(metered()["metered_frames"], 2)
        with self.assertRaises(ValueError):
            metered(False)
        for bad in (dict(street_meter=[]), dict(street_meter=[dict(reset, ms=10)]),
                    dict(street_meter=[dict(reset, ms=56)]), dict(street_meter=[dict(reset, left="1")]),
                    dict(meter_view=[]), dict(meter_view=[first]), dict(meter_view=[first, first]),
                    dict(meter_view=[first, dict(second, restore="1")]),
                    dict(meter_view=[first, dict(second, draw="1")]),
                    dict(meter_view=[first, dict(second, adapt="nan")])):
            with self.assertRaises(ValueError):
                metered(**bad)
        narrow = dict(events, city_start=[dict(events["city_start"][0],mode="7")],
                      city_fx=[dict(v,plume="0") for v in events["city_fx"]])
        self.assertEqual(duel.city_result(narrow,"along","avenue",7)["street_effects"]["plume"],0)
        with self.assertRaises(ValueError):
            duel.city_result(dict(narrow,city_fx=events["city_fx"]),"along","avenue",7)
        play = dict(events, city_play=[dict(ms=55,roam_ms="300000")],
                    city_light=[dict(hour="21",minute="49",weather="4")],
                    city_pos=[dict(ms=55,foot="1"),dict(ms=240050,foot="0")],
                    city_end=[dict(ms=300065,t="300010",commands="0",applied="16")])
        for key in ("avenue", "city_fx"):
            first,last=events[key]
            play[key]=[first,dict(last,ms=300065)]

        def roam(**change):
            return duel.city_result({**play, **change}, "along", "avenue", 39,
                                    hands_on=True, roam_minutes=5)

        self.assertEqual((roam()["on_foot"],roam()["off_foot"]),(1,1))
        end = play["city_end"][0]
        for bad in (dict(city_play=[dict(ms=55)]), dict(city_pos=[dict(ms=55)]),
                    dict(city_end=[dict(end, commands="1")]), dict(city_pos=[]),
                    dict(city_end=[dict(end, ms=60055, t="60000")])):
            with self.assertRaises(ValueError):
                roam(**bad)
        with self.assertRaises(ValueError):
            duel.city_result(play, "along", "avenue", 39, hands_on=True)
        with self.assertRaises(ValueError):
            duel.city_result(events, "along", "avenue", 39, roam_minutes=1)
        a, b = events["avenue"]
        for bad in (dict(avenue=[a,dict(b,traffic="0")]), dict(rain_drive=[{}]),
                    dict(city_fx=events["city_fx"][:-1]), dict(avenue=[dict(a,cars="-1"),b])):
            with self.assertRaises(ValueError):
                duel.city_result({**events, **bad}, "along", "avenue", 39)

    def test_street_dimensions_keep_the_original_control_and_aspect(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        self.assertEqual(duel.view_size(None,None), (640,360))
        self.assertEqual(duel.view_size("across",None), (960,540))
        for width,height in ((960,540),(1280,720),(1600,900),(1920,1080)):
            self.assertEqual(duel.view_size("along",height), (width,height))
        for street,height in ((None,720),("across",0),("along",768)):
            with self.assertRaises(ValueError):
                duel.view_size(street,height)

    def test_quality_must_reach_the_active_street(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        self.assertIsNone(duel.street_preferences({},None))
        for texture,aniso,choice in ((0,1,None),(2,1,"textures"),(0,4,"filter"),(2,4,"both")):
            prefs = dict(ms=12, texture=str(texture), aniso=str(aniso))
            log = dict(street=[dict(ms=12)], street_detail=[prefs])
            self.assertEqual(duel.street_preferences(log,choice), dict(texture=texture,aniso=aniso))
            for rows in ([], [prefs,prefs], [dict(prefs,ms=11)], [dict(prefs,aniso="5")],
                         [dict(prefs,texture="0")], [dict(prefs,aniso="1")]):
                with self.assertRaises(ValueError):
                    duel.street_preferences(dict(log,street_detail=rows),"both")

    def test_parked_car_needs_a_real_seat_drive_stop_and_exit(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        start, end = dict(ms=100), dict(ms=6200)
        ready = dict(ms=100,mode="0",car="39da2754",speed="0.05")
        trace = []
        for event,ms in zip(("enter","seated","gas","brake","leave","out"),
                            (500,1800,2500,4000,4750,5900)):
            seated = int(event not in ("enter","out"))
            trace.append(dict(ms=ms,event=event,driver=str(seated),seated=str(seated),gap="2.8",
                              foot=str(1-seated),wheels="1",speed="6" if event=="brake" else "0"))
        cars = []
        y = 53.5
        for ms in range(100,6201,100):
            driver = str(int(1800 <= ms < 5000))
            speed = max(0,min(6,(ms-2500)*.006,(4700-ms)*.01))
            y += speed*.1
            cars.append(dict(ms=ms,x="1269.25",y=str(y),z="36",speed=str(speed),
                             driver=driver,seated=driver,wheels="1"))

        def result(play=False, **kwargs):
            data = dict(parked_ready=[ready],parked_car=cars,parked_trip=[] if play else trace)
            return duel.parked_result({**data,**kwargs},start,end,play)

        self.assertEqual(result()["entry_ms"],1300)
        self.assertEqual(result()["exit_ms"],1150)
        self.assertEqual(result(True)["peak_speed"],6)
        quiet = [dict(r,driver="0",seated="0",speed="0",y="53.5") for r in cars]
        self.assertEqual(result(True,parked_car=quiet)["seated_samples"],0)
        with self.assertRaises(ValueError):
            result(True,parked_trip=trace)
        for bad in (dict(parked_ready=[dict(ready,speed=".9")]), dict(parked_car=quiet),
                    dict(parked_trip=trace[:-1]), dict(parked_car=cars[:28]+cars[32:]),
                    dict(parked_car=cars[:30]+[dict(cars[30],y="66")]+cars[31:]),
                    dict(parked_trip=trace[:1]+[dict(trace[1],driver="0")]+trace[2:]),
                    dict(parked_trip=trace[:4]+[dict(trace[4],speed="2")]+trace[5:])):
            with self.assertRaises(ValueError):
                result(**bad)

        # Reuse the same entry and the first acceleration. Check a hold
        # followed by a second stretch of ordinary, sampled driving.
        stop = trace[4]
        legs = [dict(stop,event=label,ms=at,speed=v) for label,at,v in (
            ("wait",4750,"0"), ("first",5250,"0"), ("second",7100,"0"),
            ("resume",19300,"0"), ("slow",24500,"12"), ("leave",26000,"0"))]
        trip = trace[:4] + legs + [dict(trace[-1],ms=28600)]
        for ms in range(6300,33101,100):
            v = max(0,min(12,(ms-19300)*.004,(26000-ms)*.008))
            y += v*.1
            cars.append(dict(cars[-1], ms=ms, y=str(y), speed=str(v)))
        for r in cars[49:]:
            r["driver"] = r["seated"] = str(int(r["ms"] <= 26000))
        def block(play=False, option="lights", **changes):
            events = dict(parked_ready=[ready], parked_car=cars, parked_trip=trip,
                          parked_block=[dict(ms=90,option=option)])
            return duel.parked_result({**events, **changes},start,dict(ms=33100),play,option)
        self.assertEqual(block()["stopped_ms"],14550)
        pov = [dict(ms=3000,left="1"),dict(ms=4650,left="0")]
        radio = [dict(ms=t,seated=str(int(1800 <= t <= 26000)),station="5" if t>=3000 else "16",track="00000000")
                 for t in range(600,28601,100)]
        cabin = dict(option="cabin", parked_pov=pov, parked_radio=radio)
        self.assertEqual(block(**cabin)["stations"],[5,16])
        down = [dict(ms=r["ms"], down=r["left"]) for r in pov]
        self.assertEqual(block(**{**cabin,"parked_pov":down})["radio_input"],"down")
        early = [dict(ms=trip[1]["ms"]+i*1650,down=r["down"]) for i,r in enumerate(down)]
        off = [dict(r,station="16",track="00000001") for r in radio]
        self.assertEqual(block(option="cabin",parked_radio=off,parked_pov=early)["radio_hold"],"seat")
        with self.assertRaises(ValueError):
            block(option="cabin",parked_radio=off,parked_pov=down)
        key = [dict(ms=r["ms"], x=r["left"]) for r in pov]
        self.assertEqual(block(option="cabin",parked_radio=radio,parked_key=key)["radio_input"],"x")
        for sample in (dict(parked_key=key),dict(**cabin,parked_key=key),
                       dict(option="cabin",parked_key=key[:1],parked_radio=radio)):
            with self.assertRaises(ValueError):
                block(**sample)
        for bad in (dict(parked_pov=[down[0],pov[-1]]),dict(parked_pov=[dict(down[0],left="1"),down[-1]]),
                    dict(parked_pov=pov[:1]),dict(parked_radio=radio[1:-1]),dict(option="lights"),
                    dict(parked_radio=radio[:50]+radio[51:]),dict(play=True)):
            with self.assertRaises(ValueError):
                block(**{**cabin, **bad})
        with self.assertRaises(ValueError):
            block(True)
        for bad in (dict(parked_block=[]), dict(parked_block=[dict(ms=90,option="wait")]),
                    dict(parked_trip=trip[:7]+trip[8:]),
                    dict(parked_car=cars[:99]+[dict(cars[99],speed="1.0")]+cars[100:]),
                    dict(parked_trip=trip[:8]+[dict(legs[4],speed="0")]+trip[9:])):
            with self.assertRaises(ValueError):
                block(**bad)

    def test_crossing_separates_pass_impact_release_and_motion(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=1 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "street ms=11 camera=game across=0", "crossing_site ms=12 rules=1196",
            "sign_ready ms=30 mode=3", "city_start ms=55 name=crossing mode=47 across=0",
            "sign_position ms=120 phase=1 x=1 y=2 up=1",
            "rain_ready ms=55 car=39da2754 walker=da0e92d1", "rain_drive ms=4356",
            "rain_pass ms=5555 speed=8.9", "sign_car ms=5600 speed=10.5",
            "sign_position ms=14980 phase=1 x=4 y=6 up=-0.38",
            "city_end ms=15080 t=15025 applied=2 commands=1"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)

        def result(**change):
            return duel.city_result({**events, **change}, "along", "crossing", 47)

        self.assertEqual(result()["sign_offset_m"], 5.)
        narrow = dict(events, city_start=[dict(events["city_start"][0],mode="15")])
        self.assertEqual(duel.city_result(narrow,"along","crossing",15)["sign_offset_m"],5.)
        self.assertEqual(result()["vehicle_contacts"], 1)
        self.assertFalse(result()["detached"])
        self.assertEqual(result(sign_car=[])["vehicle_contacts"], 0)
        for change in (dict(sign_position=[]), dict(sign_car=[dict(ms=4300, speed="10.5")]),
                       dict(sign_ready=[dict(ms=30, mode="2")]), dict(sign_approach=[{}]),
                       dict(crossing_site=[dict(ms=12, rules="1186")]),
                       dict(sign_release=[dict(ms=5600)]), dict(sign_departed=[dict(ms=5598)])):
            with self.assertRaises(ValueError):
                result(**change)

    def test_rain_takes_need_a_real_pass_and_yield_to_other_reactions(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=1 reflections=1", "ripple_start enabled=1", "getup_start enabled=0",
            "street ms=11 camera=game across=0", "city_start ms=55 name=rain mode=31 across=0",
            "rain_ready ms=55 car=39da2754 walker=da0e92d1", "rain_drive ms=4356",
            "rain_pass ms=5555 speed=8.9", "city_end ms=15080 t=15025 applied=0"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        look = dict(ms=5580, free="1", request="1")
        busy = dict(ms=5580, free="0", request="0")

        def result(**change):
            return duel.city_result({**events, **change}, "along", "rain", 31)

        self.assertFalse(result()["splash"])
        self.assertTrue(result(rain_splash=[look])["look_request"])
        self.assertFalse(result(rain_splash=[busy])["look_request"])
        def spray(mode, counts):
            entries = [dict(ms=200+100*i,plume=str(k)) for i,k in enumerate(counts)]
            change = dict(city_start=[dict(events["city_start"][0],mode=str(mode))], city_fx=entries)
            return duel.city_result({**events,**change},"along","rain",mode)
        self.assertEqual(spray(191,[0,3,7])["trail_updates"],7)
        self.assertEqual(spray(191,[0,0])["trail_updates"],0)
        for mode, counts in ((159,[0,3]),(191,[]),(191,[2,3]),(191,[0,3,2])):
            with self.assertRaises(ValueError):
                spray(mode,counts)
        early = dict(look, ms=5280, x="1266", y="50", z="36")
        with self.assertRaises(ValueError):
            result(rain_glance=[early])
        armed = dict(events, city_start=[dict(events["city_start"][0], mode="95")])

        def reaction(at, hit):
            return duel.city_result(dict(armed, rain_glance=at, rain_splash=hit), "along", "rain", 95)

        late = dict(look, request="0")
        self.assertTrue(reaction([early], [late])["approach_request"])
        self.assertTrue(reaction([early], [late])["splash"])
        self.assertFalse(reaction([early], [])["splash"])
        self.assertFalse(reaction([], [])["look_request"])
        self.assertTrue(reaction([dict(early, free="0", request="0")], [look])["look_request"])
        for at, hit in (([early], [look]), ([early, early], [late]), ([dict(early, ms=5580)], [late]),
                        ([dict(early, free="0")], [late]), ([dict(early, y="nan")], [late])):
            with self.assertRaises(ValueError):
                reaction(at, hit)
        for change in (dict(rain_drive=[]), dict(rain_pass=[dict(ms=4888, speed=0)]),
                       dict(ripple_start=[dict(enabled="0")]), dict(rain_splash=[look, look]),
                       dict(rain_splash=[dict(look, ms=50)]), dict(rain_splash=[dict(busy, request="1")])):
            with self.assertRaises(ValueError):
                result(**change)

    def test_graphics_failure_across_reads_does_not_move_output(self):
        with (self.root/"main.log").open("x+b", buffering=0) as log:
            log.write(b"!" * 70003 + b"VK_ERROR_DEVICE_")
            position = bench.check_graphics(log, 0)
            self.assertGreater(position, 65536)
            self.assertEqual(bench.check_graphics(log, position), position)
            self.assertEqual(log.tell(), log.seek(0, 2))
            log.write(b"LOST\n")
            with self.assertRaisesRegex(ValueError, "VK_ERROR_DEVICE_LOST"):
                bench.check_graphics(log, position)
            log.seek(0)
            log.write(b"_" * 65530 + b"VK_ERROR_DEVICE_LOST")
            log.truncate()
            with self.assertRaisesRegex(ValueError, "VK_ERROR_DEVICE_LOST"):
                bench.check_graphics(log, 0)

    def test_play_preview_has_no_fight_script_or_capture(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        paths = {k:self.root/k for k in ("host", "game", "vk")}
        def finish(*args, **kw):
            self.assertEqual(kw["env"]["GTA4_MAC_WATCH"], "1")
            self.assertNotIn("GTA4_MAC_FD", kw["env"])
            kw["stdout"].write(b"IvTrial: street ms=1 camera=game across=0\n"
                               b"IvTrial: duel_spawn ms=2 model=2fb107c1 street=1 across=0\n"
                               b"IvTrial: duel_play ms=3\n"+extra)
            (out/"fold-pass953.result").write_text("OK play")
            from contextlib import nullcontext
            return nullcontext(SimpleNamespace(poll=lambda:0, returncode=0))
        with patch.object(duel.subprocess, "Popen", side_effect=finish), \
                patch.dict(duel.os.environ, GTA4_MAC_FD="4"):
            out, extra = self.root, b""
            self.assertEqual(duel.player_preview(paths,out,(960,540),"along","factory"),
                             dict(status="played",sampled_presses=0))
            out, extra = self.root/"scripted", b"IvTrial: duel_key ms=4 key=1\n"
            out.mkdir()
            with self.assertRaisesRegex(ValueError, "control the fight"):
                duel.player_preview(paths,out,(960,540),"along","factory")

    def test_sparring_observations_do_not_imply_damage(self):
        with patch.object(sys, "path", [str(bench.ROOT/"tools/motion"), *sys.path]):
            import duel
        lines = [
            "weather gusts=0 reflections=0", "ripple_start enabled=0", "getup_start enabled=0",
            "duel_spawn ms=1 rules=1191", "duel ms=2 lock=1 hp=99,99 block=0 moves=00000000,00000000",
            "duel_key ms=3 key=1", "duel_press ms=4 control=59 before=3 press=4",
            "duel_choice ms=45 act=e0db2c4b npc=1 result=985d384a", "duel_pose ms=50",
            "duel_clip ms=50 events=00000200 applied=0,0",
            "duel ms=51 lock=1 hp=99,99 block=0 moves=2a8b556e,00000000",
            "duel_contact ms=61 npc=0 part=2 known=0",
            "duel ms=70 lock=1 hp=99,99 block=0 moves=31f6bfed,00000000"]
        events = scenes.iv_trial.parse("IvTrial: "+s for s in lines)
        report = duel.summarize(events,True)
        self.assertEqual(report["guard_ms"], [45])
        self.assertEqual(report["block_samples"], 0)
        self.assertEqual(report["contacts"], 1)
        self.assertEqual(report["fresh_ms"], [61])
        self.assertEqual(report["recoil_exits"], [dict(ms=70,before="2a8b556e",after="31f6bfed")])
        self.assertEqual(report["marker_samples"], 1)
        self.assertEqual(report["applied_ms"], [])
        self.assertFalse(report["health_change_ms"])
        self.assertEqual(report["health"], ["99,99","99,99"])
        for marker in ("duel_spawn", "duel_pose", "duel_choice", "duel_press", "duel_clip"):
            with patch.dict(events,{marker: []}), self.assertRaises(ValueError):
                duel.summarize(events,True)
        events["duel_spawn"][0]["rules"]="1194"
        self.assertEqual(duel.summarize(events,True,True)["guard_ms"], [45])
        with self.assertRaisesRegex(ValueError,"action count"):
            duel.summarize(events,True)
        events["duel_spawn"][0]["rules"]="1186"
        with self.assertRaisesRegex(ValueError,"unexpected guard"):
            duel.summarize(events,False)
        events["duel"].extend(dict(ms=i+80,moves=m+",00000000",hp="99,99",block="0")
                              for i,m in enumerate(("c43ca0e8","e015df2b","9c896fef","00000000","e015df2b")))
        for mode, count in (("full",1195), ("full-control",1195), ("guard",1191),
                            ("contact",1196), ("early-cover",1196), ("hook-blend",1196), ("long-hook",1196),
                            ("contact-both",1197), ("contact-y",1197), ("contact-both-y",1198)):
            events["duel_spawn"][0]["rules"]=str(count)
            report=duel.summarize(events,*duel.guard.options(mode),contact=duel.slip_commands(mode))
            self.assertEqual(report["straight_to_guard_ms"], [81])
        for mode, count in (("contact",1197), ("contact-both",1196), ("contact-y",1196),
                            ("contact-both-y",1197)):
            events["duel_spawn"][0]["rules"]=str(count)
            with self.assertRaisesRegex(ValueError, "action count"):
                duel.summarize(events,*duel.guard.options(mode),contact=duel.slip_commands(mode))
        with self.assertRaisesRegex(ValueError, "action count"):
            duel.summarize(events, *duel.guard.options("full"))

    def test_passive_knockout_observations(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        rows = [dict(ms=90),dict(ms=100),dict(ms=134),dict(ms=170)]
        fall = [dict(ms=100,t="0",dead="0",ragdoll="0",rising="0"),
                dict(ms=134,t="34",dead="0",ragdoll="1",rising="0"),
                dict(ms=170,t="70",dead="1",ragdoll="0",rising="0")]
        events = dict(duel=rows,duel_fall=fall,duel_key=[dict(ms=90)],duel_pose=[])
        self.assertEqual(duel.fall_summary(events),dict(start=100,elapsed=70,dead=70,
                                                       ragdoll=34,rising=None,fixed_camera=None,paired=None,
                                                       head_rise_mm=None,wrist_step=None))
        with patch.dict(events,duel_fall=[]):
            self.assertIsNone(duel.fall_summary(events))
        with patch.dict(events,duel_fall=fall[::2]), self.assertRaisesRegex(ValueError,"post-hit"):
            duel.fall_summary(events)
        with patch.dict(events,duel_key=[dict(ms=100)]), self.assertRaisesRegex(ValueError,"input during"):
            duel.fall_summary(events)

    def test_task_copy_and_matching_dispatch_only(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        hit = dict(ms=100, group="609", anim="476", result="62223371")
        clone = {**hit, "ms":133}
        dispatch = dict(clone, ms=4060, host_frame="121", same="1", actor="1", child="1", caller="1", used="0")
        events = dict(duel_die=[hit], duel_clone=[clone], duel_next=[dispatch])
        self.assertIsNone(duel.paired_task(events, 100)["admitted"])
        gate = dict(ms=4060, host_frame="121", allow="1")
        events["paired_fall"] = [gate]
        self.assertEqual(duel.paired_task(events, 100), dict(result="62223371", copy_ms=33,
                                                             dispatch_ms=3960, admitted=True))
        for key, rows in (("duel_clone", []), ("duel_die", [hit,hit]), ("duel_clone",[dict(clone,anim="475")]),
                          ("duel_next",[dict(dispatch,same="0")]), ("paired_fall",[dict(gate,host_frame="122")])):
            self.assertIsNone(duel.paired_task({**events, key:rows}, 100))

    def test_reply_and_dodge_trials_have_distinct_controls(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        dodge = " T ___wrap_L_0172D6A0\n"
        initial = dodge + " T _gta4_reply_same_sample\n"
        reply = initial + " T _gta4_mac_reply_timing\n"
        self.assertEqual(duel.input_hooks("", "stock", False), (False, False))
        self.assertEqual(duel.input_hooks(dodge, "full", False), (True, False))
        for mode in ("reply", "both", "full-control"):
            for adaptive in (False, True):
                self.assertEqual(duel.input_hooks(reply, mode, adaptive), (False, True))
        for mode in ("full", "stock", "guard", "feint"):
            with self.assertRaisesRegex(ValueError, "200 ms"):
                duel.input_hooks(reply, mode, False)
        for symbols in ("", initial, dodge):
            with self.assertRaisesRegex(ValueError, "adaptive"):
                duel.input_hooks(symbols, "reply", True)

    def test_guard_and_punch_must_change_in_one_observed_pad_sample(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        for drill, key, button in (("release", "1", "59"), ("release-y", "3", "60")):
            command = dict(ms=400, key=key)
            punch = dict(ms=433, before="400", press="433", control=button)
            guard = dict(ms=433, before="400", up="433", control="63")
            events = dict(duel_key=[dict(ms=70,key="0"),command],
                          duel_press=[punch, punch], duel_up=[guard])
            self.assertEqual(duel.release_sample(events, drill),
                             dict(requested=400, before=400, sample=433, control=int(button)))
            for other in (dict(duel_key=[command, command]), dict(duel_up=[]),
                          dict(duel_up=[dict(guard, up="434")]), dict(duel_up=[dict(guard, before="399")]),
                          dict(duel_press=[dict(punch, control="63")]),
                          dict(duel_press=[punch, dict(punch, press="466")]),
                          dict(duel_key=[dict(command, ms=433)])):
                self.assertIsNone(duel.release_sample(dict(events, **other), drill))

    def test_duel_camera_only_during_the_wrist_window(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        times = (0, 1000, 1033, 1033, 5500)
        fall = [dict(t=str(t), ms=t+10, host_frame=str(i)) for i,t in enumerate(times)]
        views = [dict(row, eye_x="0", eye_y="1", eye_z="3",
                      target_x="0", target_y="2", target_z="0", fov="50") for row in fall]
        views[0]["eye_x"] = "1"
        self.assertIs(duel.fixed_camera(fall, views), True)
        for field in ("eye_y", "target_z", "fov"):
            with patch.dict(views[2], {field: "2.5"}):
                self.assertIs(duel.fixed_camera(fall, views), False)
        self.assertIsNone(duel.fixed_camera(fall, views[:2]+views[3:]))
        self.assertIsNone(duel.fixed_camera(fall, views+views[-1:]))
        self.assertIsNone(duel.fixed_camera(fall[:-1], views))
        with patch.dict(views[1], fov="nan"), self.assertRaisesRegex(ValueError, "invalid duel camera"):
            duel.fixed_camera(fall, views)

    def test_head_rise_needs_same_frames_and_a_prior_low(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        times = (0, 1000, 1033, 1033, 1098, 4000, 4040)
        fall = [dict(t=str(t), ms=t+10, host_frame=str(i)) for i,t in enumerate(times)]
        poses = [dict(r, head=f"0,0,{z}") for r,z in zip(fall,(9, 8, 7, 7.167, 7.03, 6, 9))]
        self.assertEqual(duel.late_rise(fall,poses), 167)
        self.assertIsNone(duel.late_rise(fall,poses[:3]+poses[4:]))
        self.assertIsNone(duel.late_rise(fall[:5],poses))

    def test_wrist_step_retains_the_sample_interval(self):
        with patch.object(sys, "path", [str(bench.ROOT / "tools/motion"), *sys.path]):
            import duel
        times = (0, 1000, 1032, 1032, 1067, 5500)
        fall = [dict(t=str(t), ms=t+10, host_frame=str(i)) for i,t in enumerate(times)]
        poses = [dict(r, left=f"{i},0,0,1,0,2", right=f"0,0,0,{x},0,{z}") for i,(r,x,z) in
                 enumerate(zip(fall, (9,0,0,0,.3,.3), (9,0,.1,.1,.5,.5)))]
        self.assertEqual(duel.wrist_step(fall,poses),
                         dict(mm=500,interval_ms=35,end_ms=1067,side="right"))
        self.assertIsNone(duel.wrist_step(fall,poses[:3]+poses[4:]))
        self.assertIsNone(duel.wrist_step(fall[:-1],poses))
        self.assertIsNone(duel.wrist_step(fall,poses+poses[-1:]))
        poses[4]["right"] = "0,0,0,1,nan,3"
        with self.assertRaisesRegex(ValueError, "invalid wrist"):
            duel.wrist_step(fall,poses)

    def test_visual_hooks_follow_the_selected_runtime(self):
        with self.assertRaises(ValueError):
            visual_hooks(bench.ROOT, mods=True)
        default = visual_hooks(bench.ROOT, duel=True, city=True)
        android_links = (bench.ROOT/"runtime/native_overrides/ce_entity_links.c").read_text()
        self.assertEqual(set(re.findall(r"void __wrap_(L_[0-9A-F]{8})\(", android_links)), ANDROID_LINKS)
        self.assertTrue(ANDROID_LINKS.isdisjoint(default))
        self.assertNotIn(IMG_LIST, default)
        self.assertNotIn(IMG_MEMBER, default)
        self.assertEqual(visual_hooks(bench.ROOT, duel=True, city=True, mods=True),
                         sorted(default + [IMG_LIST, IMG_MEMBER]))
        self.assertEqual(re.findall(r"void __wrap_(L_[0-9A-F]{8})\(",
                         (bench.ROOT/"runtime/win32/fold_mod_selection.h").read_text()), [IMG_MEMBER])
        self.assertEqual(re.findall(r"void __wrap_(L_[0-9A-F]{8})\(",
                         (bench.ROOT/"runtime/win32/fold_mod_img.h").read_text()), [IMG_LIST])
        manifest = (bench.ROOT / "cmake/MacVisual.cmake").read_text()
        sources = re.findall(r"runtime/(?:weather|motion)/\w+\.c", manifest)
        city = {"runtime/motion/ce_stride.c", "runtime/weather/iv_wheel_spray.c"}
        self.assertTrue(city.issubset(sources))
        self.assertCountEqual([h for p in city for h in re.findall(
            r"void __wrap_(L_[0-9A-F]{8})\(", (bench.ROOT / p).read_text())], CITY)
        with self.assertRaises(ValueError):
            visual_hooks(bench.ROOT, city=True)
        for enabled in (False, True):
            actual = sorted(name for src in sources if src not in city and src != "runtime/motion/ce_fall.c"
                            if enabled or src != "runtime/motion/ce_dodge.c"
                            for name in re.findall(r"void __wrap_(L_[0-9A-F]{8})\(", (bench.ROOT / src).read_text()))
            self.assertEqual(visual_hooks(bench.ROOT, melee_dodge=enabled), actual)
            self.assertEqual(DODGE in actual, enabled)
            probe = (bench.ROOT / "runtime/win32/fold8_visual_melee.h").read_text()
            fall = (bench.ROOT / "runtime/motion/ce_fall.c").read_text()
            self.assertEqual(re.findall(r"void __wrap_(L_[0-9A-F]{8})\(", fall), [DIE])
            self.assertCountEqual(re.findall(r"void __wrap_(L_[0-9A-F]{8})\(", probe + fall), [*DUEL, RECEIVE])
            self.assertTrue(set(DUEL).isdisjoint(actual))
            self.assertEqual(visual_hooks(bench.ROOT, melee_dodge=enabled, counter_fall=True),
                             sorted([*actual, DIE]))
            self.assertEqual(visual_hooks(bench.ROOT, melee_dodge=enabled, counter_fall=True, duel=True),
                             sorted([*actual, *DUEL]))
            self.assertEqual(visual_hooks(bench.ROOT, melee_dodge=enabled, duel=True),
                             sorted([*actual, *DUEL]))
            self.assertEqual(visual_hooks(bench.ROOT, melee_dodge=enabled, duel=True, city=True),
                             sorted([*actual, *DUEL, *CITY, RECEIVE]))
        android = Path("android/app/src/main/cpp/CMakeLists.txt")
        (self.root / android).parent.mkdir(parents=True)
        raw = (bench.ROOT / android).read_text()
        for bad in (raw.replace(DODGE, "absent"), raw.replace(DIE, "missing"), raw + " --wrap=L_00123456",
                    *(raw.replace(link, "missing") for link in ANDROID_LINKS)):
            (self.root / android).write_text(bad)
            with self.assertRaises(ValueError):
                visual_hooks(self.root)

    def test_orders(self):
        for case in scenes.STOCK:
            self.assertEqual(bench.job_order(case, None, False), ["A"])
            with self.assertRaisesRegex(ValueError, "only stock"):
                bench.job_order(case, "B", False)
        for case in ("step",):
            self.assertEqual(bench.job_order(case, None, False), list("AABA"))
            self.assertEqual(bench.job_order(case, None, True), list("AB"))
            self.assertEqual(bench.job_order(case, "B", False), ["B"])
        for case in scenes.WEATHER:
            self.assertEqual(len(bench.job_order(case, None, False)), 2)
            self.assertEqual(len(bench.job_order(case, None, True)), 1)
            self.assertEqual(set(scenes.plan(case)["order"]), {"A","B"})

    def test_stop_does_not_retry_or_start_another_case(self):
        args = SimpleNamespace(action="all", variant=None, quick=False, watch=False, attempts=4)
        def cancel(paths, path, *unused):
            with (self.root/".queue").open("a") as other:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            bench.cancel(paths["runs"])
            return False
        with (self.root/".queue").open("a+") as lock, patch.object(bench, "take", side_effect=cancel) as take:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(bench.run_series({"runs":self.root}, args, lock), 2)
            take.assert_called_once()
            path = self.root/(self.root/".queue").read_text().strip()
            self.assertTrue(json.loads((path/"series.json").read_text())["cancelled"])
        with self.assertRaisesRegex(ValueError,"no active"):
            bench.cancel(self.root)

    def test_profile_isolation_and_preview(self):
        source, support = self.root/"slot", self.root/"fixture.dll"
        source.write_bytes(b"fixture")
        support.touch()
        path = self.root/"take"
        bench.stage({"slot":source, "social":support}, path, "step", "B")
        slot = next(path.rglob("SGTA411"))
        self.assertFalse(slot.samefile(source))
        slot.write_bytes(b"changed")
        self.assertEqual(source.read_bytes(), b"fixture")
        meta = dict(scope="mac_visual", interactive=True, status="started")
        bench.write(path/"take.json",meta)
        args = SimpleNamespace(take=path, action="step", camera=[1,0,50,0,0,0,480])
        bench.control(args)
        self.assertTrue((path/"pause").exists() and (path/"step").exists())
        self.assertEqual((path/"camera.txt").read_text().strip(), "1 0 50 0 0 0 480")
        args.action = "resume"
        bench.control(args)
        self.assertFalse((path/"pause").exists() or (path/"step").exists())
        args.camera[-1] = 900
        with self.assertRaises(ValueError):
            bench.control(args)
        meta["interactive"] = False
        bench.write(path/"take.json",meta)
        with self.assertRaisesRegex(ValueError, "interactive"):
            bench.control(args)

    def test_completed_series(self):
        run = self.root/"run"
        take = run/"wheel"
        take.mkdir(parents=True)
        (take/"take.json").touch()
        series = dict(scope="mac_visual", ok=["wheel"], failed=["broken"])
        bench.write(run/"series.json", series)
        self.assertEqual(bench.completed(run), [take])
        self.assertEqual(bench.completed(take), [take])
        series["ok"] = [".."]
        bench.write(run/"series.json", series)
        with self.assertRaises(ValueError):
            bench.completed(run)

    def test_spatial_gust_needs_actual_ps_in_each_frame(self):
        directory = self.root/"fold-traces"/"capture"
        directory.mkdir(parents=True)
        events = dict(gust_trace=[], gust_fallback=[])
        phases, draws = [], []
        for i, program in enumerate(((2436,1118428949,3852840181), (2600,1972229422,3946130094))):
            first = (i+1)*300
            events["gust_trace"].append(dict(first=first, ms=i*9000+2550))
            phases.append(dict(anchors=[{},dict(first=first)], start_ms=i*9000))
            for n in range(first, first+3):
                (directory/f"{n}.bin").touch()
                draws.append([SimpleNamespace(call=SimpleNamespace(hr=0),
                               states={"state.shader": SimpleNamespace(args=(0,)*5+program)})])
        with patch.object(scenes.frame_diff,"read"), patch.object(scenes.frame_diff,"draws",side_effect=draws):
            self.assertEqual([x["pixel_slot"] for x in scenes.rain_programs(self.root,events,phases)], [2,3])
        draws[4] = draws[1]
        with patch.object(scenes.frame_diff,"read"), patch.object(scenes.frame_diff,"draws",side_effect=draws):
            with self.assertRaisesRegex(ValueError, "expected one rain"):
                scenes.rain_programs(self.root,events,phases)

    def test_shader_mismatch(self):
        with self.assertRaisesRegex(ValueError,"missing FoldInputs"):
            scenes.water_program(self.root)
        trace = self.root/"fold-traces"/"capture"/"120.bin"
        trace.parent.mkdir(parents=True)
        trace.touch()
        def state(idx, values):
            return SimpleNamespace(args=(0,)*idx+values)
        def shader(ps):
            return state(1, scenes.iv_ripple_draw.VS+(0,)+ps)
        states = {"state.depth":state(11,(1,3,0,240)), "state.vb0":state(2,(36,)),
                  "state.viewport":state(11,(1,5,6,1)), "state.shader":shader((908,2754349738,3477326547))}
        draw = SimpleNamespace(call=SimpleNamespace(op="dev_draw_primitive",args=(0,5),hr=0), states=states)
        with patch.object(scenes.frame_diff,"read"), patch.object(scenes.frame_diff,"draws",return_value=[draw]):
            with self.assertRaisesRegex(ValueError,"differs from Fold"):
                scenes.water_program(self.root)
            states["state.shader"] = shader(scenes.iv_ripple_draw.PS)
            self.assertEqual(scenes.water_program(self.root)["sampled_frames"], [120])
            draw.call.hr = -1
            with self.assertRaisesRegex(ValueError,"incorrect water"):
                scenes.water_program(self.root)


if __name__ == "__main__":
    unittest.main()
