with open('run_optimized_scan.py', 'r') as f:
    lines = f.readlines()

# Find the try block and add proper except/finally
new_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    new_lines.append(line)
    
    # After the logger.info line in the try block, add except/finally
    if 'Using S&P 500 universe from config' in line and i > 0:
        # Check if next lines have except/finally
        has_except = False
        for j in range(i+1, min(i+10, len(lines))):
            if lines[j].strip().startswith('except') or lines[j].strip().startswith('finally'):
                has_except = True
                break
        if not has_except:
            # Add except block
            indent = '        '
            new_lines.append(f'{indent}except Exception as e:\n')
            new_lines.append(f'{indent}    logger.error(f"Failed to load universe: {{e}}")\n')
            new_lines.append(f'{indent}    sys.exit(1)\n')
    
    i += 1

with open('run_optimized_scan.py', 'w') as f:
    f.writelines(new_lines)

print("Fixed try/except!")
