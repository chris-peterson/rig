import { describe, expect, mock, test } from 'claude-code/testing'

import { stepOf } from '../hooks/switch'
import * as Model from '../hooks/switch/model'
import { PANE, SESSION, SESSION_ID, STATE, commandOf, textOf, worldOf } from './fixtures/switch-world'

const press = (key: string) => ({ plugin: 'rig', key })

describe('switch', () => {
  test('SWITCH-01: the start registers /rig', async ($, on) => {
    const world = worldOf(on)

    await $.session.start(SESSION)

    expect(world.commands).toEqual(['rig'])
  })

  test('SWITCH-01, LAUNCH-18: hearing the start twice registers and toasts once', async ($, on) => {
    const world = worldOf(on)

    mock.env(on, { RIG_SWITCHED: '', RIG_LAUNCHED: 'base' })
    await $.session.start(SESSION)
    await $.session.start(SESSION)

    expect(world.commands).toEqual(['rig'])
    expect(world.toasts).toEqual(['launched base'])
  })

  test('SWITCH-02: a switch’s relaunch says so in a toast', async ($, on) => {
    const world = worldOf(on)

    mock.env(on, { RIG_SWITCHED: 'base + ops' })
    await $.session.start(SESSION)

    expect(world.toasts).toEqual(['switched to base + ops'])
  })

  test('SWITCH-02, PIN-07: a relaunch loading a live checkout warns about it', async ($, on) => {
    const world = worldOf(on)

    mock.env(on, { RIG_SWITCHED: 'base + ops', RIG_LIVE: 'rig' })
    await $.session.start(SESSION)

    expect(world.toasts).toEqual(['switched to base + ops',
      '❗ rig: loading the checkout you\'re in or above, so the session runs on the files it edits'])
  })

  test('LAUNCH-18: a launch says what it loaded in a toast', async ($, on) => {
    const world = worldOf(on)

    mock.env(on, { RIG_SWITCHED: '', RIG_LAUNCHED: 'base + web' })
    await $.session.start(SESSION)

    expect(world.toasts).toEqual(['launched base + web'])
  })

  test('LAUNCH-18, PIN-07: a launch loading a live checkout warns about it', async ($, on) => {
    const world = worldOf(on)

    mock.env(on, { RIG_SWITCHED: '', RIG_LAUNCHED: 'base', RIG_LIVE: 'rig' })
    await $.session.start(SESSION)

    expect(world.toasts).toEqual(['launched base',
      '❗ rig: loading the checkout you\'re in or above, so the session runs on the files it edits'])
  })

  test('LAUNCH-18: a session rig didn\'t launch shows no toast', async ($, on) => {
    const world = worldOf(on)

    mock.env(on, { RIG_SWITCHED: '', RIG_LAUNCHED: '' })
    await $.session.start(SESSION)

    expect(world.toasts).toEqual([])
  })

  test('SWITCH-01: /rig <rig> records the switch with the session id and exits Claude Code', async ($, on) => {
    const world = worldOf(on)
    const clock = mock.clock(on)

    await $.session.start(SESSION)
    const { text } = await $.command.run(commandOf('ops'))
    await clock.advance(10)

    expect(world.runs).toEqual([['switch', 'ops', '--session', SESSION_ID]])
    expect(text).toContain('base + ops')
    expect(world.exits).toBe(1)
    expect(world.opened).toEqual([])
  })

  test('SWITCH-04: a refused switch shows why and keeps the session', async ($, on) => {
    const world = worldOf(on)
    const clock = mock.clock(on)

    world.answer = () => ({ exitCode: 1, stdout: '', stderr: 'rig: no rig named nope. Rigs: base, ops, web, full\n', isStdoutTruncated: false, isStderrTruncated: false })

    await $.session.start(SESSION)
    const { text } = await $.command.run(commandOf('nope'))
    await clock.advance(10)

    expect(text).toContain('no rig named nope')
    expect(world.exits).toBe(0)
  })

  test('SWITCH-03: outside a session rig launched, /rig refuses and names the resume command', async ($, on) => {
    const world = worldOf(on, { ...STATE, launched: false })

    await $.session.start(SESSION)
    const { text } = await $.command.run(commandOf())

    expect(text).toContain(`rig use web --resume ${SESSION_ID}`)
    expect(world.opened).toEqual([])
  })

  test('SWITCH-05: /rig opens the picker on the session, and a toast names the pin holding this folder', async ($, on) => {
    const world = worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())

    expect(world.runs).toEqual([['switch', '--state']])
    expect(world.opened).toEqual(['rig-switch'])
    expect(world.toasts).toEqual(['📌 rig: you\'re in or above its checkout; the checkout loads  ✕'])

    const drawn = textOf(await $.ui.render(PANE))

    expect(drawn).toContain('rig switch')
    expect(drawn).toContain('base + web: 3 plugins')
    expect(drawn).toContain('📌 rig')
    expect(drawn).not.toContain('rig@cp')
    expect(drawn).toContain('★web')
    expect(drawn).toContain('Go 🚀')
  })

  test('SWITCH-05: a pane too narrow for the rig names across staggers them over rows', async ($, on) => {
    const world = worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())

    const wide = textOf(await $.ui.render(PANE))
    const narrow = textOf(await $.ui.render({ ...PANE, props: { ...PANE.props, bodyColumns: 24 } }))

    expect(wide).toContain('   plugin  base  ops  ★web  full')
    expect(narrow).toContain('          base  ★web')
    expect(narrow).toContain('   plugin    ops   full')
    expect(world.openArgs[0]?.columns).toBe(32)
  })

  test('SWITCH-05: what the switch brings in shows green and what it takes out red', async ($, on) => {
    worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())

    expect(textOf(await $.ui.render(PANE))).not.toContain('+ splunk')

    await $.ui.press(press('rig:ops'))
    await $.ui.press(press('rig:web'))

    const drawn = await $.ui.render(PANE)

    expect(textOf(drawn)).toContain('+ splunk')
    expect(textOf(drawn)).toContain('- 📌 rig, beacon')
    expect(JSON.stringify(drawn)).toContain('#ff5555')
  })

  test('SWITCH-05: hjkl move the cursor as the arrows move the picker’s, and g switches', async ($, on) => {
    worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())

    const drawn = textOf(await $.ui.render(PANE))

    expect(drawn).toContain('←↓↑→Go 🚀Cancel')
    expect(drawn).toContain('arrows hjkl tab move')
    expect(drawn).toContain('g goes')

    const rows = Model.graphOf(STATE).rows.map(row => `plugin:${row}`)
    const first = rows[0] ?? ''
    const last = rows.at(-1) ?? ''

    expect(stepOf(STATE, null, null, 'down')).toBe(first)
    expect(stepOf(STATE, 'rig:web', 'rig:web', 'down')).toBe(first)
    expect(stepOf(STATE, 'rig:web', 'rig:web', 'up')).toBeNull()
    expect(stepOf(STATE, first, 'rig:web', 'down')).toBe(rows[1] ?? '')
    expect(stepOf(STATE, first, 'rig:web', 'up')).toBe('rig:web')
    expect(stepOf(STATE, first, null, 'up')).toBe('rig:ops')
    expect(stepOf(STATE, last, null, 'down')).toBe('switch')
    expect(stepOf(STATE, 'cancel', null, 'up')).toBe(last)
    expect(stepOf(STATE, 'switch', null, 'down')).toBeNull()
    expect(stepOf(STATE, 'rig:ops', null, 'right')).toBe('rig:web')
    expect(stepOf(STATE, 'rig:web', null, 'left')).toBe('rig:ops')
    expect(stepOf(STATE, 'rig:ops', null, 'left')).toBeNull()
    expect(stepOf(STATE, 'rig:full', null, 'right')).toBeNull()
    expect(stepOf(STATE, first, 'rig:web', 'right')).toBe('rig:web')
  })

  test('LAUNCH-09: choosing full takes the other rigs away, and a rig takes full away', async ($, on) => {
    worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())
    await $.ui.render(PANE)

    await $.ui.press(press('rig:full'))
    expect(textOf(await $.ui.render(PANE))).toContain('all 5 plugins')

    await $.ui.press(press('rig:ops'))
    expect(textOf(await $.ui.render(PANE))).toContain('base + ops: 2 plugins')
  })

  test('LAUNCH-11: toggling a plugin takes it out of the launch, or picks it in', async ($, on) => {
    worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())
    await $.ui.render(PANE)

    await $.ui.press(press('plugin:beacon@getty'))
    expect(textOf(await $.ui.render(PANE))).toContain('base + web - beacon@getty: 2 plugins')

    await $.ui.press(press('plugin:tack@cp'))
    expect(textOf(await $.ui.render(PANE))).toContain('base + web + tack@cp - beacon@getty: 3 plugins')
  })

  test('PIN-13: a pinned row opens its pin, whose checkout can be skipped', async ($, on) => {
    worldOf(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())
    await $.ui.render(PANE)

    await $.ui.press(press('plugin:rig@cp'))

    const dialog = textOf(await $.ui.render(PANE))

    expect(dialog).toContain('~/src/rig')
    expect(dialog).toContain('pinned 3 days ago')
    expect(dialog).toContain('the checkout loads')
    expect(dialog).toContain('Skip checkout')

    await $.ui.press(press('pin-load'))
    await $.ui.render(PANE)
    await $.ui.press(press('plugin:rig@cp'))

    expect(textOf(await $.ui.render(PANE))).toContain('the installed copy loads')
  })

  test('SWITCH-05: l records the picks with rig and exits Claude Code', async ($, on) => {
    const world = worldOf(on)
    const clock = mock.clock(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())
    await $.ui.render(PANE)
    await $.ui.press(press('rig:ops'))
    await $.ui.press(press('rig:web'))
    await $.ui.press(press('switch'))
    await clock.advance(10)

    const recorded = world.runs.find(args => args.includes('--picks'))

    expect(recorded?.slice(0, 4)).toEqual(['switch', '--session', SESSION_ID, '--picks'])
    expect(JSON.parse(recorded?.[4] ?? '{}')).toEqual({
      rigs: ['ops'],
      added: [],
      removed: [],
      pins: { '/src/rig': true },
    })
    expect(world.closed).toEqual(['rig-switch'])
    expect(world.logs).toEqual(['rig: relaunching this conversation with base + ops.'])
    expect(world.exits).toBe(1)
  })

  test('SWITCH-05: l with nothing changed closes the pane and keeps the session, since rig records no switch', async ($, on) => {
    const world = worldOf(on)
    const clock = mock.clock(on)
    const answer = world.answer

    world.answer = args =>
      args.includes('--picks')
        ? { exitCode: 0, stdout: 'rig: this session already uses base + web.\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false }
        : answer(args)

    await $.session.start(SESSION)
    await $.command.run(commandOf())
    await $.ui.render(PANE)
    await $.ui.press(press('switch'))
    await clock.advance(10)

    expect(world.closed).toEqual(['rig-switch'])
    expect(world.logs).toEqual(['rig: this session already uses base + web.'])
    expect(world.exits).toBe(0)
  })

  test('SWITCH-05: cancel closes the pane, says so, and records nothing', async ($, on) => {
    const world = worldOf(on)
    const clock = mock.clock(on)

    await $.session.start(SESSION)
    await $.command.run(commandOf())
    await $.ui.render(PANE)
    await $.ui.press(press('cancel'))
    await clock.advance(10)

    expect(world.closed).toEqual(['rig-switch'])
    expect(world.logs).toEqual(['rig switch cancelled'])
    expect(world.runs.some(args => args.includes('--picks'))).toBe(false)
    expect(world.exits).toBe(0)
  })
})
