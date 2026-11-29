import { describe, expect, test } from 'claude-code/testing'

import * as Model from '../hooks/switch/model'
import { STATE } from './fixtures/switch-world'

const start = Model.initialPicks(STATE)

describe('switch-model', () => {
  test('the picks start on the session: its rigs, and the checkout it loads', () => {
    expect(start).toEqual({ rigs: ['web'], added: [], removed: [], choices: { '/src/rig': true } })
  })

  test('COMPOSE-01: base, then each rig, without repeats; full is every installed plugin', () => {
    expect([...Model.planOf(STATE, start).sources]).toEqual([
      ['anchor@getty', 'base'],
      ['rig@cp', 'web'],
      ['beacon@getty', 'web'],
    ])
    expect(Model.summary(Model.planOf(STATE, { ...start, rigs: ['full'] }))).toBe('all 5 plugins')
    expect(Model.summary(Model.planOf(STATE, { ...start, rigs: ['full'], removed: ['tack@cp'] }))).toBe(
      'all but tack@cp: 4 plugins',
    )
  })

  test('LAUNCH-09: full goes alone', () => {
    const full = Model.toggleRig(STATE, start, 'full')

    expect(full.rigs).toEqual(['full'])
    expect(Model.toggleRig(STATE, full, 'ops').rigs).toEqual(['ops'])
  })

  test('base never goes', () => {
    expect(Model.toggleRig(STATE, start, 'base')).toBe(start)
  })

  test('LAUNCH-11: a rig with a plugin taken out is partly loaded, and toggling it brings it back whole', () => {
    const out = Model.togglePlugin(STATE, start, 'beacon@getty')

    expect(out?.removed).toEqual(['beacon@getty'])

    const web = STATE.rigs.find(rig => rig.name === 'web')

    expect(web && Model.rigState(web, Model.planOf(STATE, out ?? start))).toBe('partial')
    expect(Model.toggleRig(STATE, out ?? start, 'web').removed).toEqual([])
  })

  test('LAUNCH-11: a plugin no chosen rig holds is picked, marking its rig partly loaded', () => {
    const picked = Model.togglePlugin(STATE, start, 'splunk@getty') ?? start
    const ops = STATE.rigs.find(rig => rig.name === 'ops')

    expect(Model.label(picked.rigs, picked.added, picked.removed)).toBe('base + web + splunk@getty')
    expect(ops && Model.rigState(ops, Model.planOf(STATE, picked))).toBe('partial')
  })

  test('PIN-08: a pin its rigs include and that does not hold the folder is locked in', () => {
    const elsewhere = { ...STATE, here: [] }
    const offer = Model.offerFor(Model.planOf(elsewhere, start), 'rig@cp')

    expect(offer && Model.isLocked(offer)).toBe(true)
    expect(Model.togglePin(elsewhere, start, 'rig@cp')).toBeNull()
  })

  test('PIN-07, PIN-13: a pin holding the folder is skipped unless the session loaded it', () => {
    const offer = Model.offerFor(Model.planOf(STATE, start), 'rig@cp')
    expect(offer && [Model.isSelected(offer), Model.loads(offer, {})]).toEqual([false, false])

    const skipped = Model.togglePin(STATE, start, 'rig@cp') ?? start
    const plan = Model.planOf(STATE, skipped)

    expect(Model.pinStateOf(plan, 'rig@cp', skipped.choices)).toBe('the installed copy loads')
    expect(Model.recorded(STATE, skipped).pins).toEqual({ '/src/rig': false })
    expect(Model.hereNotes(STATE, skipped)).toEqual(['📌 rig: you\'re in or above its checkout; the installed copy loads  ✕'])
  })

  test('SWITCH-05, PIN-07: the toast names only the pins the session skips that would otherwise load', () => {
    const tack = { plugin: 'tack', path: '/src/tack', display: '~/src/tack', age: 'just now' }
    const above = { ...STATE, pins: [...STATE.pins, tack], here: ['/src/rig', '/src/tack'] }

    expect(Model.hereNotes(above, Model.initialPicks(above))).toEqual([
      '📌 rig: you\'re in or above its checkout; the checkout loads  ✕'])
  })

  test('PIN-15: a pin with no installed copy loads, and can be skipped', () => {
    const mod = { plugin: 'mod', path: '/src/mod', display: '~/src/mod', age: 'just now' }
    const world = { ...STATE, pins: [...STATE.pins, mod] }
    const plan = Model.planOf(world, start)
    const offer = Model.offerFor(plan, 'mod')

    expect(offer && [offer.alone, Model.isSelected(offer), Model.isLocked(offer)]).toEqual([true, true, false])
    expect(Model.pinStateOf(plan, 'mod', start.choices)).toBe('no installed copy, so the checkout loads')
    const skipped = Model.togglePin(world, start, 'mod') ?? start
    expect(Model.recorded(world, skipped).pins).toEqual({ '/src/rig': true, '/src/mod': false })
    expect(Model.offerFor(plan, 'rig@cp')?.alone).toBe(false)
  })

  test('LIST-03, PIN-12, SWITCH-05: the graph lists rigs’ plugins, then the rest installed, by name, a 📌 in front of pinned ones', () => {
    const graph = Model.graphOf(STATE)

    expect(graph.rows).toEqual(['anchor@getty', 'splunk@getty', 'rig@cp', 'beacon@getty', 'tack@cp'])
    expect(graph.labels[2]).toBe('📌 rig')
    expect(graph.labels[1]).toBe('   splunk')
    expect(graph.heads).toEqual(['base', 'ops', '★web', 'full'])
    expect(graph.width).toBe(Model.cells('   anchor'))
    expect(Model.acrossWidth(graph)).toBe(graph.width + 2 + 4 + 2 + 3 + 2 + 4 + 2 + 4)
    expect(Model.tiersOf(graph, 2)).toEqual({ tiers: 2, pitch: 3, width: graph.width + 14 })
    expect(Model.stagger(graph, 80)).toBeNull()
    expect(Model.stagger(graph, graph.width + 14)?.tiers).toBe(2)
    expect(Model.stagger(graph, graph.width + 13)).toEqual({ tiers: 3, pitch: 2, width: graph.width + 11 })
  })

  test('SWITCH-05: a row keeps its marketplace when another row shares its name', () => {
    const graph = Model.graphOf({ ...STATE, installed: [...STATE.installed, 'tack@getty'] })

    expect(graph.labels.slice(-2)).toEqual(['   tack@cp', '   tack@getty'])
  })

  test('SWITCH-05: the changes are against what the session loads: rows and rigs that come in or go', () => {
    expect(Model.changesOf(STATE, start)).toEqual({ rows: [null, null, null, null, null], rigs: [null, null, null, null] })

    const ops = Model.toggleRig(STATE, Model.toggleRig(STATE, start, 'ops') ?? start, 'web') ?? start

    expect(Model.changesOf(STATE, ops)).toEqual({
      rows: [null, 'added', 'removed', 'removed', null],
      rigs: [null, 'added', 'removed', null],
    })

    const full = Model.toggleRig(STATE, start, 'full') ?? start

    expect(Model.changesOf(STATE, full).rigs).toEqual([null, 'added', null, 'added'])
  })

  test('marks centre as Python’s str.center does', () => {
    expect(Model.center('●', 4)).toBe(' ●  ')
    expect(Model.center('●', 5)).toBe('  ●  ')
    expect(Model.center('●', 2)).toBe('● ')
    expect(Model.cells('rig 📌')).toBe(6)
  })
})
