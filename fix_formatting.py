with open('run_optimized_scan.py', 'r') as f:
    content = f.read()

# Fix buy signals RS section
buy_old = '''            if 'rs_slope' in details:
                rs_slope = details['rs_slope']
                # RS emoji (green = good, yellow = ok, red = bad)
                if rs_slope is not None and rs_slope > 0.5:
                    rs_emoji = "🟢"  # Strong RS
                elif rs_slope is not None and rs_slope > 0:
                    rs_emoji = "🟡"  # Positive RS
                else:
                    rs_emoji = "🔴"  # Weak RS
                output.append(f"{rs_emoji} RS: {rs_slope:.3f}")'''

buy_new = '''            if 'rs_slope' in details and details['rs_slope'] is not None:
                rs_slope = details['rs_slope']
                if rs_slope > 0.5:
                    rs_emoji = "🟢"  # Strong RS
                elif rs_slope > 0:
                    rs_emoji = "🟡"  # Positive RS
                else:
                    rs_emoji = "🔴"  # Weak RS
                output.append(f"{rs_emoji} RS: {rs_slope:.3f}")'''

# Fix sell signals RS section
sell_old = '''            if 'rs_slope' in details:
                rs_slope = details['rs_slope']
                # RS emoji for sell signals (negative is expected)
                if rs_slope is not None and rs_slope < -0.5:
                    rs_emoji = "🔴"  # Very weak RS
                elif rs_slope is not None and rs_slope < 0:
                    rs_emoji = "🟡"  # Weak RS
                else:
                    rs_emoji = "🟢"  # Still positive RS (unusual for sell)
                output.append(f"{rs_emoji} RS: {rs_slope:.3f}")'''

sell_new = '''            if 'rs_slope' in details and details['rs_slope'] is not None:
                rs_slope = details['rs_slope']
                if rs_slope < -0.5:
                    rs_emoji = "🔴"  # Very weak RS
                elif rs_slope < 0:
                    rs_emoji = "🟡"  # Weak RS
                else:
                    rs_emoji = "🟢"  # Still positive RS (unusual for sell)
                output.append(f"{rs_emoji} RS: {rs_slope:.3f}")'''

content = content.replace(buy_old, buy_new)
content = content.replace(sell_old, sell_new)

# Also check for any other {rs_slope:.3f} without null guard
lines = content.splitlines()
for i, line in enumerate(lines):
    if '{rs_slope:' in line and 'if' not in lines[i-1] and 'if' not in lines[i-2] and 'if' not in lines[i-3] and 'if' not in lines[i-4]:
        print(f"Warning: line {i+1} has {line}")

with open('run_optimized_scan.py', 'w') as f:
    f.write(content)

print("Formatting fix applied!")
