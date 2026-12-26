//! Optional data-only probes for the pinned Delirium reader. CE has a
//! second choice when a fight is already running. A mod can preserve every
//! counter slot but change the response chosen on either side of a turn.
use super::{Check, Data, HashMap, HashSet, ResultDef, find, melee};
use melee::{Ask, Fighter, Opponent, Special, Target};

fn group(data: &Data, name: &[u8]) -> i32 {
    find(&data.groups, |g| g.name.eq_ignore_ascii_case(name))
}

fn strikes(data: &Data) -> HashSet<u32> {
    let player = group(data, b"unarmed_player");
    data.table
        .results
        .iter()
        .filter(|r| r.anim_group == player && r.strike_bones.iter().any(|b| b.0))
        .map(|r| r.name)
        .collect()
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

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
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
    let source = data.table.results.iter().find(|r| r.name == id)?;
    let ask = Ask { just_struck: struck, ..person(data, true, b"unarmed_player", 200., &|_| true) };
    let actions = source
        .branches
        .iter()
        .filter(|(on, _, [begin, end])| *on && (*begin..*end).contains(&0.30))
        .filter_map(|&(_, name, _)| melee::hud_action(&data.table, name))
        .filter(|a| melee::action_test(a, &data.table, &ask))
        .collect();
    let action = melee::pick(actions, || 41)?;
    data.table.results.iter().find(|r| r.name == action.move_)
}

fn choose(data: &Data, id: u32, blocking: bool, role: &[u8], x: f32, health: f32, pool: bool) -> Choice {
    let hit_group = group(data, b"hits_pool");
    let loaded = |i| pool || i != hit_group;
    let player = person(data, true, b"unarmed_player", 200., &loaded);
    let opponent = Opponent { task: None, lies: delirium_data::kv!(1 int), crouched: false, ask: &player };
    let point = [x, 0.95, 0.];
    let target = Target {
        entity_type: delirium_data::kv!(0 int),
        point: &|_, _| Some(point),
        opponent: Some(&opponent),
        special: Special { point, forward: [0., -1., 0.], ..Default::default() },
    };
    let query = Ask { target: Some(target), blocking, opponent_res: id, ..person(data, false, role, health, &loaded) };
    // Same post-hit health, combat active, no retreat, admission allowed
    // and a fixed first draw in both files. No runtime damage calculation.
    melee::hit_reaction(&data.table, &query, true, [true, false], || 41).into()
}

#[derive(Default, Debug)]
struct Delta {
    probes: usize,
    rules: usize,
    results: usize,
    guards: usize,
    physical: usize,
    clips: usize,
    missing: usize,
}

impl Delta {
    fn record(&mut self, a: Choice, b: Choice, clip_changed: bool) {
        self.probes += 1;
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
    let mut diff = Delta::default();
    let mut blocked = 0;
    let mut switches = 0;
    let mut without = 0;
    let mut after = [0; 2];
    let mut changed = [0; 2];
    for &id in &right {
        for (index, struck) in [false, true].into_iter().enumerate() {
            let next = continuation(update, id, struck);
            after[index] += usize::from(next.is_some());
            if left.contains(&id) {
                let prev = continuation(base, id, struck);
                let different = prev != next || prev.map(|r| base.clip(r)) != next.map(|r| update.clip(r));
                changed[index] += usize::from(different);
            }
        }
        for role in [b"unarmed_ped" as &[u8], b"unarmed_gang"] {
            for blocking in [false, true] {
                let read = |data: &Data, x, hp, pool| choose(data, id, blocking, role, x, hp, pool);
                let mut sample = |x, hp, pool| {
                    let b = read(update, x, hp, pool);
                    if left.contains(&id) {
                        let a = read(base, x, hp, pool);
                        let changed = row(base, a).map(|r| base.clip(r)) != row(update, b).map(|r| update.clip(r));
                        diff.record(a, b, changed);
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
        "response_strikes={} removed_strikes={} added_strikes={} front_blocks={} side_switches={} \
         no_result_without_hits_pool={} matched_probes={} changed_choices={} changed_moves={} \
         changed_block_flags={} changed_physical={} changed_clips={} lost_moves={} \
         after_miss={} after_contact={} changed_after_miss={} changed_after_contact={}",
        right.len(),
        left.difference(&right).count(),
        right.difference(&left).count(),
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
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::actiontable::{Action, ActionTable};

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
    fn skip_recursive_conditions_before_entering_upstream() {
        let item = |name, next| Action { name, additional_action_test: next, ..Default::default() };
        let table = ActionTable { actions: vec![item(1, 3), item(2, 3), item(3, 0)], results: vec![], completed: true };
        let mut data = Data { table, groups: vec![] };
        check_chains(&data).unwrap();
        data.table.actions[2].additional_action_test = 1;
        assert!(check_chains(&data).is_err());
    }
}
