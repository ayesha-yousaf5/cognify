/* The mind map: one topic, its branches, and their points. Drawn as SVG, so it can be saved as a picture. */

const BRANCH_INKS = ['--limitation', '--method', '--finding', '--answer'];

function drawMap(data, width = 420) {
  const css = getComputedStyle(document.documentElement);
  const colour = (name) => css.getPropertyValue(name).trim();
  const NS = 'http://www.w3.org/2000/svg';
  const add = (parent, tag, attributes, text) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attributes)) el.setAttribute(k, v);
    if (text) el.textContent = text;
    parent.append(el);
    return el;
  };
  const pen = document.createElement('canvas').getContext('2d');
  const family = '"Atkinson Hyperlegible Next", system-ui, sans-serif';
  const wrap = (text, size, weight, room) => {
    pen.font = `${weight} ${size}px ${family}`;
    const lines = [''];
    for (const word of text.split(/\s+/)) {
      const longer = `${lines.at(-1)} ${word}`.trim();
      if (pen.measureText(longer).width <= room || !lines.at(-1)) lines[lines.length - 1] = longer;
      else lines.push(word);
    }
    return { lines, wide: Math.max(...lines.map((l) => pen.measureText(l).width)) };
  };

  const svg = document.createElementNS(NS, 'svg');
  const links = add(svg, 'g', { fill: 'none', 'stroke-width': 2.5, 'stroke-linecap': 'round' });
  let y = 4;
  /** Draws a box or plain text and returns where a line should reach it. */
  const node = (text, x, size, weight, fill, textColour) => {
    const pad = fill ? 11 : 0;
    const { lines, wide } = wrap(text, size, weight, width - x - pad * 2 - 6);
    const step = size * 1.32;
    const high = lines.length * step + pad;
    if (fill) add(svg, 'rect', { x, y, width: wide + pad * 2, height: high, rx: 4, fill });
    lines.forEach((line, i) => add(svg, 'text', {
      x: x + pad, y: y + pad / 2 + step * i + size * 0.98, 'font-family': family, 'font-size': size, 'font-weight': weight, fill: textColour,
    }, line));
    const spot = { x, middle: y + pad / 2 + step / 2, bottom: y + high };
    y += high;
    return spot;
  };
  const link = (fromX, fromY, to, stroke) => add(links, 'path', {
    stroke, d: `M${fromX} ${fromY}V${to.middle - 9}Q${fromX} ${to.middle} ${fromX + 9} ${to.middle}H${to.x - 5}`,
  });

  const root = node(data.name, 2, 18, 650, colour('--ink'), colour('--panel'));
  data.children.forEach((branch, i) => {
    const ink = colour(BRANCH_INKS[i % BRANCH_INKS.length]);
    y += 20;
    const b = node(branch.name, 40, 16, 650, ink, colour('--on-ink'));
    link(16, root.bottom, b, colour('--line'));
    branch.children.forEach((leaf) => {
      y += 9;
      link(54, b.bottom, node(leaf.name, 82, 15.5, 400, '', colour('--ink')), ink);
    });
  });
  svg.setAttribute('viewBox', `0 0 ${width} ${Math.ceil(y + 6)}`);
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', [data.name, ...data.children.map((b) => `${b.name}: ${b.children.map((l) => l.name).join('; ')}`)].join('. '));
  return svg;
}

function saveMap(svg) {
  const [, , w, h] = svg.getAttribute('viewBox').split(' ').map(Number);
  const copy = svg.cloneNode(true);
  copy.setAttribute('width', w);
  copy.setAttribute('height', h);
  const picture = new Image();
  picture.onload = () => {
    const canvas = make('canvas');
    canvas.width = (w + 40) * 2;
    canvas.height = (h + 40) * 2;
    const pen = canvas.getContext('2d');
    pen.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--panel').trim();
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(picture, 40, 40, w * 2, h * 2);
    make('a', { href: canvas.toDataURL('image/png'), download: 'mind-map.png' }).click();
  };
  picture.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`;
}
