//! Optional data-only probes for the pinned Delirium reader. CE has a
//! second choice when a fight is already running. A mod can preserve every
//! counter slot but change the response chosen on either side of a turn.
use super::{Check, Data, HashMap, HashSet, ResultDef, actiontable::Action, find, melee};
use delirium_data::controls::{self, Controls, RageInput};
use melee::{Ask, Fighter, Opponent, Special, Target};

fn group(data: &Data, name: &[u8]) -> i32 {
    find(&data.groups, |g| g.name.eq_ignore_ascii_case(name))
}

fn strikes(data: &Data) -> HashMap<u32, &ResultDef> {
    let player = group(data, b"unarmed_player");
    data.table
        .results
        .iter()
        .filter(|r| r.anim_group == player && r.strike_bones.iter().any(|b| b.0))
        .map(|r| (r.name, r))
        .collect()
}

// Changing damage and compensating with the inverse object multiplier can
// preserve the hit on a pane while changing the hit on a person.
fn impact_changes(left: &HashMap<u32, &ResultDef>, right: &HashMap<u32, &ResultDef>) -> (usize, usize) {
    let mut damage = 0;
    let mut multiplier = 0;
    for (id, a) in left {
        if let Some(b) = right.get(id) {
            damage += usize::from(a.on_hit_damage != b.on_hit_damage);
            multiplier += usize::from(a.object_damage_mult != b.object_damage_mult);
        }
    }
    (damage, multiplier)
}

// The library recursively tests a rule's extra condition. Static reports
// never follow this chain. Don't enter the solver on a cyclic overlay.
fn check_chains(data: &Data) -> Check<()> {
    let next: HashMap<_, _> = data.table.actions.iter().map(|a| (a.name, a.additional_action_test)).collect();
    let mut done = HashSet::new();
    let mut path = HashSet::new();
    for &start in next.keys() {
        let mut id = start;
        while id != 0 && !done.contains(&id) {
            if !path.insert(id) {
                return Err("cyclic additional action test".into());
            }
            id = *next.get(&id).ok_or("missing additional action test")?;
        }
        done.extend(path.drain());
    }
    Ok(())
}

#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
struct Choice {
    rule: Option<u32>,
    result: Option<u32>,
    block: bool,
    physical: bool,
}

impl From<melee::Reaction<'_>> for Choice {
    fn from(r: melee::Reaction<'_>) -> Self {
        Self {
            rule: r.action.map(|a| a.name),
            result: r.result.map(|a| a.name),
            block: r.result.is_some_and(|row| row.is_a_block),
            physical: r.ragdoll,
        }
    }
}

fn chosen(data: &Data, a: Option<&Action>) -> Choice {
    let rule = a.map(|r| r.name);
    let result = a.map(|r| r.move_).filter(|&id| id != 0);
    let block = result.is_some_and(|id| data.table.results.iter().any(|r| r.name == id && r.is_a_block));
    Choice { rule, result, block, ..Choice::default() }
}

fn person<'a>(data: &Data, player: bool, role: &[u8], health: f32, loaded: &'a dyn Fn(i32) -> bool) -> Ask<'a> {
    Ask {
        fighter: Fighter { player, health, attack: 1., defend: 0.6, martial: 50., weapon: None },
        groups: [
            group(data, b"core_moves"),
            group(data, b"hits_pool"),
            group(data, role),
            group(data, b"counters_player"),
            group(data, b"firearm_core"),
            group(data, b"ground_player"),
            -1,
        ],
        loaded,
        receiving_hit: false,
        blocking: false,
        just_struck: false,
        target: None,
        lock_on: false,
        impulses: false,
        controls: None,
        setting: 0,
        kind: None,
        idle: None,
        pos: [0.; 3],
        heading: 0.,
        opponent_res: 0,
        special: Special::default(),
    }
}

// Ask the upstream rule evaluator about the *attacker* at a fixed time.
// A registered animation alone does not imply a reachable continuation.
fn continuation(data: &Data, id: u32, struck: bool) -> Option<&ResultDef> {
    let ask = Ask { just_struck: struck, ..person(data, true, b"unarmed_player", 200., &|_| true) };
    row(data, follow(data, id, &ask, 0.30))
}

fn follow(data: &Data, id: u32, ask: &Ask, time: f32) -> Choice {
    let Some(source) = data.table.results.iter().find(|r| r.name == id) else { return Choice::default() };
    let actions = source
        .branches
        .iter()
        .filter(|(on, _, [begin, end])| *on && (*begin..*end).contains(&time))
        .filter_map(|&(_, name, _)| melee::hud_action(&data.table, name))
        .filter(|a| melee::action_test(a, &data.table, ask))
        .collect();
    chosen(data, melee::pick(actions, || 41))
}

// Compare the native continuation candidates using the upstream mapper,
// input history and action selector. A changed input can reroute a punch
// even when all three branch names and the total reply count are stable.
pub(super) fn unarmed_dodges(data: &Data) -> HashSet<u32> {
    let incoming: HashSet<_> = data
        .table
        .results
        .iter()
        .filter(|r| data.clip(r).0.to_ascii_lowercase().starts_with(b"unarmed_"))
        .map(|r| r.name)
        .collect();
    let dodges: HashSet<_> = data.table.results.iter().filter(|r| data.dodge(r)).map(|r| r.name).collect();
    data.table
        .actions
        .iter()
        .filter(|a| incoming.contains(&a.opponent_res) && dodges.contains(&a.move_))
        .map(|a| a.move_)
        .collect()
}

fn press(button: u32, age: u32) -> Controls {
    let mut pad = Controls::default();
    let mut raw = RageInput::default();
    for device in &mut raw.pads {
        device.sticks = [128; 4];
    }
    pad.set_up_for_pad(0, 0, true, 0);
    let samples = [(967, 0), (1000, button), (1000 + age, 0)];
    let count = if age == 0 { 2 } else { 3 };
    for &(time, down) in &samples[..count] {
        raw.pads[0].buttons = down;
        pad.update(pad.stick_values(), &mut raw, time, false);
    }
    pad
}

fn reply(data: &Data, id: u32, pad: &Controls, hp: f32, point: [f32; 3], time: f32, lock_on: bool) -> (Choice, Choice) {
    let target = Ask { pos: point, ..person(data, false, b"unarmed_ped", hp, &|_| true) };
    let opponent = Opponent { task: None, lies: delirium_data::kv!(1 int), crouched: false, ask: &target };
    let aim = Target {
        entity_type: delirium_data::kv!(0 int),
        point: &|_, _| Some(point),
        opponent: Some(&opponent),
        special: Special { point, forward: [0., -1., 0.], ..Default::default() },
    };
    let actor = Ask {
        target: Some(aim),
        lock_on,
        blocking: data.table.results.iter().any(|r| r.name == id && r.is_a_block),
        impulses: true,
        controls: Some(pad),
        ..person(data, true, b"unarmed_player", 200., &|_| true)
    };
    let first = follow(data, id, &actor, time);
    let Some(source) = row(data, first).filter(|r| r.force_immediate_reaction) else {
        return (first, Choice::default());
    };
    // Turn the two facing roles around. The point now describes the
    // player relative to the recipient. No clip has advanced yet.
    let other = [point[0], point[1], -point[2]];
    (first, response(data, source.name, b"unarmed_ped", hp, other, Request::Forced))
}

#[derive(Default)]
struct Counters {
    player: Delta,
    recipient: Delta,
    changed_damage: usize,
}

impl Counters {
    fn record(&mut self, base: &Data, update: &Data, (a, left): (Choice, Choice), (b, right): (Choice, Choice)) {
        self.player.compare(base, update, a, b);
        self.recipient.compare(base, update, left, right);
        if let (Some(x), Some(y)) = (row(base, left), row(update, right)) {
            self.changed_damage += usize::from(x.self_damage != y.self_damage);
        }
    }
}

fn replies(base: &Data, update: &Data) -> Check<(Counters, Counters, Counters)> {
    // Face-button bindings for the pinned default controller layout.
    // The logical actions are named by plugin-sdk's InputType enum.
    let mut buttons = vec![0];
    for input in [59, 60, 62, 63] {
        let mask = controls::bindings(true, 0)
            .into_iter()
            .find_map(|b| match b.source {
                controls::Source::Button(mask) if controls::index(b.control) == input => Some(mask),
                _ => None,
            })
            .ok_or("missing melee binding")?;
        if mask == 0 || buttons.contains(&mask) {
            return Err("ambiguous melee binding".into());
        }
        buttons.push(mask);
    }
    let ids = unarmed_dodges(base);
    if ids.is_empty() {
        return Err("no unarmed dodge results in base".into());
    }
    let mut d = Counters::default();
    let mut guarded = Counters::default();
    let mut windup = Counters::default();
    for button in buttons {
        // A 33 ms sample before the press plus 34/35 ms of history
        // straddles the optional early guard's 67 ms lookback.
        for age in [0, 34, 35] {
            let pad = press(button, age);
            for name in [b"Jab_Res" as &[u8], b"cross_R_Res"] {
                let id = delirium_data::map::hash_bytes(name, 0);
                for lock in [false, true] {
                    for time in [0., 0.12, 0.145, 0.19, 0.30] {
                        for (y, z) in [(0.39, 0.), (1.27, 0.), (2.1, 0.), (1.27, 0.31)] {
                            let query = |data| reply(data, id, &pad, 200., [0., y, z], time, lock);
                            windup.record(base, update, query(base), query(update));
                        }
                    }
                }
            }
        }
        for age in [0, 167, 168] {
            let pad = press(button, age);
            for &id in &ids {
                for hp in [169., 170.] {
                    for point in [[0., 1.1, 0.], [0., 1.4, 0.], [0., 1.1, 0.16]] {
                        let query = |data| reply(data, id, &pad, hp, point, 0.65, true);
                        d.record(base, update, query(base), query(update));
                    }
                }
            }
            // These are hit reactions shared by many attackers. Keep the
            // choice to punch separate from an automatic paired takedown.
            for name in [b"DAM_Block_Left_Res" as &[u8], b"DAM_Block_Right_Res"] {
                let id = delirium_data::map::hash_bytes(name, 0);
                for lock in [false, true] {
                    for time in [0.20, 0.31, 0.40] {
                        for (y, z) in [(0.69, 0.), (0.95, 0.), (1.3, 0.), (1.41, 0.), (0.95, 0.35)] {
                            let query = |data| reply(data, id, &pad, 200., [0., y, z], time, lock);
                            guarded.record(base, update, query(base), query(update));
                        }
                    }
                }
            }
        }
    }
    Ok((d, guarded, windup))
}

// The pre-contact decision is different from reacting to an existing hit.
// Reuse the same selector, including fallback on a missing target.
fn before_hit(data: &Data, role: &[u8], id: u32, distance: f32, time: f32, draw: u32) -> Choice {
    let player = person(data, true, b"unarmed_player", 200., &|_| true);
    let task = (id != 0).then_some((id, Some((time, 0.))));
    let opponent = Opponent { task, lies: delirium_data::kv!(1 int), crouched: false, ask: &player };
    let point = [0., distance, 0.];
    let target = Target {
        entity_type: delirium_data::kv!(0 int),
        point: &|_, _| Some(point),
        opponent: Some(&opponent),
        special: Special { point, forward: [0., -1., 0.], ..Default::default() },
    };
    let ask = Ask {
        target: Some(target),
        kind: Some(delirium_data::map::hash_bytes(b"Melee", 0)),
        idle: Some(true),
        lock_on: true,
        ..person(data, false, role, 190., &|_| true)
    };
    chosen(data, melee::choose(&data.table, &ask, || draw))
}

fn openings(base: &Data, update: &Data, ids: impl Iterator<Item = u32>) -> [Delta; 2] {
    let mut delta = [Delta::default(), Delta::default()];
    for id in ids.chain([0]) {
        for (i, role) in [b"unarmed_ped" as &[u8], b"unarmed_gang"].into_iter().enumerate() {
            for (distance, time) in [(0.95, 0.12), (1.27, 0.12), (1.34, 0.12), (1.65, 0.12), (1.27, 0.40)] {
                // First two CRT draws from seed 1 in the paired CE calls.
                for draw in [41, 18467] {
                    let pick = |data: &Data| before_hit(data, role, id, distance, time, draw);
                    delta[i].compare(base, update, pick(base), pick(update));
                }
            }
        }
    }
    delta
}

enum Request {
    Contact { blocking: bool, pool: bool },
    Forced,
}

fn response(data: &Data, id: u32, role: &[u8], health: f32, point: [f32; 3], request: Request) -> Choice {
    let (task, blocking, pool) = match request {
        Request::Contact { blocking, pool } => (None, blocking, pool),
        Request::Forced => (Some((id, None)), false, true),
    };
    let hit_group = group(data, b"hits_pool");
    let loaded = |i| pool || i != hit_group;
    let player = person(data, true, b"unarmed_player", 200., &loaded);
    let opponent = Opponent { task, lies: delirium_data::kv!(1 int), crouched: false, ask: &player };
    let target = Target {
        entity_type: delirium_data::kv!(0 int),
        point: &|_, _| Some(point),
        opponent: Some(&opponent),
        special: Special { point, forward: [0., -1., 0.], ..Default::default() },
    };
    let query = Ask { target: Some(target), blocking, opponent_res: id, ..person(data, false, role, health, &loaded) };
    if matches!(request, Request::Forced) {
        // Delirium's Pick::Forced. The ordinary hit dispatcher requires
        // an idle response and can return a different reaction entirely.
        let kind = Some(delirium_data::map::hash_bytes(b"HitReaction", 0));
        return chosen(data, melee::choose(&data.table, &Ask { kind, ..query }, || 41));
    }
    // Same post-hit health, combat active, no retreat, admission allowed
    // and a fixed first draw in both files. No runtime damage calculation.
    melee::hit_reaction(&data.table, &query, true, [true, false], || 41).into()
}

#[derive(Default, Debug)]
struct Delta {
    probes: usize,
    present: usize,
    added: usize,
    rules: usize,
    results: usize,
    guards: usize,
    physical: usize,
    clips: usize,
    missing: usize,
}

impl Delta {
    fn compare(&mut self, base: &Data, update: &Data, a: Choice, b: Choice) {
        let changed = row(base, a).map(|r| base.clip(r)) != row(update, b).map(|r| update.clip(r));
        self.record(a, b, changed);
    }

    fn record(&mut self, a: Choice, b: Choice, clip_changed: bool) {
        self.probes += 1;
        self.present += usize::from(b.result.is_some());
        self.added += usize::from(a.result.is_none() && b.result.is_some());
        self.rules += usize::from(a.rule != b.rule);
        self.results += usize::from(a.result != b.result);
        self.guards += usize::from(a.block != b.block);
        self.physical += usize::from(a.physical != b.physical);
        self.clips += usize::from(clip_changed);
        self.missing += usize::from(a.result.is_some() && b.result.is_none());
    }
}

fn row(data: &Data, choice: Choice) -> Option<&ResultDef> {
    let id = choice.result?;
    data.table.results.iter().find(|r| r.name == id)
}

pub(super) fn compare(base: &Data, update: &Data) -> Check<()> {
    check_chains(base)?;
    check_chains(update)?;
    let left = strikes(base);
    let right = strikes(update);
    if left.is_empty() {
        return Err("no unarmed player strikes in base".into());
    }
    let (Counters { player: counter, recipient, changed_damage }, guarded, windup) = replies(base, update)?;
    let [ped, gang] = openings(base, update, left.keys().filter(|id| right.contains_key(id)).copied());
    let mut diff = Delta::default();
    let mut blocked = 0;
    let mut switches = 0;
    let mut without = 0;
    let mut after = [0; 2];
    let mut changed = [0; 2];
    let (damage, multiplier) = impact_changes(&left, &right);
    for &id in right.keys() {
        let shared = left.contains_key(&id);
        for (index, struck) in [false, true].into_iter().enumerate() {
            let next = continuation(update, id, struck);
            after[index] += usize::from(next.is_some());
            if shared {
                let prev = continuation(base, id, struck);
                let different = prev != next || prev.map(|r| base.clip(r)) != next.map(|r| update.clip(r));
                changed[index] += usize::from(different);
            }
        }
        for role in [b"unarmed_ped" as &[u8], b"unarmed_gang"] {
            for blocking in [false, true] {
                let read = |data: &Data, x, hp, pool| {
                    response(data, id, role, hp, [x, 0.95, 0.], Request::Contact { blocking, pool })
                };
                let mut sample = |x, hp, pool| {
                    let b = read(update, x, hp, pool);
                    if shared {
                        diff.compare(base, update, read(base, x, hp, pool), b);
                    }
                    b
                };
                blocked += usize::from(sample(0., 200., true).block && blocking);
                without += usize::from(sample(0., 200., false).result.is_none());
                sample(0., 124., true);
                for sign in [-1., 1.] {
                    let near = sample(sign * 0.94, 200., true);
                    let far = sample(sign * 0.96, 200., true);
                    switches += usize::from(near.result != far.result);
                }
            }
        }
    }
    println!(
        "response_strikes={} removed_strikes={} added_strikes={} changed_hit_damage={} changed_object_multiplier={} \
         opening_probes={} changed_ped_openings={} changed_ped_guards={} \
         changed_gang_openings={} changed_gang_guards={} front_blocks={} side_switches={} \
         no_result_without_hits_pool={} matched_probes={} changed_choices={} changed_moves={} \
         changed_block_flags={} changed_physical={} changed_clips={} lost_moves={} \
         after_miss={} after_contact={} changed_after_miss={} changed_after_contact={} \
         reply_probes={} replies={} changed_reply_choices={} changed_reply_moves={} changed_reply_clips={} \
         lost_replies={} gained_replies={} paired_responses={} changed_paired_choices={} \
         changed_paired_moves={} changed_paired_clips={} changed_paired_damage={} lost_pairs={} gained_pairs={} \
         post_block_probes={} post_block_moves={} changed_post_block_choices={} gained_post_block_moves={} \
         lost_post_block_moves={} changed_post_block_clips={} post_block_pairs={} \
         windup_probes={} windup_moves={} changed_windup_guards={} windup_pairs={}",
        right.len(),
        left.keys().filter(|id| !right.contains_key(*id)).count(),
        right.keys().filter(|id| !left.contains_key(*id)).count(),
        damage,
        multiplier,
        ped.probes + gang.probes,
        ped.rules,
        ped.guards,
        gang.rules,
        gang.guards,
        blocked,
        switches,
        without,
        diff.probes,
        diff.rules,
        diff.results,
        diff.guards,
        diff.physical,
        diff.clips,
        diff.missing,
        after[0],
        after[1],
        changed[0],
        changed[1],
        counter.probes,
        counter.present,
        counter.rules,
        counter.results,
        counter.clips,
        counter.missing,
        counter.added,
        recipient.present,
        recipient.rules,
        recipient.results,
        recipient.clips,
        changed_damage,
        recipient.missing,
        recipient.added,
        guarded.player.probes,
        guarded.player.present,
        guarded.player.rules,
        guarded.player.added,
        guarded.player.missing,
        guarded.player.clips,
        guarded.recipient.present,
        windup.player.probes,
        windup.player.present,
        windup.player.guards,
        windup.recipient.present,
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::actiontable::ActionTable;

    #[test]
    fn a_follow_up_can_select_a_block_before_any_contact() {
        let mut data = crate::tests::example();
        assert!(!chosen(&data, Some(&data.table.actions[0])).block);
        data.table.results[0].is_a_block = true;
        assert!(chosen(&data, Some(&data.table.actions[0])).block);
        assert!(!chosen(&data, Some(&data.table.actions[1])).block);
        assert_eq!(chosen(&data, None), Choice::default());
    }

    #[test]
    fn compare_pane_and_person_inputs_even_when_their_product_matches() {
        let mut a = crate::tests::example();
        a.groups[0].name = b"unarmed_player".to_vec();
        let r = &mut a.table.results[0];
        r.strike_bones[1].0 = true;
        r.on_hit_damage = 4.;
        r.object_damage_mult = 0.5;
        let mut b = a.clone();
        b.table.results.reverse();
        b.table.results[0].object_damage_mult = 1.;
        assert_eq!(impact_changes(&strikes(&a), &strikes(&b)), (0, 0));
        b.table.results[1].object_damage_mult = 0.25;
        assert_eq!(impact_changes(&strikes(&a), &strikes(&b)), (0, 1));
        b.table.results[1].on_hit_damage = 8.;
        assert_eq!(impact_changes(&strikes(&a), &strikes(&b)), (1, 1));
        b.table.results[1].strike_bones[1].0 = false;
        assert_eq!(impact_changes(&strikes(&a), &strikes(&b)), (0, 0));
    }

    #[test]
    fn a_matching_counter_can_hide_a_changed_or_missing_recipient() {
        let base = crate::tests::example();
        let pair = (
            Choice { result: Some(7), ..Default::default() },
            Choice { result: Some(8), ..Default::default() },
        );
        let mut other = base.clone();
        other.table.results[1].self_damage = 5.;
        let mut d = Counters::default();
        d.record(&base, &other, pair, pair);
        assert_eq!((d.recipient.results, d.recipient.clips, d.changed_damage), (0, 0, 1));
        d.record(&base, &other, pair, (pair.0, Choice::default()));
        assert_eq!((d.player.present, d.player.results, d.player.clips), (2, 0, 0));
        assert_eq!((d.recipient.present, d.recipient.missing, d.changed_damage), (1, 1, 1));
    }

    #[test]
    fn missing_response_can_keep_a_physical_request() {
        let a = Choice { rule: Some(5), result: Some(9), block: true, physical: true };
        let b = Choice { rule: None, result: None, block: false, physical: true };
        let mut d = Delta::default();
        d.record(a, b, true);
        d.record(a, Choice { physical: false, ..a }, false);
        assert_eq!((d.probes, d.results, d.guards, d.physical, d.clips, d.missing), (2, 1, 1, 1, 1, 1));
    }

    #[test]
    fn swapped_counter_and_changed_clip_do_not_require_new_branches() {
        let a = Choice { rule: Some(1), result: Some(2), ..Default::default() };
        let b = Choice { rule: Some(3), result: Some(4), ..Default::default() };
        let mut d = Delta::default();
        for (old, new) in [(a, b), (b, a), (a, a)] {
            d.record(old, new, true);
        }
        assert_eq!((d.probes, d.present, d.rules, d.results, d.clips), (3, 3, 2, 2, 3));
        assert_eq!((d.missing, d.added), (0, 0));
        d.record(Choice::default(), a, true);
        d.record(a, Choice::default(), true);
        assert_eq!((d.present, d.missing, d.added), (4, 1, 1));
    }

    #[test]
    fn skip_recursive_conditions_before_entering_upstream() {
        let item = |name, next| Action { name, additional_action_test: next, ..Default::default() };
        let table = ActionTable { actions: vec![item(1, 3), item(2, 3), item(3, 0)], results: vec![], completed: true };
        let mut data = Data { table, groups: vec![] };
        check_chains(&data).unwrap();
        data.table.actions[2].additional_action_test = 1;
        assert!(check_chains(&data).is_err());
    }
}
