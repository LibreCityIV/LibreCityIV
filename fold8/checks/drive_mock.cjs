// Synthetic CLEO host. Only the local, rendered test template is passed on stdin.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync(0, 'utf8');
const scenario = process.argv[2];
const events = [], calls = [];
let now = 1700000000000;
if (scenario === 'expired') now += 600000;
let player = {x: 892.438, y: -499.805, z: 19.429};
let car, destination, hidden = false, speed = 0, boardAt = Infinity;
const seated = () => now >= boardAt && scenario !== 'door';
const atLight = () => (scenario === 'red' && now < 1700000050000) ||
    (scenario === 'cycling' && now % 25000 < 15000);

function wait(ms) {
    now += ms;
    if (!destination || atLight() || scenario === 'blocked' || scenario === 'cycling') return;
    const delta = destination.map((v, i) => v - car['xyz'[i]]);
    const length = Math.hypot(...delta);
    speed = 14;
    if (length > 0) delta.forEach((v, i) => car['xyz'[i]] += v * Math.min(1, .014 * ms / length));
}

function native(name, ...args) {
    calls.push(name);
    switch (name) {
    case 'GET_CURRENT_EPISODE': case 'GET_PLAYER_ID': return 0;
    case 'GET_PLAYER_CHAR': return 23;
    case 'GET_HASH_KEY': assert.equal(args[0], 'SULTAN'); return 0x39da2754;
    case 'GET_MISSION_FLAG': return scenario === 'mission';
    case 'IS_PLAYER_PLAYING': case 'IS_PLAYER_CONTROL_ON': case 'DOES_CHAR_EXIST':
    case 'HAS_MODEL_LOADED': return true;
    case 'IS_VEHICLE_ON_ALL_WHEELS': return scenario !== 'wheels';
    case 'IS_SCREEN_FADED_IN': return !hidden;
    case 'IS_SCREEN_FADED_OUT': return hidden;
    case 'DO_SCREEN_FADE_IN_UNHACKED': hidden = false; return;
    case 'DO_SCREEN_FADE_OUT_UNHACKED': hidden = true; return;
    case 'IS_CHAR_ON_FOOT': return !seated();
    case 'IS_CHAR_SITTING_IN_CAR': case 'IS_CHAR_IN_CAR': return seated();
    case 'IS_INTERIOR_SCENE': return player.x < 900;
    case 'GET_CHAR_COORDINATES': return {...player};
    case 'SET_CHAR_COORDINATES_NO_OFFSET':
        assert.ok(!car && hidden && !seated());
        player = {x: args[1], y: args[2], z: args[3]};
        return;
    case 'GET_NTH_CLOSEST_CAR_NODE_WITH_HEADING':
        return {pResX: args[0], pResY: args[1], pResZ: args[2]};
    case 'IS_AREA_OCCUPIED': return scenario === 'occupied' && args[3] - args[0] > 2;
    case 'CREATE_CAR':
        assert.ok(hidden && !car);
        assert.equal(args[0], 0x39da2754);
        car = {x: args[1], y: args[2], z: args[3]};
        return 87;
    case 'DOES_VEHICLE_EXIST': return !!car;
    case 'GET_DRIVER_OF_CAR': return seated() ? 23 : 0;
    case 'TASK_ENTER_CAR_AS_DRIVER':
        assert.ok(car && !hidden);
        assert.deepEqual(args, [23, 87, 14500]);
        boardAt = now + 3600;
        return;
    case 'SET_CAR_HEADING': case 'SET_CAR_ON_GROUND_PROPERLY':
        assert.ok(car && hidden && !seated()); return;
    case 'GET_CAR_COORDINATES': return {...car};
    case 'GET_CAR_HEALTH': return 1000;
    case 'GET_CAR_SPEED': return speed;
    case 'IS_CAR_STOPPED_AT_TRAFFIC_LIGHTS': return atLight();
    case 'FORCE_TIME_OF_DAY': assert.deepEqual(args, [14, 49]); return;
    case 'FORCE_WEATHER_NOW': assert.deepEqual(args, [0]); return;
    case 'SET_RANDOM_SEED': assert.deepEqual(args, [128752]); return;
    case 'TASK_CAR_DRIVE_TO_COORD_NOT_AGAINST_TRAFFIC':
        assert.ok(seated() && now - boardAt >= 900);
        assert.deepEqual(args.slice(0, 2), [23, 87]);
        assert.deepEqual(args.slice(5), [14, 0, 0x39da2754, 1, 4, 0]);
        destination = args.slice(2, 5);
        return;
    case 'RELEASE_WEATHER':
        if (scenario === 'cleanup') throw new Error('test release failure');
        return;
    case 'IS_CHAR_DEAD': case 'IS_PLAYER_DEAD': case 'IS_PAUSE_MENU_ACTIVE':
    case 'IS_CHAR_IN_WATER': case 'IS_CAR_DEAD': case 'IS_CAR_ON_FIRE':
    case 'IS_CAR_UPSIDEDOWN': case 'IS_CAR_IN_AIR_PROPER': case 'IS_CAR_IN_WATER':
    case 'IS_CHAR_WAITING_FOR_WORLD_COLLISION': case 'IS_CAR_WAITING_FOR_WORLD_COLLISION':
    case 'IS_WANTED_LEVEL_GREATER': case 'GET_CAR_ROLL': case 'GET_CAR_PITCH':
    case 'GET_CAR_HEADING': return 0;
    case 'REQUEST_MODEL': case 'REQUEST_COLLISION_AT_POSN': case 'LOAD_SCENE':
    case 'SET_CHAR_HEADING': case 'SET_CAM_BEHIND_PED': case 'CLEAR_CHAR_TASKS':
    case 'RELEASE_TIME_OF_DAY': case 'MARK_CAR_AS_NO_LONGER_NEEDED':
    case 'MARK_MODEL_AS_NO_LONGER_NEEDED': return;
    default: throw new Error('unexpected native ' + name);
    }
}

vm.runInNewContext(source, {
    CLEO: {hostVersion: {major: 1, minor: 2, patch: 0, build: 59}},
    native, wait, Date: {now: () => now},
    log(line) {
        assert.ok(line.startsWith('IVTEST '));
        events.push(JSON.parse(line.slice(7)));
    },
}, {timeout: 2000});
assert.equal(hidden, false);
assert.equal(events.at(-1).phase, 'released');
for (const name of ['SET_CHAR_COORDINATES_NO_OFFSET', 'CREATE_CAR', 'TASK_ENTER_CAR_AS_DRIVER']) {
    assert.ok(calls.filter(n => n === name).length <= 1);
}
if (calls.includes('REQUEST_MODEL')) {
    for (const name of ['RELEASE_TIME_OF_DAY', 'RELEASE_WEATHER', 'MARK_MODEL_AS_NO_LONGER_NEEDED']) {
        assert.equal(calls.filter(n => n === name).length, 1);
    }
}
if (car) assert.ok(calls.includes('MARK_CAR_AS_NO_LONGER_NEEDED'));
if (seated()) assert.ok(calls.includes('CLEAR_CHAR_TASKS'));
process.stdout.write(JSON.stringify(events));
