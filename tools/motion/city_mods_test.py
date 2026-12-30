"""Synthetic content only. Exercise the same marker and receipts as the Mac host."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import city_mods as mods


class Content(unittest.TestCase):
    def test_visit_menu_keeps_layer_quality_and_fight_choices_independent(self):
        # Capture the real Bash argument vector in a private directory. Neither
        # the lock check nor the game runs in this test.
        stub = self.root/"python3"
        stub.write_text('#!/bin/sh\n[ "$2" = tools/motion/duel.py ] || exit 0\n'
                        'printf "%s\\n" "$@" > "$CITY_RUNS/args"\n')
        stub.chmod(0o700)
        env = dict(PATH=f"{self.root}:/usr/bin:/bin", CITY_RUNS=str(self.root),
                   CITY_PACKS="my packs", CITY_BINS="my builds", MACPROFILE="test profile")
        def menu(*choices, reject=False):
            output = self.root/"args"
            output.unlink(missing_ok=True)
            run = subprocess.run(["/bin/bash", "tools/motion/play_city.sh"], cwd=mods.ROOT,
                                 env=env, input="\n".join(choices)+"\n", text=True, capture_output=True)
            self.assertEqual(run.returncode == 0, not reject, run.stderr)
            self.assertEqual(output.exists(), not reject)
            if not reject:
                args = output.read_text().splitlines()
                self.assertNotIn("--wave", args)
                return args
        def value(args, name):
            return args[args.index("--"+name)+1] if "--"+name in args else None
        for i, layer in enumerate(("vanilla","enhanced","experimental","remake"), 1):
            args = menu(str(i),"13","1")
            self.assertEqual((value(args,"layer"),value(args,"street-detail")),(layer,"textures"))
            for flag in ("--ff-meter","--ff-emissive","--mod-pack"):
                self.assertEqual(flag in args, i in (2,4))
        default = menu("","","","")
        self.assertEqual((value(default,"input"),value(default,"roam-minutes")),("avenue","5"))
        self.assertNotIn("--street-detail",menu("1-","13"))
        self.assertNotIn("--street-height",default)
        menu("2+","13","18", reject=True)
        self.assertEqual(value(menu("3*","13"),"street-detail"),"both")
        self.assertNotIn("--ff-meter",menu("2","13","18"))
        self.assertNotIn("--ff-emissive",menu("4","1","17"))
        self.assertEqual(value(menu("4","13","19"),"mod-pack"),"my packs/ce-night-lamps-both")
        for actor, rule in (("3","contact-both"),("3+","contact-y"),("3-","contact")):
            args = menu("4-","4",actor,"1")
            self.assertEqual((value(args,"opponent"),value(args,"profile")),("builder",rule))
            self.assertNotIn("--street-detail",args)
        for bad in (("4+-","13","1"), ("2","4","3+","1"), ("4","7","19")):
            menu(*bad, reject=True)

    def test_xenon_requires_the_exact_standalone_shader(self):
        shader = self.root/"gamma.ps"
        shader.write_bytes(bytes(516))
        with self.assertRaisesRegex(ValueError, "852-byte"):
            mods.xenon_shader(shader)
        shader.write_bytes(bytes(852))
        with self.assertRaisesRegex(ValueError, "wrong Xenon"):
            mods.xenon_shader(shader)
        with patch.object(mods, "XENON_SHA", sha256(bytes(852)).hexdigest()):
            self.assertEqual(mods.xenon_shader(shader), bytes(852))
            link = self.root/"link.ps"
            link.symlink_to(shader)
            with self.assertRaisesRegex(ValueError, "regular file"):
                mods.xenon_shader(link)

    def test_member_selection_is_separate_from_open_and_load(self):
        prefix = "[FoldSelection] "
        name = "house.wdr"
        def watch(*rows):
            return prefix+"watch="+name+"\n"+"\n".join(prefix+"name="+name+" state="+row for row in rows)
        accepted = "accepted id=7 slot=0 bytes=605 img=Old street.img stream=0"
        first = accepted.replace("accepted", "retained")
        last = first[:-1]+"1"
        result = mods.selection(watch(accepted, "rejected candidate=2", first, last), name)
        self.assertTrue(result["retained"])
        self.assertEqual((result["size"], result["stream"]), (605, [0, 1]))
        for rows in [(accepted,), (first, last), (accepted, first),
                     (accepted, first, last.replace("605", "606")), (accepted, first, "changed id=7"),
                     (accepted, "unknown id=7", first, last), ("unconfirmed matches=0",)*2]:
            self.assertFalse(mods.selection(watch(*rows), name)["retained"])
        for bad in ("name", "../x.wft", "name.wdr\n", "a"*20+".wtd", "a b.img", ""):
            with self.assertRaises(ValueError):
                mods.watch_name(bad)
        with self.assertRaises(ValueError):
            mods.selection(watch(first, last), "shop.wdr")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = "update/a/common.img"
        self.path = self.root/"modpack"/self.image
        self.path.parent.mkdir(parents=True)
        payload = b"private sample"
        self.path.write_bytes(payload)
        self.index = self.root/"modpack/index.tsv"
        self.marker = self.root/"fold-modpack"
        self.index.write_bytes(("fold8-mod-1\tdata\nimg\t%d\t%s\t%s\n" %
                                (len(payload), sha256(payload).hexdigest(), self.image)).encode())
        self.key = sha256(self.index.read_bytes()).hexdigest()
        self.marker.write_text(self.key)
        guard = patch.dict(mods.INDICES, {("data", "both"): self.key}, clear=True)
        guard.start()
        self.addCleanup(guard.stop)

    def test_axes(self):
        for layer in mods.LAYERS:
            for changed in (False, True):
                for root in (self.root, None):
                    with self.subTest(layer=layer, changed=changed, loaded=bool(root)):
                        if (changed == (layer in ("experimental", "remake")) and
                                bool(root) == (layer in ("enhanced", "remake"))):
                            result = mods.layer_inputs(layer, root, changed)
                            self.assertEqual(bool(result), bool(root))
                        else:
                            with self.assertRaises(ValueError):
                                mods.layer_inputs(layer, root, changed)
        with self.assertRaises(ValueError):
            mods.layer_inputs(None, self.root, False)

    def test_payload_same_size(self):
        self.path.write_bytes(b"private samplE")
        with self.assertRaisesRegex(ValueError, "changed mod"):
            mods.verify(self.root)

    def test_impact_reuses_the_existing_emitter_without_changing_other_fields(self):
        baseline = (b'<LifeRangeOffset x="0.000000" y="0.600000"/>\r\n'
                    b'<collisionLifeModifier x="0.100000" y="0.050000"/>\r\n')
        change, option = mods.edits("rain-impact")[mods.EMITTER]
        self.assertEqual(change(baseline, option), baseline.splitlines(keepends=True)[0] +
                         b'<collisionLifeModifier x="0.030000" y="0.100000"/>\r\n')
        for bad in (baseline*2, baseline.replace(b"0.050000", b"0.030000"),
                    baseline+b'<collisionLifeModifier x="0" y="1"/>'):
            with self.assertRaises(ValueError):
                change(bad, option)

    def test_rain_edits_one_generic_value_in_the_private_pack(self):
        baseline = (b"rain.NumberParticles.ps3\t4096\t\t\r\n"
                    b"rain.NumberParticles\t4096\t\t\r\n"
                    b"rain.diffuse\t1.00\t\t\r\n")
        for variant, (key, value, _) in mods.RAIN.items():
            old = b"rain." + key.encode() + b"\t" + (b"1.00" if key=="diffuse" else b"4096")
            new = b"rain." + key.encode() + b"\t" + value.encode()
            self.assertEqual(mods.rain_setting(baseline,variant), baseline.replace(old,new))
            for bad in (baseline*2, baseline.replace(old,new),
                        baseline+b"rain."+key.encode()+b".win32\t2048\n"):
                with self.assertRaises(ValueError):
                    mods.rain_setting(bad,variant)
            with patch.dict(mods.INDICES, {("shaders", "ff"): self.key}):
                for tier, provider in (("data","both"), ("shaders","ff")):
                    with self.assertRaisesRegex(ValueError, "complete FF2"):
                        mods.select(None,None,tier,provider,None,variant)

    def test_road_controls_only_change_the_intended_sources(self):
        baseline = (b"[MISC]\r\nConsoleCarReflectionsAndDirt = 1  // cars\r\n"
                    b"[FOG]\r\nVolFogFarClip = 4500.0   // metres\r\n")
        self.assertEqual(set(mods.edits("pc-cars")), {mods.INI})
        self.assertEqual(set(mods.edits("fog-1500")), {mods.INI, mods.SETTINGS})
        self.assertEqual(mods.edits("fog-1500")[mods.SETTINGS], (mods.single_effect, "fog"))
        for variant, (before, after, _) in mods.INI_EFFECTS.items():
            good = mods.ini_setting(baseline, variant)
            self.assertEqual(good, baseline.replace(before, after))
            for bad in (b"", baseline*2, good, baseline.replace(before, before+b"0"),
                        baseline+before.split()[0]+b"=1\r\n"):
                with self.assertRaises(ValueError):
                    mods.ini_setting(bad, variant)
            with self.assertRaisesRegex(ValueError, "complete FF2"):
                mods.select(None, None, "data", "both", None, variant)

    def test_isolated_profile_changes_only_one_setting(self):
        baseline = (b"[FOG]\r\nVolumetricFog=0\r\n[MISC]\r\nSunShafts=0\r\n"
                    b"AmbientOcclusion= 0\r\nAntialiasing=0\r\nToneMapping=1\r\n"
                    b"[SHADOWS]\r\nShadowFilter=1\r\nExtraNightShadows= 3\r\n")
        generated = set()
        for name in mods.EFFECTS:
            alternate = mods.single_effect(baseline, name)
            if name == "pc-exposure":
                self.assertEqual(alternate, baseline.replace(b"[MISC]\r\n",
                                 b"[MISC]\r\nConsoleAutoExposure=0\r\n"))
            else:
                self.assertEqual(len(baseline), len(alternate))
                self.assertEqual(sum(a != b for a, b in zip(baseline, alternate)), 1)
            generated.add(alternate)
            for bad in (b"", baseline*2, alternate):
                with self.assertRaises(ValueError):
                    mods.single_effect(bad, name)
            with self.assertRaises(ValueError):
                mods.select(None, None, "data", "both", None, name)
        self.assertEqual(len(generated), len(mods.EFFECTS))

    def test_untrusted_marker_and_index(self):
        self.index.write_bytes(self.index.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError, "changed index"):
            mods.verify(self.root)
        self.marker.write_text(sha256(self.index.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, "unknown pack"):
            mods.verify(self.root)

    def test_redirect(self):
        target = self.root/"redirected"
        self.path.parent.rename(target)
        self.path.parent.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            mods.verify(self.root)

    def test_order_and_openings(self):
        pack = mods.verify(self.root)
        header = "[FoldPack] episode=0 FF=0 index="+self.key+"\n"
        opened = "[FoldPack] open "+self.image+"\n"
        registered = "[FoldPack] register "+self.image+"\n"
        self.assertEqual(mods.receipt(header+opened+registered, pack), [self.image])
        for bad in (header, header+opened, header+registered, header+registered*2+opened, opened+registered):
            with self.assertRaises(ValueError):
                mods.receipt(bad, pack)
        with self.assertRaises(ValueError):
            mods.receipt(header+opened+registered, None)
        self.assertEqual(mods.receipt("standard\n", None), [])

    def test_shader_files_alone_do_not_prove_a_rendered_frame(self):
        root = "update/common/shaders/win32_30/"
        opened = [root+"gpuptfx_update.fxc", root+"deferred_lighting.fxc", root+"gta_rmptfx_gpurender.fxc"]
        log = ("[FF512] episode=0 shaders=1 dirt=1\n[FF512] pre-alpha R32F 960x540\n"
               "[FF512] CE post 960x540 depth=1\n"
               "[FF512] post=121 depth=121 failed=0 clip=0.05 ratio=30000 tone=1 "
               "softness=3 unclamp=1 filter=1 tree=1 night=1\n")
        mods.check_renderer(log, opened)
        mods.check_renderer(log, opened, size=(960,540))
        mods.check_renderer(log.replace("960x540","1280x720"), opened, size=(1280,720))
        for other in (log, log.replace("960x540","1280x720",1), log.replace("post 960","post 1280"),
                      log+"[FF512] CE post 1280x720 depth=1\n"):
            with self.assertRaises(ValueError):
                mods.check_renderer(other, opened, size=(1280,720))
        with self.assertRaises(ValueError):
            mods.check_renderer(log, opened[:2])
        for bad in ("", log.split("[FF512] post=")[0], log.replace("tone=1", "tone=0"),
                    log.replace("failed=0", "failed=1"), log.replace("ratio=30000", "ratio=nan")):
            with self.assertRaises(ValueError):
                mods.check_renderer(bad, opened)
        setup = "dirt=1 fog=0 shafts=0 AO=0 AA=0"
        actual = log.replace("dirt=1", setup).rstrip()+" volume=0 density=0.005 sky=0 rays=0 aa=0 ao=0\n"
        mods.check_renderer(actual, opened)
        base = actual.rstrip()+" no_shift=1 bias=8 chss=0\n"
        mods.check_renderer(base, opened)
        normal = base.replace("dirt=1", "dirt=1 night=3 headlights=1 vehicles=1")
        lamps = base.replace("dirt=1", "dirt=1 night=1 headlights=0 vehicles=1")
        mods.check_renderer(normal, opened)
        mods.check_renderer(lamps, opened, "night-lamps")
        for sample, effect in ((normal, "night-lamps"), (lamps, None), (base, "night-lamps"),
                               (lamps.replace("vehicles=1", "vehicles=0"), "night-lamps"),
                               (lamps.replace("headlights=0", "headlights=1"), "night-lamps")):
            with self.assertRaisesRegex(ValueError, "setup differs"):
                mods.check_renderer(sample, opened, effect)
        cars = base.replace("dirt=1", "dirt=0")
        short = base.replace("fog=0", "fog=1").replace("volume=0", "volume=1")
        mods.check_renderer(cars, opened, "pc-cars")
        mods.check_renderer(short, opened, "fog-1500")
        for sample, effect in ((cars, None), (base, "pc-cars"), (short, "pc-cars"),
                               (short.replace("ratio=30000", "ratio=90000"), "fog-1500"),
                               (short.replace("volume=1", "volume=0"), "fog-1500")):
            with self.assertRaises(ValueError):
                mods.check_renderer(sample, opened, effect)
        shaders = opened+[root+"rage_postfx.fxc"]
        console = base.rstrip()+" exposure=0.11111111\n"
        pc = base.rstrip()+" exposure=0.0625\n"
        mods.check_renderer(console, shaders)
        mods.check_renderer(pc, shaders, "pc-exposure")
        for text, files, effect in ((pc, shaders, None), (console, shaders, "pc-exposure"),
                                    (pc, opened, "pc-exposure"), (base, shaders, "pc-exposure"),
                                    (console+pc.splitlines()[-1], shaders, "pc-exposure"),
                                    (pc.replace("0.0625", "nan"), shaders, None)):
            with self.assertRaisesRegex(ValueError, "exposure"):
                mods.check_renderer(text, files, effect)
        options = dict(scene_hour=21, high_shadows=True)
        timed = base.rstrip()+" shadows=4 clock=1 scene_h=21 scene_m=49 base_h=8 base_m=45\n"
        mods.check_renderer(timed, opened, **options)
        for bad in (base, timed.replace("clock=1","clock=0"), timed.replace("shadows=4","shadows=3"),
                    timed.replace("scene_h=21","scene_h=8"), timed.replace("scene_m=49","scene_m=50"),
                    timed.replace("base_m=45","base_m=60")):
            with self.assertRaises(ValueError):
                mods.check_renderer(bad, opened, **options)
        with self.assertRaises(ValueError):
            mods.check_renderer(timed, opened)
        city, end = "IvTrial: city_start ms=55\n", "IvTrial: city_end ms=15055\n"
        restored = timed.splitlines(keepends=True)[-1].replace("scene_h=21", "scene_h=4294967295")
        mods.check_renderer(city+timed+end+restored, opened, **options)
        for variant, h in (("rain-bright",32), ("rain-8192",64), ("rain-16384",128)):
            active = f"IvTrial: rain ms=210 mission=0 grid_w=128 grid_h={h}\n"
            files = [*opened,mods.VISUAL]
            take = city+base+active+active.replace("210","560")+end
            mods.check_renderer(take, files, variant)
            for bad in (take.replace("128 grid","127 grid",1), take.replace("mission=0","mission=1",1),
                        take.replace("grid_h=","wrong="), city+base+end+active*2, base+active*2):
                with self.assertRaises(ValueError):
                    mods.check_renderer(bad, files, variant)
            with self.assertRaises(ValueError):
                mods.check_renderer(take, opened, variant)
        impact = "IvTrial: rain ms=210 mission=0 grid_w=128 grid_h=32 life_x=0.03 life_y=0.1\n"
        files = [*opened,mods.VISUAL,mods.EMITTER]
        take = city+base+impact+impact.replace("210","560")+end
        mods.check_renderer(take, files, "rain-impact")
        for bad in (take.replace("0.03","0.1",1),take.replace("life_y=","missing=",1),
                    take.replace("grid_h=32","grid_h=64"),take.replace("0.03","nan",1)):
            with self.assertRaises(ValueError):
                mods.check_renderer(bad, files, "rain-impact")
        with self.assertRaises(ValueError):
            mods.check_renderer(take, files[:-1], "rain-impact")
        for bad in (city+end+timed, city+timed, city+restored+timed+end,
                    city+timed+end+restored.replace("failed=0","failed=1")):
            with self.assertRaises(ValueError):
                mods.check_renderer(bad, opened, **options)
        gamma = "[FF512] xenon=121 submitted=121 failed=0 size=960x540\n"
        mods.check_renderer(base+gamma, opened, "xenon")
        for bad in ("", gamma.replace("121", "1"), gamma.replace("960", "961"),
                    gamma.replace("submitted=121", "submitted=120"),
                    gamma.replace("failed=0", "failed=1")+gamma):
            with self.assertRaisesRegex(ValueError, "Xenon"):
                mods.check_renderer(base+bad, opened, "xenon")
        with self.assertRaisesRegex(ValueError, "Xenon"):
            mods.check_renderer(base+gamma, opened)
        with patch.dict(mods.INDICES, {("shaders", "both"): "synthetic"}):
            with self.assertRaisesRegex(ValueError, "xenon-ps"):
                mods.select(None, None, "shaders", "both", None, "xenon")
            with self.assertRaisesRegex(ValueError, "xenon-ps"):
                mods.select(None, None, "shaders", "both", None, "smaa", self.root)
        notone = base.replace("tone=1", "tone=0").replace("no_shift=1", "no_shift=0")
        sharp = base.replace("softness=3", "softness=1.5").replace("bias=8", "bias=5")
        chss = sharp.replace("chss=0", "chss=1")
        for variant, sample in (("notone", notone), ("sharp", sharp), ("chss", chss)):
            mods.check_renderer(sample, opened, variant)
            for other in (base, notone, sharp, chss):
                if sample != other:
                    with self.assertRaises(ValueError):
                        mods.check_renderer(other, opened, variant)
            with self.assertRaises(ValueError):
                mods.check_renderer(sample, opened)
            with self.assertRaises(ValueError):
                mods.check_renderer(sample+base.splitlines()[-1], opened, variant)
        with self.assertRaises(ValueError):
            mods.check_renderer(notone.replace("no_shift=0","no_shift=1"), opened, "notone")
        with self.assertRaises(ValueError):
            mods.check_renderer(sharp.replace("bias=5","bias=8"), opened, "sharp")
        for mode, cfg, field in (("fxaa","AA=1","aa=121"), ("smaa","AA=2","aa=121"),
                                 ("ao","AO=1","ao=120"), ("sun","shafts=1","rays=121"), ("fog","fog=1","volume=1")):
            requested = actual.replace(cfg[:-1]+"0", cfg)
            with self.assertRaises(ValueError):
                mods.check_renderer(requested, opened, mode)
            active = requested.replace(field.split("=")[0]+"=0", field)
            if mode == "sun":
                with self.assertRaisesRegex(ValueError, "sky"):
                    mods.check_renderer(active, opened, mode)
                active = active.replace("sky=0", "sky=121")
            mods.check_renderer(active, opened, mode)
            with self.assertRaises(ValueError):
                mods.check_renderer(active, opened)


if __name__ == "__main__":
    unittest.main()
