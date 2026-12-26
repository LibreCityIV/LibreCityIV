// Offline comparison only. Link the user's external delirium-data checkout
// in a temporary workspace. No game code, assets or gameplay rules here.
use delirium_data::{
    actiontable::{self, ActionTable, ResultDef},
    anim,
    animblend::Player,
    kv, melee,
    meleeanims::{self, MeleeGroup},
    resource,
};
use std::collections::{HashMap, HashSet};
use std::{env, fs, path::Path, sync::atomic::Ordering};

mod reference_hits;

type Check<T> = Result<T, String>;
#[derive(Clone)]
struct Data {
    groups: Vec<MeleeGroup>,
    table: ActionTable,
}

fn bytes(path: &Path) -> Check<Vec<u8>> {
    fs::read(path).map_err(|e| e.to_string())
}

fn find<T>(items: &[T], predicate: impl Fn(&T) -> bool) -> i32 {
    items.iter().position(predicate).map_or(-1, |i| i as i32)
}

fn load(registry: &Path, actions: &Path) -> Check<Data> {
    let groups = meleeanims::read(&bytes(registry)?).ok_or("invalid melee groups")?;
    let table = actiontable::read(
        &bytes(actions)?,
        |name| find(&groups, |g| g.name.eq_ignore_ascii_case(name)),
        |i, name| groups.get(i as usize).map_or(-1, |g| find(&g.anims, |a| a.name.eq_ignore_ascii_case(name))),
    );
    let data = Data { groups, table };
    data.validate()?;
    Ok(data)
}

fn valid_names<'a>(names: impl Iterator<Item = &'a [u8]>) -> bool {
    let mut seen = HashSet::new();
    names.into_iter().all(|n| !n.is_empty() && seen.insert(n.to_ascii_lowercase()))
}

impl Data {
    fn counter(&self, r: &ResultDef) -> bool {
        self.groups[r.anim_group as usize].name.eq_ignore_ascii_case(b"counters_player")
    }

    fn clip(&self, r: &ResultDef) -> (&[u8], &[u8], &meleeanims::Anim) {
        let g = &self.groups[r.anim_group as usize];
        (&g.name, &g.dictionary, &g.anims[r.anim as usize])
    }

    fn dodge(&self, r: &ResultDef) -> bool {
        self.counter(r) && self.clip(r).2.name.to_ascii_lowercase().starts_with(b"dodge")
    }

    fn validate(&self) -> Check<()> {
        let t = &self.table;
        if !t.completed || t.actions.is_empty() || t.results.is_empty() {
            return Err("incomplete action table".into());
        }
        if !valid_names(self.groups.iter().map(|g| g.name.as_slice()))
            || self.groups.iter().any(|g| !valid_names(g.anims.iter().map(|a| a.name.as_slice())))
        {
            return Err("empty or duplicate registration name".into());
        }
        let actions: HashSet<_> = t.actions.iter().map(|a| a.name).collect();
        let results: HashSet<_> = t.results.iter().map(|r| r.name).collect();
        if actions.len() != t.actions.len()
            || results.len() != t.results.len()
            || actions.contains(&0)
            || results.contains(&0)
        {
            return Err("ambiguous action or result identity".into());
        }
        for a in &t.actions {
            for id in [a.opponents_action_to_test, a.additional_action_test] {
                if id != 0 && !actions.contains(&id) {
                    return Err("unresolved test action".into());
                }
            }
            for id in [a.move_, a.opponent_res] {
                if id != 0 && !results.contains(&id) {
                    return Err("unresolved result".into());
                }
            }
        }
        for r in &t.results {
            if !r.self_damage.is_finite() {
                return Err("non-finite self damage".into());
            }
            if !r.on_hit_damage.is_finite() || !r.object_damage_mult.is_finite() {
                return Err("non-finite impact input".into());
            }
            if self.groups.get(r.anim_group as usize).and_then(|g| g.anims.get(r.anim as usize)).is_none() {
                return Err("unresolved clip registration".into());
            }
            for (active, id, [lo, hi]) in r.branches {
                if !active {
                    continue;
                }
                if !actions.contains(&id) {
                    return Err("unresolved follow-up action".into());
                }
                if !lo.is_finite() || !hi.is_finite() || lo >= hi {
                    return Err("unsupported follow-up interval".into());
                }
            }
        }
        Ok(())
    }

    fn describe(&self) {
        let t = &self.table;
        let counters = t.results.iter().filter(|r| self.counter(r));
        let unique: HashSet<_> = counters.clone().map(|r| r.anim).collect();
        let branches = |r: &ResultDef| r.branches.iter().filter(|b| b.0).count();
        println!(
            "actions={} results={} branches={} counter_results={} counter_clips={} counter_branches={} \
            dodge_results={} dodge_stops={} dodge_inputs={}",
            t.actions.len(),
            t.results.len(),
            t.results.iter().map(branches).sum::<usize>(),
            counters.clone().count(),
            unique.len(),
            counters.map(branches).sum::<usize>(),
            t.results.iter().filter(|r| self.dodge(r)).count(),
            t.results.iter().filter(|r| self.dodge(r) && stops_other(r)).count(),
            t.actions.iter().filter(|a| t.results.iter().any(|r| r.name == a.move_ && self.dodge(r))).count()
        );
    }
}

fn stops_other(r: &ResultDef) -> bool {
    melee::special_result(r.special_result).stop_opponent_homing
}

#[derive(Debug, Default, PartialEq)]
struct Delta {
    removed: usize,
    changed_target: usize,
    changed_window: usize,
    changed_rule: usize,
    counter_slots_affected: usize,
    changed_dodge_inputs: usize,
    lost_dodge_stop: usize,
    dodge_clips_changed: usize,
    changed_counter_homing: usize,
    changed_reply_test: usize,
    changed_reply_result: usize,
}

// Either half of a counter can steer even if all the action links match.
// Only compare fields read on the tested approach path. In particular,
// height_range gates the correction but desired_height did not move Z.
fn same_homing(a: &ResultDef, b: &ResultDef) -> bool {
    a.homing == b.homing
        && a.homing_target_type == b.homing_target_type
        && a.height_range == b.height_range
        && a.distance_range == b.distance_range
        && a.angle_range == b.angle_range
        && a.desired_distance == b.desired_distance
        && a.desired_angle == b.desired_angle
        && a.stop_time == b.stop_time
        && a.stop_on_crit_frame == b.stop_on_crit_frame
}

// A directed comparison. Running it in both directions distinguishes new
// and lost slots. Slot order may matter, so do not sort by clip or time.
fn diff(old: &Data, new: &Data) -> Delta {
    compare_paths(old, new, stops_other)
}

fn compare_paths(old: &Data, new: &Data, stop: impl Fn(&ResultDef) -> bool) -> Delta {
    let mut delta = Delta::default();
    let results: HashMap<_, _> = new.table.results.iter().map(|r| (r.name, r)).collect();
    let original: HashMap<_, _> = old.table.results.iter().map(|r| (r.name, r)).collect();
    let before: HashMap<_, _> = old.table.actions.iter().map(|a| (a.name, a)).collect();
    let after: HashMap<_, _> = new.table.actions.iter().map(|a| (a.name, a)).collect();
    let changed = |key| match (original.get(&key), results.get(&key)) {
        (Some(a), Some(b)) => a != b || old.clip(a) != new.clip(b),
        (None, None) => false,
        _ => true,
    };
    for a in &old.table.actions {
        if original.get(&a.move_).is_some_and(|r| old.dodge(r))
            && (after.get(&a.name) != Some(&a) || changed(a.opponent_res))
        {
            delta.changed_dodge_inputs += 1;
        }
    }
    for r in &old.table.results {
        let dodge = old.dodge(r);
        let next = results.get(&r.name);
        if old.counter(r) && next.is_some_and(|row| !same_homing(r, row)) {
            delta.changed_counter_homing += 1;
        }
        if dodge {
            if stop(r) && !next.is_some_and(|row| stop(row)) {
                delta.lost_dodge_stop += 1;
            }
            if !next.is_some_and(|row| old.clip(r) == new.clip(row)) {
                delta.dodge_clips_changed += 1;
            }
        }
        for (i, &(active, target, time)) in r.branches.iter().enumerate() {
            if !active {
                continue;
            }
            match next.map(|row| row.branches[i]) {
                None | Some((false, _, _)) => delta.removed += 1,
                Some((true, key, _)) if key != target => delta.changed_target += 1,
                Some((true, _, window)) => {
                    // Same slot and action. Its tests or output may still have changed.
                    // Follow one hop only. Never run candidate rules or recurse into mods.
                    if dodge {
                        let a = before[&target];
                        let b = after[&target];
                        let tests = [
                            (a.opponents_action_to_test, b.opponents_action_to_test),
                            (a.additional_action_test, b.additional_action_test),
                        ];
                        delta.changed_reply_test +=
                            usize::from(tests.iter().any(|(x, y)| before.get(x) != after.get(y)));
                        delta.changed_reply_result += usize::from(a.move_ != b.move_ || changed(a.move_));
                    }
                    let rule = before.get(&target) != after.get(&target);
                    if time == window && !rule {
                        continue;
                    }
                    delta.changed_window += usize::from(time != window);
                    delta.changed_rule += usize::from(rule);
                }
            }
            delta.counter_slots_affected += usize::from(old.counter(r));
        }
    }
    delta
}

fn compare(old: &Data, new: &Data) {
    let d = diff(old, new);
    let inverse = diff(new, old);
    println!(
        "groups_changed={} actions_changed={} results_changed={} removed_slots={} added_slots={} \
        retargeted_slots={} retimed_slots={} slots_with_changed_action={} old_counter_slots_affected={} \
        changed_dodge_inputs={} lost_dodge_stop={} dodge_clips_changed={} changed_reply_test={} changed_reply_result={} \
        changed_counter_homing={}",
        old.groups != new.groups,
        old.table.actions != new.table.actions,
        old.table.results != new.table.results,
        d.removed,
        inverse.removed,
        d.changed_target,
        d.changed_window,
        d.changed_rule,
        d.counter_slots_affected,
        d.changed_dodge_inputs,
        d.lost_dodge_stop,
        d.dodge_clips_changed,
        d.changed_reply_test,
        d.changed_reply_result,
        d.changed_counter_homing
    );
}

fn read_masks(clip: &anim::Animation, start: f32, end: f32, observed: &mut Vec<u32>) -> Check<()> {
    // Query a copy of the event cursor only. Keep the actual
    // player, physics step and start/end phases untouched.
    let mut phases = anim::EventPhases::default();
    let span = end - start;
    let slices = (span * clip.frames as f32).ceil().max(1.0) as usize;
    let mut from = start;
    for i in 1..=slices {
        let to = if i == slices { end } else { start + span * (i as f32 / slices as f32) };
        let step = clip.advance(from, to, false, false, false, &mut phases);
        if step.phase.is_some() || step.section {
            return Err("unsupported phase redirection".into());
        }
        if step.events != 0 {
            observed.push(step.events);
        }
        from = to;
    }
    Ok(())
}

fn stops(path: &Path) -> Check<()> {
    let source = resource::parse(&bytes(path)?)?;
    let clips = anim::read_dictionary_kinds(&source, &[])?;
    let names = ["wstop_l", "wstop_r", "rstop_l", "rstop_r", "sstop_l", "sstop_r"];
    let mut selected = Vec::new();
    for name in names {
        let mut matches = clips.iter().filter(|c| c.name.eq_ignore_ascii_case(name));
        let clip = matches.next().ok_or("missing stop")?;
        if matches.next().is_some()
            || !clip.duration.is_finite()
            || clip.duration <= 0.0
            || clip.frames == 0
            || clip.events.len() != clip.frames
        {
            return Err("ambiguous stop or unsupported event track".into());
        }
        selected.push(clip);
    }
    let initial: u32 = selected.iter().map(|c| c.events[0].count_ones()).sum();
    println!("dictionary={} initial_bits={initial}", clips.len());
    for hz in [24, 30, 40, 60, 90, 120, 0] {
        let mut sample = Sample::default();
        for clip in &selected {
            sample.run(clip, 1.0, |i| {
                let rate = if hz == 0 { [60, 60, 12, 30, 60, 20][i % 6] } else { hz };
                1.0 / rate as f32
            })?;
        }
        println!(
            "hz={hz} source={} player={} inclusive={} held={} different={} after_interval_read={}",
            sample.reference, sample.advanced, sample.inclusive, sample.held, sample.different, sample.remaining
        );
    }
    let mut stress = Sample::default();
    for rate in [0.65, 1.0, 1.35, 1.8] {
        for seed in 42u32..138 {
            for clip in &selected {
                let mut k = seed;
                stress.run(clip, rate, |i| {
                    k = k.wrapping_mul(1664525).wrapping_add(1013904223);
                    if i % 13 == 0 {
                        0.0
                    } else if i % 19 == 0 {
                        0.122
                    } else {
                        1.0 / ((k >> 16) % 121 + 24) as f32
                    }
                })?;
            }
        }
    }
    println!(
        "stress={} bit_count_changed={} different={} after_interval_read={}",
        stress.runs, stress.count_changed, stress.different, stress.remaining
    );
    Ok(())
}

#[derive(Default)]
struct Sample {
    runs: usize,
    reference: u32,
    advanced: u32,
    inclusive: u32,
    held: u32,
    count_changed: usize,
    different: usize,
    remaining: usize,
}

impl Sample {
    fn run(&mut self, clip: &anim::Animation, speed: f32, mut dt: impl FnMut(usize) -> f32) -> Check<()> {
        let mut player = Player::new(clip.duration);
        player.active = true;
        player.playing = true;
        player.rate = speed;
        let mut masks = Vec::new();
        let mut observed = Vec::new();
        for frame in 0..4096 {
            if player.finished {
                break;
            }
            let start = player.phase;
            player.update_clip(dt(frame), Some(clip));
            if !(start..=1.0).contains(&player.phase) {
                return Err("unexpected phase change".into());
            }
            if player.events != 0 {
                masks.push(player.events);
            }
            self.inclusive += clip.events_between(start, player.phase).count_ones();
            let index = (player.phase * (clip.frames - 1) as f32).floor() as usize;
            self.held += clip.events[index].count_ones();
            read_masks(clip, start, player.phase, &mut observed)?;
        }
        if !player.finished {
            return Err("stop exceeds playback limit".into());
        }
        let expected = clip.events.iter().skip(1).copied().filter(|&v| v != 0);
        let source = expected.clone().map(u32::count_ones).sum::<u32>();
        let delivered = masks.iter().map(|n| n.count_ones()).sum::<u32>();
        self.runs += 1;
        self.reference += source;
        self.advanced += delivered;
        self.count_changed += usize::from(source != delivered);
        self.different += usize::from(!masks.into_iter().eq(expected.clone()));
        self.remaining += usize::from(!observed.into_iter().eq(expected));
        Ok(())
    }
}

fn run() -> Check<()> {
    let mut paths = env::args_os().skip(1).map(std::path::PathBuf::from).peekable();
    let responses = paths.next_if(|p| p == Path::new("--responses")).is_some();
    let mut next = || paths.next().ok_or("missing input");
    delirium_data::LE.store(true, Ordering::Relaxed);
    if !kv::unlock(&bytes(&next()?)?) {
        return Err("unsupported PC game".into());
    }
    let base = load(&next()?, &next()?)?;
    print!("base ");
    base.describe();
    if responses {
        print!("base ");
        reference_hits::compare(&base, &base)?;
    }
    let mut index = 0;
    while let Some(path) = paths.next() {
        if path == Path::new("--") {
            break;
        }
        index += 1;
        let other = load(&path, &paths.next().ok_or("missing candidate table")?)?;
        print!("update={index} ");
        other.describe();
        compare(&base, &other);
        if responses {
            print!("update={index} ");
            reference_hits::compare(&base, &other)?;
        }
    }
    for (i, path) in paths.enumerate() {
        print!("wad={} ", i + 1);
        stops(&path)?;
    }
    Ok(())
}

fn main() -> std::process::ExitCode {
    if let Err(msg) = run() {
        eprintln!("Cannot compare this data: {msg}");
        return std::process::ExitCode::FAILURE;
    }
    std::process::ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::*;
    use actiontable::Action;

    pub(super) fn example() -> Data {
        let group = MeleeGroup {
            name: b"counters_player".to_vec(),
            dictionary: b"example".to_vec(),
            solo: meleeanims::Load::Unset,
            net: meleeanims::Load::Unset,
            weapon_based: false,
            anims: vec![meleeanims::Anim { name: b"duck".to_vec(), entry: [0; 3] }],
            movement: false,
            trans: false,
        };
        let mut r = ResultDef { name: 7, ..Default::default() };
        r.branches[1] = (true, 2, [0.1, 0.3]);
        let table = ActionTable {
            actions: vec![Action { name: 2, move_: 7, ..Default::default() }, Action { name: 3, ..Default::default() }],
            results: vec![r, ResultDef { name: 8, ..Default::default() }],
            completed: true,
        };
        Data { groups: vec![group], table }
    }

    #[test]
    fn reject_nonfinite_damage_before_comparing_counters() {
        let mut data = example();
        data.validate().unwrap();
        for value in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            data.table.results[1].self_damage = value;
            assert_eq!(data.validate().unwrap_err(), "non-finite self damage");
            data.table.results[1].self_damage = 0.;
            data.table.results[1].on_hit_damage = value;
            assert_eq!(data.validate().unwrap_err(), "non-finite impact input");
            data.table.results[1].on_hit_damage = 0.;
            data.table.results[1].object_damage_mult = value;
            assert_eq!(data.validate().unwrap_err(), "non-finite impact input");
            data.table.results[1].object_damage_mult = 0.;
        }
    }

    #[test]
    fn probe_each_unarmed_dodge_once_even_with_multiple_incoming_moves() {
        let mut data = example();
        data.groups[0].anims[0].name = b"Dodge_Test".to_vec();
        data.groups.push(data.groups[0].clone());
        data.groups[1].name = b"Unarmed_Test".to_vec();
        data.table.results[1].anim_group = 1;
        for action in &mut data.table.actions {
            action.move_ = 7;
            action.opponent_res = 8;
        }
        assert_eq!(reference_hits::unarmed_dodges(&data), HashSet::from([7]));
        data.groups[1].name = b"Armed_Test".to_vec();
        assert!(reference_hits::unarmed_dodges(&data).is_empty());
    }

    #[test]
    fn check_the_dodge_even_if_its_branches_match() {
        let mut a = example();
        a.groups[0].anims[0].name = b"Dodge_Left".to_vec();
        // The upstream decoder needs PC tuning values. Use a made-up tag in this
        // game-free test. The private overlay check exercises the actual decoder.
        let stop = |row: &ResultDef| row.special_result == 37;
        a.table.results[0].special_result = 37;
        a.table.actions[0].move_ = 8;
        a.table.actions[0].opponents_action_to_test = 3;
        a.table.actions.push(Action { name: 4, move_: 7, ..Default::default() });
        a.validate().unwrap();
        assert_eq!(compare_paths(&a, &a, stop), Delta::default());
        let mut b = a.clone();
        b.table.results[0].special_result = 0;
        assert_eq!(compare_paths(&a, &b, stop), Delta { lost_dodge_stop: 1, ..Delta::default() });
        assert_eq!(compare_paths(&b, &a, stop).lost_dodge_stop, 0);
        a.table.results[0].special_result = 0;
        let mut b = a.clone();
        b.table.actions[2].height_range[1] = 0.1;
        b.table.actions[1].priority += 1;
        b.table.results[1].blend_in += 0.1;
        let d = diff(&a, &b);
        assert_eq!((d.changed_dodge_inputs, d.changed_reply_test, d.changed_reply_result), (1, 1, 1));
        assert_eq!(d.counter_slots_affected, 0);
        let mut b = a.clone();
        b.groups[0].dictionary = b"other".to_vec();
        assert_eq!(diff(&a, &b).dodge_clips_changed, 2);
        assert_eq!(diff(&a, &b).changed_reply_result, 1);
    }

    #[test]
    fn a_recipient_without_branches_can_still_turn() {
        let a = example();
        let mut b = a.clone();
        b.table.results[1].desired_height = [0.2, 2.];
        assert_eq!(diff(&a, &b).changed_counter_homing, 0);
        b.table.results[1].desired_angle[1] = 3.;
        let d = diff(&a, &b);
        assert_eq!((d.counter_slots_affected, d.changed_counter_homing), (0, 1));
        b.table.results[1].stop_time = 0.1;
        b.table.results[0].distance_range[1] = 1.1;
        assert_eq!(diff(&a, &b).changed_counter_homing, 2);
    }

    #[test]
    fn compare_slots_by_result_even_when_clips_are_shared() {
        let a = example();
        a.validate().unwrap();
        let mut b = a.clone();
        b.table.results.reverse();
        assert_eq!(diff(&a, &b), Delta::default());
        b.table.results[1].branches[1].2[1] = 0.4;
        assert_eq!(diff(&a, &b).changed_window, 1);
        b.table.results[1].branches[1].1 = 3;
        assert_eq!(diff(&a, &b).changed_target, 1);
        b.table.results[1].branches[1].0 = false;
        assert_eq!(diff(&a, &b).removed, 1);
        assert_eq!(diff(&b, &a).removed, 0);
        assert_eq!(diff(&a, &b).counter_slots_affected, 1);
    }

    #[test]
    fn compare_direct_rule_and_reject_unresolved_edges() {
        let a = example();
        let mut b = a.clone();
        b.table.actions[0].priority += 1;
        assert_eq!(diff(&a, &b).changed_rule, 1);
        b.table.actions[0].move_ = 100;
        assert!(b.validate().is_err());
        let mut c = a.clone();
        c.table.results[0].branches[1].1 = 100;
        assert!(c.validate().is_err());
        c.table.results[0].branches[1] = (true, 2, [0.4, 0.1]);
        assert!(c.validate().is_err());
        let mut d = a.clone();
        d.table.results[1].name = 7;
        assert!(d.validate().is_err());
        d.table.results[1].name = 8;
        d.table.results[1].anim = -1;
        assert!(d.validate().is_err());
    }
}
