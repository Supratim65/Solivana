import random
import string

CAPTCHA_CHARS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"

def generate_captcha_code(length=5):
    return ''.join(random.choice(CAPTCHA_CHARS) for _ in range(length))

def generate_captcha_svg(code):
    lines = []
    # Background noise lines
    colors = ['#2a9d8f', '#e76f51', '#264653', '#e9c46a', '#457b9d']
    for _ in range(6):
        x1 = random.randint(0, 40)
        y1 = random.randint(5, 42)
        x2 = random.randint(120, 180)
        y2 = random.randint(5, 42)
        c = random.choice(colors)
        lines.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="1.6" stroke-opacity="0.55" />')

    # Character elements with rotation and spacing
    char_elements = []
    char_colors = ['#1b4332', '#0f4c5c', '#5c1d24', '#2d3142', '#3a0ca3']
    for i, ch in enumerate(code):
        x = 22 + i * 28
        y = random.randint(28, 34)
        rot = random.randint(-18, 18)
        c = random.choice(char_colors)
        char_elements.append(
            f'<text x="{x}" y="{y}" fill="{c}" font-size="24" font-family="Verdana, Geneva, sans-serif" font-weight="900" transform="rotate({rot}, {x}, {y})">{ch}</text>'
        )

    # Some random noise dots
    dots = []
    for _ in range(25):
        cx = random.randint(5, 175)
        cy = random.randint(5, 42)
        r = random.uniform(1.0, 2.0)
        c = random.choice(colors)
        dots.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{c}" opacity="0.4" />')

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="46" viewBox="0 0 180 46" '
        'style="background:#f8fafc; border-radius:8px; border:1.5px solid #cbd5e1; user-select:none;">'
        + ''.join(lines)
        + ''.join(dots)
        + ''.join(char_elements)
        + '</svg>'
    )
    return svg
