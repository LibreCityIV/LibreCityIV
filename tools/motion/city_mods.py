"""Build a read-only IV city pack. Only user-supplied, pinned files may enter a take."""
import argparse
import configparser
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

import various

ROOT = Path(__file__).resolve().parents[2]
FF2 = "9ea29a57c889e2d4cea4bc2a7aa23f50c65d7711b9348f339be6dd71931767ad"
# SDK6 source packs contain many other mods. Pin each resulting IV selection as
# well as the individual files. Single providers are only for fault isolation.
INDICES = {
    ("data", "both"): "2bd65a343a9e0db8a18c27f43607274d484c207eb6bb2cfd34a74226d9126170",
    ("shaders", "both"): "b997b581a78d709537ca7cfb220d5979238b9f7824ea43244063ccce346561b7",
    ("data", "ff"): "0f0c5911a6705c3eccdffab52dd366a7f8001b2dea5703da0c2dd2c3c4928f53",
    ("shaders", "ff"): "1d9a9a0afe197d17cca2b685195f0a8832f1dc88c76589b068483d38be49d4b6",
    ("data", "vf"): "6b309cb0ee65a473b49a204ec607e949d69948f6ee119ab795c1bccac6dbf4e6",
    ("data", "iv27"): "d26d98e266d2eccd6650807dad3a3aa0fc8dea294671ee7af30d8da5c5017e27",
}
LAYERS = ("vanilla", "enhanced", "experimental", "remake")
SETTINGS = "plugins/GTAIV.EFLC.FusionFix.cfg"
INI = "plugins/GTAIV.EFLC.FusionFix.ini"
VISUAL = "update/common/data/visualsettings.dat"
EMITTER = "update/pc/data/effects/gtarainemitter.xml"
# Isolate one FF rain parameter. Keep its GPU update and draw shaders paired.
# The final pack index pins the modified data bytes as well as their length.
RAIN = {
    "rain-8192": ("NumberParticles", "8192", "9f0b8129312222779a11541718b99191e93d3f7341bdefa36abf8b7fa279bc66"),
    "rain-16384": ("NumberParticles", "16384", "94ac7a0bf8d574b46505d309f341f6c520b269da3c88dd24bb163463eb591b36"),
    "rain-bright": ("diffuse", "1.15", "47051caf95abac9ac1530f6b05005408e190c85b73c6b593fef099ba5399c6a5"),
}
# One setting in a private copy of FF2. Pin the resulting IV + VF index too.
# Inverse controls remove one enabled FF2 setting. Keep Bloom on.
EFFECTS = {
    "smaa": ("Antialiasing", "2", "4a9908e41384c5aaeafdaa3b39481a6198ec4b8675cb16a15fb3044e21b9ddf9"),
    "fxaa": ("Antialiasing", "1", "1df3e9301a065943df4ad9209e82eafb78ecbf24611838dd8286eb0e523e13ca"),
    "fog": ("VolumetricFog", "1", "caec2a469bdae511a6fd7bb2bad0b45a05753a7e876e204d990cd28e306b5bd5"),
    "sun": ("SunShafts", "1", "a1e3b433fa0f278e2d63fedcff69f0c6a3e5f76d27821fc960e32a13afc8b2c5"),
    "ao": ("AmbientOcclusion", "1", "3554e2a9fd2e1147ff8b1a727bc5a900d9442f5a8550bb68e95a94f2f10a2386"),
    "notone": ("ToneMapping", "0", "5621664311605f068c8b3cd96af3b647f57f6e8e79684383eb28c07568249bb2"),
    "pc-exposure": ("ConsoleAutoExposure", "0", "cf3c9a67bd2e9ed52d0c3f6ba4218b1fc878925615350ce85bffad57579a1117"),
    "sharp": ("ShadowFilter", "0", "c3d77288475120eaa3ec8ecd40df6f765d725186cada1ce1a2982afe8afb7d9d"),
    "chss": ("ShadowFilter", "2", "e98629f7a6e93c33c0c0feb57b4c2b72a8273b6948a6917ae5d08d2d617e2629"),
    # FF 5.1.2 mode 1 keeps the lamppost and vehicle flags, unlike mode 2.
    "night-lamps": ("ExtraNightShadows", "1", "bfba1f445af53667749fa9304e78534800962e24ac718ea44a2ccd4ddd2fc4e8"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def regular(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
            f"expected a private regular file: {path}")
    return path


# Packaged PS 3.0 from 5.1.2 ConsoleGamma_Dither, resource 134, not
# ConsoleGamma.fx. SDK6's ff-resources.bin omits both gamma techniques.
XENON = "update/common/shaders/ff_xenon.ps"
XENON_SHA = "5540e57adf069805e44bc0f63285ad74e03a4cb392e811000eff963cfc0f8762"
XENON_INDEX = "e96ada99b9a6c2e46df986b402802f8c2a902671a44cf25f916cc67dd7eec2fd"
# Stay on the same road. Isolate volume from FF's longer view distance,
# and its vehicle option from the independent global reflection multiplier.
INI_EFFECTS = {
    "fog-1500": (b"VolFogFarClip = 4500.0", b"VolFogFarClip = 1500.0",
                 "e15958a1d029c8486d49a70901b94ba0633c2b55fd19a7d03f75df8514aaa427"),
    "pc-cars": (b"ConsoleCarReflectionsAndDirt = 1", b"ConsoleCarReflectionsAndDirt = 0",
                "36d09a55e308c72496b310d4baec2c21622c2a6d9530a570e058e000bd6ace1d"),
}
VARIANTS = {name: data[2] for name, data in (EFFECTS | RAIN | INI_EFFECTS).items()}
VARIANTS["xenon"] = XENON_INDEX
VARIANTS["rain-impact"] = "cc88d2c17c00399e992f236452693798fc8486fab61a444363393a3fa8dd7350"
RAIN_EFFECTS = set(RAIN) | {"rain-impact"}


def ini_setting(raw, effect):
    before, after, _ = INI_EFFECTS[effect]
    key = before.split()[0]
    require(len(re.findall(rb"(?m)^[ \t]*"+key+rb"[ \t]*=", raw)) == 1, "ambiguous FF INI setting")
    data, count = re.subn(rb"(?m)^"+re.escape(before)+rb"(?=[ \t\r]|$)", after, raw)
    require(count == 1, "expected the pinned FF INI setting")
    return data


def profile_effect(effect):
    return "fog" if effect == "fog-1500" else effect


def edits(effect):
    cfg = profile_effect(effect)
    files = {}
    if cfg in EFFECTS:
        files[SETTINGS] = (single_effect, cfg)
    if effect in INI_EFFECTS:
        files[INI] = (ini_setting, effect)
    if effect in RAIN:
        files[VISUAL] = (rain_setting, effect)
    if effect == "rain-impact":
        files[EMITTER] = (rain_impact, effect)
    return files


def rain_impact(raw, effect):
    """Keep FF's four rain impact frames within the existing 120 ms atlas."""
    source = b'<collisionLifeModifier x="0.100000" y="0.050000"/>'
    replacement = b'<collisionLifeModifier x="0.030000" y="0.100000"/>'
    require(effect == "rain-impact" and raw.count(b"<collisionLifeModifier") == 1 and
            source in raw, "expected the pinned FF rain impact settings")
    return raw.replace(source, replacement)


def xenon_shader(shader):
    """The optional final pass takes a standalone pixel shader as input."""
    source = regular(shader)
    require(source.stat().st_size == 852, "expected the 852-byte Xenon pixel shader")
    code = source.read_bytes()
    require(sha256(code).hexdigest() == XENON_SHA, "wrong Xenon shader")
    return code


def indexed(root, allowed):
    require(not root.is_symlink() and not (root/"modpack").is_symlink(), "linked pack")
    marker = regular(root/"fold-modpack")
    require(marker.stat().st_size == 64, "invalid marker")
    key = marker.read_bytes().decode("ascii")
    require(key in allowed, "unknown pack, profile or provider")
    index = regular(root/"modpack/index.tsv")
    require(0 < index.stat().st_size < 2**21, "invalid index size")
    raw = index.read_bytes()
    require(sha256(raw).hexdigest() == key, "changed index")
    return key, [line.split("\t") for line in raw.decode("ascii").splitlines()[1:]]


def check_profile(pack, effect=None):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    with regular(pack/SETTINGS).open() as stream:
        cfg.read_file(stream)
    setting = profile_effect(effect)
    key, value = EFFECTS[setting][:2] if setting in EFFECTS else (None, None)
    require(cfg.get("MISC", "ConsoleAutoExposure", fallback="1") ==
            ("0" if effect == "pc-exposure" else "1"), "unexpected FF exposure setting")
    with (ROOT/"fold8/mods/profiles.tsv").open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            expected = value if row["key"] == key else row["ff2"]
            require(cfg.get(row["section"], row["key"], fallback=None) == expected,
                    f"unexpected FF2 setting {row['key']}")


def single_effect(raw, effect):
    key, value, _ = EFFECTS[effect]
    if effect == "pc-exposure":
        # FF2 omits this field. FF 5.1.2 and SDK6 both default to 1.
        section = b"[MISC]\r\n"
        require(raw.count(section) == 1 and key.encode() not in raw, "expected implicit FF2 exposure")
        return raw.replace(section, section + f"{key}={value}\r\n".encode("ascii"))
    original = {"ToneMapping": b"1", "ShadowFilter": b"1", "ExtraNightShadows": b"3"}.get(key, b"0")
    pattern = rb"(?m)^(%s=[ ]*)%s(?=\r?$)" % (key.encode("ascii"), original)
    changed, count = re.subn(pattern, lambda m: m[1]+value.encode("ascii"), raw)
    require(count == 1, "expected exactly one original FF2 setting")
    return changed


def rain_setting(raw, effect):
    key, value, _ = RAIN[effect]
    original = b"4096" if key == "NumberParticles" else b"1.00"
    # .win32 overrides the generic key. Do not edit the PS3 entry.
    prefix = b"rain." + key.encode("ascii")
    keys = [r.split()[0].lower() for r in raw.splitlines() if r.strip()]
    require(keys.count(prefix.lower()) == 1 and prefix.lower()+b".win32" not in keys,
            "ambiguous FF rain settings")
    pattern = rb"(?m)^(%s\t)%s(?=[ \t]*\r?$)" % (re.escape(prefix), re.escape(original))
    data, count = re.subn(pattern, lambda m: m[1]+value.encode("ascii"), raw)
    require(count == 1, "expected the original FF rain value")
    return data


def verify(root):
    variants = {digest: name for name, digest in VARIANTS.items()}
    editions = {value: pair for pair, value in INDICES.items()}
    key, rows = indexed(root, editions.keys() | variants.keys())
    effect = variants.get(key)
    tier, provider = ("shaders", "both") if effect else editions[key]
    pack = root/"modpack"
    for _, size, expected, name in rows:
        path = pack/name
        require(not any(parent.is_symlink() for parent in path.parents if parent.is_relative_to(pack))
                and regular(path).stat().st_size == int(size), f"invalid pack file {name}")
        digest = sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        require(digest.hexdigest() == expected, f"changed mod {name}")
    if tier == "shaders":
        check_profile(pack, effect)
    return dict(index=key, tier=tier, provider=provider, effect=effect, files=len(rows),
                images=[name for kind, _, _, name in rows if kind == "img"])


def select(ff2, update, tier, provider, supplement, effect=None, xenon_ps=None):
    require((tier, provider) in INDICES, "shader tier requires FusionFix")
    require(effect is None or (effect in VARIANTS and (tier, provider) == ("shaders", "both")),
            "individual FF effects require the complete FF2 + VF shader pack")
    require((effect == "xenon") == (xenon_ps is not None), "provide --xenon-ps only with --effect xenon")
    items = []
    changes = edits(effect)
    if provider != "vf":
        require(ff2, "provide --ff2")
        _, rows = indexed(ff2, {FF2})
        check_profile(ff2/"modpack")
        for kind, size, digest, name in rows:
            if {"tlad", "tbogt"} & set(name.lower().split("/")[:-1]):
                continue
            if tier == "data" and (kind == "config" or name.startswith("update/common/shaders/")):
                continue
            src = ff2/"modpack"/name
            if name in changes:
                data = regular(src).read_bytes()
                require(sha256(data).hexdigest() == digest, "changed FF2 source settings")
                modify, option = changes[name]
                src = modify(data, option)
                size = str(len(src))
                digest = sha256(src).hexdigest()
            items.append(((kind, size, digest, name), src))
    if effect == "xenon":
        items.append((("file", "852", XENON_SHA, XENON), xenon_shader(xenon_ps)))
    if provider != "ff":
        require(update, "provide --vf-update")
        if provider == "iv27":
            sources = {rel: update/rel for rel in various.select(update, "verified")}
        else:
            require(supplement, "provide --supplement with the three VF 2.5 interiors")
            sources = various.select_full(update, supplement)
        fingerprints = various.FILES | various.INTERIORS
        for rel, source in sources.items():
            size, digest = fingerprints[rel]
            kind = "img" if rel in various.IMAGES else "file"
            items.append(((kind, str(size), digest, "update/"+rel), source))
    # Both pre-sorted IMG lists already have common before IV. Preserve FF
    # then Various Fixes as in SDK6 modpack.registration and FF imgloader.
    def order(item):
        kind, _, _, name = item[0]
        return ("img", "file", "config").index(kind), name if kind == "file" else ""
    items.sort(key=order)
    header = "fold8-mod-1\t" + ("ff512-fxc" if tier == "shaders" else "data")
    index = ("\n".join([header] + ["\t".join(row) for row, _ in items]) + "\n").encode("ascii")
    expected = INDICES[tier, provider]
    if effect:
        expected = VARIANTS[effect]
    require(sha256(index).hexdigest() == expected, "unexpected IV selection or order")
    return items, index


def build(out, ff2, update, tier="data", provider="both", supplement=None, effect=None, xenon_ps=None):
    require(not out.is_symlink() and not out.exists() and out.parent.is_dir(), "choose a fresh private path")
    out = out.resolve()
    require(not any((p/".git").exists() for p in out.parents), "do not store packs under Git")
    require(not any(out.is_relative_to(p.resolve()) for p in (ff2, update, supplement) if p), "pack inside input")
    items, index = select(ff2, update, tier, provider, supplement, effect, xenon_ps)
    out.mkdir(mode=0o700)
    try:
        for row, src in items:
            dst = out/"modpack"/row[3]
            dst.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(src, bytes):
                require(row[3] in edits(effect) or
                        (row[3] == XENON and effect == "xenon" and sha256(src).hexdigest() == XENON_SHA),
                        "unexpected generated payload")
                dst.write_bytes(src)
            else:
                regular(src)
                if sys.platform == "darwin":
                    subprocess.run(["/bin/cp", "-c", src.resolve(), dst], check=True)
                else:
                    shutil.copyfile(src, dst)
            dst.chmod(0o400)
        (out/"modpack/index.tsv").write_bytes(index)
        (out/"fold-modpack").write_bytes(sha256(index).hexdigest().encode("ascii"))
        return verify(out)
    except BaseException:
        shutil.rmtree(out)
        raise


def layer_inputs(layer, pack, changes):
    """Keep the original-content axis orthogonal to experimental rules."""
    if layer is None:
        require(pack is None, "--mod-pack requires an explicit --layer")
        return None
    require(layer in LAYERS, "unknown layer")
    require(bool(changes) == (layer in ("experimental", "remake")),
            "Vanilla/Enhanced need original rules, Experimental/Remake need a change")
    require((pack is not None) == (layer in ("enhanced", "remake")),
            "only Enhanced and Remake take a --mod-pack")
    return verify(pack) if pack is not None else None


def check_renderer(log, opened, effect=None, *, scene_hour=None, high_shadows=False, size=None):
    root = "update/common/shaders/win32_30/"
    require({root+"gpuptfx_update.fxc", root+"gta_rmptfx_gpurender.fxc",
             root+"deferred_lighting.fxc"} <= set(opened), "FF lighting or rain FXC was not opened")
    require("[FF512] episode=0 shaders=1 " in log and "[FF512] pre-alpha R32F " in log
            and "[FF512] CE post " in log, "FusionFix did not reach the post pass")
    if size is not None:
        expected = f"{size[0]}x{size[1]}"
        for marker in ("[FF512] pre-alpha R32F ", "[FF512] CE post "):
            found = {line.partition(marker)[2].partition(" ")[0] for line in log.splitlines() if marker in line}
            require(found == {expected}, f"expected {marker}{expected}")
    def post_rows(text):
        return [dict(pair.split("=", 1) for pair in line.split("[FF512] ", 1)[1].split() if "=" in pair)
                for line in text.splitlines() if "[FF512] post=" in line]

    samples = post_rows(log)
    require(samples and all(row.get("failed") == "0" for row in samples), "FF post pass failed or not measured")
    # c217.zw are linked in FF. c218.xy alone cannot distinguish
    # sharp from CHSS when the game shadow quality is below Very High.
    # A final frame after city_end can already use the restored world clock.
    # Keep errors from the whole process but measure the active scene only.
    _, city, tail = log.partition("IvTrial: city_start ")
    if city:
        active, ended, _ = tail.partition("IvTrial: city_end ")
        samples = post_rows(active)
        require(ended and samples, "missing FF samples during city scene")
    if effect == "pc-exposure" or any("exposure" in row for row in samples):
        divisor = 16 if effect == "pc-exposure" else 9
        require(root+"rage_postfx.fxc" in opened and
                all(abs(float(row.get("exposure", "nan"))-1/divisor) < 1e-6 for row in samples),
                "FF exposure constant does not match the selected variant")
    if effect in RAIN_EFFECTS:
        require(city and VISUAL in opened, "missing FF rain scene or data")
        rain = [dict(p.split("=", 1) for p in line.split() if "=" in p)
                for line in active.splitlines() if "IvTrial: rain " in line]
        rows = {"rain-bright":32, "rain-impact":32, "rain-8192":64, "rain-16384":128}[effect]
        require(len(rain) >= 2 and all(r.get("grid_w") == "128" and r.get("grid_h") == str(rows)
                                      and r.get("mission") == "0" for r in rain),
                "FF rain grid differs from the selected visual settings")
        if effect == "rain-impact":
            require(EMITTER in opened and
                    all(abs(float(r.get("life_x","nan"))-.03) < 1e-6 and
                        abs(float(r.get("life_y","nan"))-.10) < 1e-6 for r in rain),
                    "the live CE rain impact settings differ from the selected emitter")
    last = samples[-1]
    for row in samples if city else [last]:
        if scene_hour is not None or "clock" in row:
            require(row.get("clock") == str(int(scene_hour is not None)), "wrong FF weather clock")
            if scene_hour is not None:
                require(row.get("scene_h") == str(scene_hour) and row.get("scene_m") == "49"
                        and 0 <= int(row.get("base_h", -1)) < 24 and 0 <= int(row.get("base_m", -1)) < 60,
                        "wrong FF scene time")
        if high_shadows:
            require(row.get("shadows") == "4", "CE did not enable Very High shadows")
    gamma = [dict(pair.split("=", 1) for pair in line.split("[FF512] ", 1)[1].split() if "=" in pair)
             for line in log.splitlines() if "[FF512] xenon=" in line]
    require(bool(gamma) == (effect == "xenon"), "unexpected or missing FF Xenon pass")
    if gamma:
        require(all(row.get("failed") == "0" and row.get("xenon") == row.get("submitted") and
                    "[FF512] CE post "+row.get("size", "?")+" " in log for row in gamma)
                and int(gamma[-1]["xenon"]) >= int(last["post"]) > 1, "incomplete FF Xenon pass")
    tone = int(effect != "notone")
    sharp = effect in ("sharp", "chss")
    require(int(last["post"]) > 1 and int(last["depth"]) > 1 and
            math.isfinite(float(last["clip"])) and float(last["clip"]) > 0 and
            math.isfinite(float(last["ratio"])) and float(last["ratio"]) > 1 and
            float(last["tone"]) == tone and float(last["softness"]) == (1.5 if sharp else 3) and
            all(float(last[k]) == 1 for k in ("unclamp", "filter", "tree")),
            "no verified FF lighting constants on the device")
    if sharp or not tone or any(k in last for k in ("no_shift", "bias", "chss")):
        require(float(last.get("no_shift", "nan")) == tone and
                float(last.get("bias", "nan")) == (5 if sharp else 8) and
                float(last.get("chss", "nan")) == int(effect == "chss"),
                "FF tone or shadow constants do not match the selected variant")
    if effect or "volume" in samples[-1]:
        require(effect is None or effect in VARIANTS, "unknown FF setting")
        # A late sample must show actual pass executions, including a depth
        # input. The first AO call can legitimately defer during loading.
        cfg = [line.split("[FF512] ", 1)[1] for line in log.splitlines() if "[FF512] episode=" in line]
        require(len(cfg) == 1, "missing or duplicate FF setup")
        values = dict(pair.split("=", 1) for pair in cfg[0].split() if "=" in pair)
        expected = {"AA": {"smaa": 2, "fxaa": 1}.get(effect, 0), "AO": int(effect == "ao"),
                    "fog": int(profile_effect(effect) == "fog"), "shafts": int(effect == "sun")}
        if "dirt" in values or effect in INI_EFFECTS:
            expected["dirt"] = int(effect != "pc-cars")
        # This is the setup line. The post shader also reports a time-dependent
        # 'night' constant which does not identify the shadow mode.
        if effect == "night-lamps" or any(k in values for k in ("night", "headlights", "vehicles")):
            lamps = effect == "night-lamps"
            expected.update(night=1 if lamps else 3, headlights=int(not lamps), vehicles=1)
        require(all(values.get(k) == str(v) for k, v in expected.items()), "FF setup differs from pack")
        require(int(last["post"]) > 1 and int(last["depth"]) > 1 and
                float(last.get("volume", "nan")) == expected["fog"], "wrong FF fog switch on device")
        for field, switch in (("aa", "AA"), ("ao", "AO"), ("rays", "shafts")):
            count = int(last.get(field, "-1"))
            require(count > 1 if expected[switch] else count == 0, "wrong FF pass count: "+field)
        if effect == "sun":
            require(int(last.get("sky", "0")) > 1, "no FF sky capture")
        if profile_effect(effect) == "fog":
            density = float(last.get("density", "nan"))
            require(math.isfinite(density) and density > 0, "no FF fog density")
        if effect in INI_EFFECTS:
            require(all(float(row["clip"]) == .05 and float(row["ratio"]) == 30000 and
                        float(row["volume"]) == expected["fog"] for row in samples),
                    "unexpected FF fog or clip plane in comparison")


def watch_name(name):
    require(len(name) <= 23 and re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.[a-zA-Z0-9]{3}", name),
            "expected one CE model or texture file name")
    return name


def selection(log, name):
    """Keep ambiguous selections observable. The stream state says nothing about visibility."""
    watch_name(name)
    lines = [line.partition("[FoldSelection] ")[2] for line in log.splitlines() if "[FoldSelection] " in line]
    require(lines and lines[0] == "watch="+name, "missing or wrong CE member watch")
    prefix = "name="+name+" state="
    require(all(line.startswith(prefix) for line in lines[1:]), "mixed CE member watches")
    samples = [line[len(prefix):] for line in lines[1:]]
    reports = [s for s in samples if s.split(" ", 1)[0] in ("retained", "unconfirmed", "changed")]
    stable = re.compile(r"retained id=(\d+) slot=(\d+) bytes=(\d+) img=([^/\\]+\.img) stream=([0-3])", re.I)
    pair = [stable.fullmatch(s) for s in reports]
    result = dict(name=name, samples=samples, retained=False)
    if (len(pair) == 2 and all(pair) and not any(s.startswith("unknown") for s in samples)
            and pair[0].groups()[:4] == pair[1].groups()[:4]):
        index, slot, size, image, _ = pair[0].groups()
        selected = f"accepted id={index} slot={slot} bytes={size} img={image} stream="
        if any(s.startswith(selected) for s in samples[:samples.index(reports[0])]):
            result.update(retained=True, image=image, size=int(size), stream=[int(m[5]) for m in pair])
    return result


def receipt(log, pack, *, scene_hour=None, high_shadows=False, size=None):
    require(not (scene_hour is not None or high_shadows) or (pack and pack["tier"] == "shaders"),
            "FF controls require a shader pack")
    lines = [line.partition("[FoldPack] ")[2] for line in log.splitlines() if "[FoldPack] " in line]
    if not pack:
        require(not lines and "[FF512]" not in log, "unexpected mod access in a stock-content take")
        return []
    require(any(line.endswith("index="+pack["index"]) for line in lines), "no matching pack index")
    registered = [line[9:] for line in lines if line.startswith("register ")]
    opened = [line[5:] for line in lines if line.startswith("open ")]
    require(registered == pack["images"], f"wrong IMG registration order: {registered}")
    missing = set(registered) - set(opened)
    require(not missing, f"IMG files not opened: {sorted(missing)}")
    if pack["tier"] == "shaders":
        check_renderer(log, opened, pack.get("effect"), scene_hour=scene_hour, high_shadows=high_shadows, size=size)
    else:
        require("[FF512]" not in log and not any(p.lower().endswith(".fxc") for p in opened),
                "unexpected FF renderer in data-only take")
    return opened


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--ff2", type=Path, help="directory with the original FF2 fold-modpack marker")
    parser.add_argument("--vf-update", type=Path, help="local VF update directory (SDK6)")
    parser.add_argument("--supplement", type=Path, help="unmodified VF 2.5 interior tables under update/")
    parser.add_argument("--tier", choices=("data", "shaders"), default="data")
    parser.add_argument("--provider", choices=("both", "ff", "vf", "iv27"), default="both")
    parser.add_argument("--effect", choices=tuple(VARIANTS), help="isolate one FF effect in a new private pack")
    parser.add_argument("--xenon-ps", type=Path, help="local standalone FF 5.1.2 Xenon pixel shader, only for --effect xenon")
    parser.add_argument("--verify", action="store_true", help="rehash an existing pack without writing")
    a = parser.parse_args()
    try:
        if a.verify and (a.effect or a.xenon_ps):
            parser.error("--verify reports the actual effect from the index")
        result = verify(a.out) if a.verify else build(a.out, a.ff2, a.vf_update, a.tier,
                                                      a.provider, a.supplement, a.effect, a.xenon_ps)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError, configparser.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
