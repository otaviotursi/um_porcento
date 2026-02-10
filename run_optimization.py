import subprocess
import sys

result = subprocess.run(
    [sys.executable, 'optimize_stops_targets.py', 
     '--tickers', 'WIN1!,WDO1!',
     '--start', '2025-01-01',
     '--end', '2026-01-31',
     '--interval', '60m'],
    capture_output=False,
    text=True
)
sys.exit(result.returncode)
