// Run with: node accounts/test_palette_engine.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('spacemarches/static/spacemarches/spacemarches-palette.js', 'utf8');

function engine(deadletter, initial = {}, denied = false) {
  const data = new Map(Object.entries(initial));
  const localStorage = {
    getItem(key) { if (denied) throw Error('storage denied'); return data.get(key) ?? null; },
    setItem(key, value) { if (denied) throw Error('storage denied'); data.set(key, value); },
  };
  const root = { hasAttribute: name => deadletter && name === 'data-deadletter-theme',
    style: { setProperty() {} }, setAttribute() {} };
  const document = { documentElement: root, readyState: 'loading', addEventListener() {},
    body: { setAttribute() {} }, head: { appendChild() {} },
    getElementById() { return null; }, createElement() { return {}; } };
  const window = { matchMedia: () => ({ matches: false }), dispatchEvent() {} };
  vm.runInNewContext(source, { document, window, localStorage, CustomEvent: class {} });
  return { theme: window.SpacemarchesTheme, data };
}

function contrast(a, b) {
  const luminance = hex => {
    const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
    return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
  };
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + .05) / (dark + .05);
}

const meshState = JSON.stringify({ themeConfig: { colorMode: 'dark', lightThemeSource: { type: 'preset', key: 'Pink' } } });
const oldPrefs = JSON.stringify({ presetKey: 'Aqua', colorMode: 'dark' });
const dl = engine(true, { MeshNetWebLocalState: meshState, 'spacemarches-theme-prefs': oldPrefs });
assert.equal(dl.theme.loadPrefs().presetKey, 'Industrial');
assert.equal(dl.theme.loadPrefs().colorMode, 'auto');
const prefs = { ...dl.theme.loadPrefs(), colorMode: 'dark', contrast: 1, textScale: '112', reducedMotion: true };
dl.theme.applyPrefs(prefs);
assert.equal(JSON.parse(dl.data.get('deadletter-theme-prefs')).presetKey, 'Industrial');
assert.equal(dl.data.get('MeshNetWebLocalState'), meshState);
assert.equal(dl.data.get('spacemarches-theme-prefs'), oldPrefs);
assert.equal(JSON.parse(dl.data.get('deadletter-style-cache-v1')).scale, '112');
assert.equal(dl.theme.loadPrefs().contrast, 1);
for (const colorMode of ['light', 'dark']) {
  for (const presetKey of Object.keys(dl.theme.PRESETS)) {
    for (const level of [0, 0.5, 1]) {
      const token = dl.theme.generateTokens({ ...prefs, presetKey, colorMode, contrast: level }).hexTokens;
      assert.ok(contrast(token['on-surface'], token.surface) >= 4.5, `${presetKey} ${colorMode} surface`);
      assert.ok(contrast(token['on-primary'], token.primary) >= 4.5, `${presetKey} ${colorMode} primary`);
    }
  }
}
const sm = engine(false, { MeshNetWebLocalState: meshState, 'spacemarches-theme-prefs': oldPrefs });
assert.equal(sm.theme.loadPrefs().presetKey, 'Aqua');
assert.equal(sm.theme.loadPrefs().colorMode, 'dark');
assert.equal(sm.theme.PRESETS.Industrial, undefined);
sm.theme.applyPrefs(sm.theme.loadPrefs());
assert.ok(sm.data.has('sm-style-cache-v1'));
assert.equal(sm.data.has('deadletter-theme-prefs'), false);
const denied = engine(true, {}, true);
assert.equal(denied.theme.loadPrefs().presetKey, 'Industrial');
assert.doesNotThrow(() => denied.theme.applyPrefs(denied.theme.loadPrefs()));
// Exercise the actual selector handlers, including its accessibility state.
function interactiveEngine() {
  const data = new Map();
  const localStorage = { getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value) };
  function element(dataset = {}) {
    const attrs = {}, listeners = {}, children = [];
    return { dataset, attrs, listeners, children, value: '', checked: false,
      classList: { toggle() {} },
      setAttribute(key, value) { attrs[key] = value; },
      hasAttribute(key) { return Object.hasOwn(attrs, key); },
      removeAttribute(key) { delete attrs[key]; },
      addEventListener(key, handler) { listeners[key] = handler; },
      appendChild(child) { children.push(child); },
      querySelectorAll() { return children; },
      get childElementCount() { return children.length; },
      fire(key) { listeners[key](); } };
  }
  const controls = Object.fromEntries(['sm-palette-panel', 'sm-palette-toggle', 'sm-preset-swatches',
    'sm-custom-primary', 'sm-variant-select', 'sm-text-scale', 'sm-reduced-motion'].map(id => [id, element()]));
  controls['sm-palette-panel'].setAttribute('hidden', '');
  const modes = ['auto', 'light', 'dark'].map(value => element({ smSetMode: value }));
  const contrasts = ['0', '0.5', '1'].map(value => element({ smSetContrast: value }));
  const root = element();
  root.hasAttribute = name => name === 'data-deadletter-theme';
  root.style = { setProperty() {} };
  const document = { documentElement: root, readyState: 'complete', body: element(),
    head: { appendChild() {} }, getElementById: id => controls[id] ?? null,
    createElement: () => element(), querySelectorAll: selector => selector.includes('mode') ? modes : contrasts };
  const window = { matchMedia: () => ({ matches: false, addEventListener() {} }), dispatchEvent() {} };
  vm.runInNewContext(source, { document, window, localStorage, CustomEvent: class {} });
  return { controls, modes, contrasts, data };
}
const ui = interactiveEngine();
ui.controls['sm-palette-toggle'].fire('click');
assert.equal(ui.controls['sm-palette-toggle'].attrs['aria-expanded'], 'true');
assert.equal(ui.controls['sm-palette-panel'].hasAttribute('hidden'), false);
ui.modes[2].fire('click');
ui.contrasts[2].fire('click');
ui.controls['sm-custom-primary'].value = '#123456';
ui.controls['sm-custom-primary'].fire('input');
ui.controls['sm-text-scale'].value = '112';
ui.controls['sm-text-scale'].fire('change');
ui.controls['sm-reduced-motion'].checked = true;
ui.controls['sm-reduced-motion'].fire('change');
const saved = JSON.parse(ui.data.get('deadletter-theme-prefs'));
assert.equal(saved.colorMode, 'dark');
assert.equal(saved.contrast, 1);
assert.equal(saved.presetKey, 'custom');
assert.equal(saved.customPrimary, '#123456');
assert.equal(saved.textScale, '112');
assert.equal(saved.reducedMotion, true);
assert.equal(ui.modes[2].attrs['aria-pressed'], 'true');
assert.equal(ui.contrasts[2].attrs['aria-pressed'], 'true');
ui.controls['sm-palette-toggle'].fire('click');
assert.equal(ui.controls['sm-palette-toggle'].attrs['aria-expanded'], 'false');
console.log('Palette isolation, controls, persistence, contrast and unavailable storage passed.');
