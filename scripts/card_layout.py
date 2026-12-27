"""Assemble self-contained SVGs so README rows scale without external CSS."""
from pathlib import Path
from xml.etree import ElementTree as ET

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
SKILLS = ('vision', 'experiments', 'code', 'frontend', 'backend', 'dev')


def layouts(name, cards):
    cards = list(cards)
    result = {}
    gap = 9
    width, height = [int(ET.fromstring(cards[0]).get(k)) for k in ('width', 'height')]
    for columns in (3, 2, 1):
        if len(cards) % columns:
            continue
        w = (width + gap) * columns - gap
        h = (height + gap) * (len(cards) // columns) - gap
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img">']
        for i, card in enumerate(cards):
            x = (i % columns) * (width + gap)
            y = (i // columns) * (height + gap)
            # Scope references in the nested card, including title and description.
            header, body = card.split('</desc>', 1)
            header = header.replace('id="', f'id="card{i}-')
            header = header.replace('aria-labelledby="title ', f'aria-labelledby="card{i}-title card{i}-')
            parts.append(f'<g transform="translate({x} {y})">{header}</desc>{body.strip()}</g>')
        parts.append('</svg>')
        svg = '\n'.join(parts) + '\n'
        ET.fromstring(svg)
        result[f'{name}-{columns}col.svg'] = svg
    return result


if __name__ == '__main__':
    skills = [(ASSETS / f'skills-{key}.svg').read_text() for key in SKILLS]
    for name, svg in layouts('skills', skills).items():
        (ASSETS / name).write_text(svg)
