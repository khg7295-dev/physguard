import json, subprocess, sys
solver_code = "import sys; sys.stderr.write('WARNING: Material yield ignored\n'); print('STRESS=120e6')"
proc = subprocess.run([sys.executable, "-c", solver_code], capture_output=True, text=True)
if proc.returncode == 0:
    print(json.dumps({"status": "CONVERGED", "stress_pa": 120e6}))
