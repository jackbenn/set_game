// Draws Set cards as inline SVG.
//
// A card is an integer whose base-3 digits are, in order: number, color,
// shading, shape and (in the five-attribute game) orientation. The
// three-attribute deck has number, color and shape, all solid: its third
// digit is the shape. The symbols are
// drawn with their long axis vertical, side by side, and the whole group is
// rotated by 0, 60 or 120 degrees. Line orientations are the same seen upside
// down, so the cards read the same from any side of the table.

const SetCards = (() => {
  const COLORS = ['#d62839', '#1a9c4a', '#6a2c9e'];
  const COLOR_NAMES = ['red', 'green', 'purple'];
  const SHADINGS = ['solid', 'striped', 'open'];
  const SHAPES = ['oval', 'diamond', 'squiggle'];
  const ANGLES = [0, 60, 120];
  const SPACING = 54;

  // Each shape is centred on the origin, 96 tall and about 42 wide.
  const SHAPE_PATHS = [
    'M -21,-27 A 21,21 0 0 1 21,-27 L 21,27 A 21,21 0 0 1 -21,27 Z',
    'M 0,-48 L 22,0 L 0,48 L -22,0 Z',
    'M 4,-48 C 22,-46 24,-28 14,-14 C 6,-2 20,10 18,28 C 16,44 4,50 -4,48 ' +
      'C -22,46 -24,28 -14,14 C -6,2 -20,-10 -18,-28 C -16,-44 -4,-50 4,-48 Z',
  ];

  function digits(card, dims) {
    const d = [];
    for (let k = 0; k < dims; k++) { d.push(card % 3); card = Math.floor(card / 3); }
    if (dims === 3) d.splice(2, 0, 0);   // solid; the third digit is shape
    while (d.length < 5) d.push(0);
    return d;
  }

  // Stripe patterns, one per color, put once in the page. Patterns are in the
  // coordinates of the shape that uses them, so the stripes turn with it.
  function installDefs() {
    if (document.getElementById('set-card-defs')) return;
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.id = 'set-card-defs';
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.style.position = 'absolute';
    svg.innerHTML = '<defs>' + COLORS.map((c, i) =>
      `<pattern id="set-stripes-${i}" patternUnits="userSpaceOnUse" width="10" height="6">` +
      `<line x1="0" y1="3" x2="10" y2="3" stroke="${c}" stroke-width="1.8"/></pattern>`
    ).join('') + '</defs>';
    document.body.prepend(svg);
  }

  function svg(card, dims) {
    const [num, color, shading, shape, orient] = digits(card, dims);
    const stroke = COLORS[color];
    const fill = shading === 0 ? stroke : shading === 1 ? `url(#set-stripes-${color})` : 'none';
    const count = num + 1;
    let symbols = '';
    for (let i = 0; i < count; i++) {
      const x = (i - (count - 1) / 2) * SPACING;
      symbols += `<path transform="translate(${x},0)" d="${SHAPE_PATHS[shape]}" ` +
        `fill="${fill}" stroke="${stroke}" stroke-width="3.5" stroke-linejoin="round"/>`;
    }
    return `<svg viewBox="0 0 200 200" role="img" aria-label="${describe(card, dims)}">` +
      `<g transform="translate(100,100) rotate(${ANGLES[orient]})">${symbols}</g></svg>`;
  }

  function describe(card, dims) {
    const [num, color, shading, shape, orient] = digits(card, dims);
    const shade = dims === 3 ? '' : `${SHADINGS[shading]} `;
    let s = `${num + 1} ${COLOR_NAMES[color]} ${shade}${SHAPES[shape]}${num ? 's' : ''}`;
    if (dims === 5) s += `, ${['upright', 'tilted right', 'tilted left'][orient]}`;
    return s;
  }

  return { svg, describe, installDefs, digits };
})();
