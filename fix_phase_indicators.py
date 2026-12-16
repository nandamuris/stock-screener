with open('src/screening/phase_indicators.py', 'r') as f:
    content = f.read()

# Fix dict.get() returning None when key is present with None value
replacements = [
    ("phase_info.get('slope_200', 0) > 0", "(phase_info.get('slope_200') or 0) > 0"),
    ("phase_info.get('slope_50', 0) > 0", "(phase_info.get('slope_50') or 0) > 0"),
    ("slope_200 > 0", "slope_200 is not None and slope_200 > 0"),
    ("slope_50 > 0", "slope_50 is not None and slope_50 > 0"),
    ("volume_ratio > 1.2", "volume_ratio is not None and volume_ratio > 1.2"),
]

for old, new in replacements:
    content = content.replace(old, new)

with open('src/screening/phase_indicators.py', 'w') as f:
"q!    f.write(content)

print("Fixed phase_indicators.py!")
